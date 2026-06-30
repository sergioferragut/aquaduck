-- sql/migrations/0001_create_schema.sql
-- Create the AquaDuck schema: dimension table, hypertable, and hierarchical CAggs.
--
-- NOTE: TimescaleDB DDL (hypertables, CAggs) cannot run inside a transaction block.
-- NOTE: Refresh and force-compress belong in 0002_refresh_and_compress.sql.

CREATE SCHEMA IF NOT EXISTS :schema;
SET search_path TO :schema, public;

-- ── meters ────────────────────────────────────────────────────────────────────
-- Static device metadata kept separate from the fact table so it never bloats
-- time-series chunks.
CREATE TABLE IF NOT EXISTS meters (
  meter_id   TEXT PRIMARY KEY,
  city       TEXT,
  district   TEXT,
  installed  DATE,
  coord_x    FLOAT4,
  coord_y    FLOAT4
);

CREATE INDEX IF NOT EXISTS idx_meters_city ON meters (city);

-- ── meter_readings ────────────────────────────────────────────────────────────
-- Hypertable with inline columnstore settings.
--   segmentby=meter_id  groups per-device readings → optimal Gorilla float encoding
--   orderby=ts DESC     recency-first access pattern for dashboard queries
--   chunk_interval=1d   aligns with daily CAgg boundary; auto-creates columnstore
--                       policy with after=1 day
CREATE TABLE IF NOT EXISTS meter_readings (
  meter_id     TEXT             NOT NULL,
  ts           TIMESTAMPTZ      NOT NULL,
  reading_m3   DOUBLE PRECISION NOT NULL,
  interval_m3  DOUBLE PRECISION NOT NULL
) WITH (
  tsdb.hypertable,
  tsdb.segmentby      = 'meter_id',
  tsdb.orderby        = 'ts DESC',
  tsdb.chunk_interval = '1 day'
);

CREATE INDEX IF NOT EXISTS idx_meter_readings_meter_ts_desc
  ON meter_readings (meter_id, ts DESC);

-- ── hourly_usage ──────────────────────────────────────────────────────────────
-- First CAgg level: 1-hour buckets from raw readings.
CREATE MATERIALIZED VIEW IF NOT EXISTS hourly_usage
WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 hour', ts) AS bucket,
  meter_id,
  SUM(interval_m3)          AS hourly_usage_m3,
  MAX(reading_m3)           AS max_reading_m3
FROM meter_readings
GROUP BY bucket, meter_id;

SELECT add_continuous_aggregate_policy(
  :'schema'||'.hourly_usage',
  start_offset      => INTERVAL '3 hours',
  end_offset        => INTERVAL '1 hour',
  schedule_interval => INTERVAL '1 hour'
);

ALTER MATERIALIZED VIEW hourly_usage SET (
  timescaledb.enable_columnstore,
  timescaledb.segmentby = 'meter_id',
  timescaledb.orderby   = 'bucket DESC'
);

CALL add_columnstore_policy(:'schema'||'.hourly_usage', after => INTERVAL '1 hour');

-- ── daily_usage ───────────────────────────────────────────────────────────────
-- Second CAgg level: 1-day buckets built from hourly_usage, not from raw data.
-- Reading from hourly avoids re-scanning the full hypertable for daily rollups.
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_usage
WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 day', bucket) AS day,
  meter_id,
  SUM(hourly_usage_m3)         AS daily_usage_m3,
  MAX(max_reading_m3)          AS max_reading_m3
FROM hourly_usage
GROUP BY day, meter_id;

SELECT add_continuous_aggregate_policy(
  :'schema'||'.daily_usage',
  start_offset      => INTERVAL '3 days',
  end_offset        => INTERVAL '1 day',
  schedule_interval => INTERVAL '1 hour'
);

ALTER MATERIALIZED VIEW daily_usage SET (
  timescaledb.enable_columnstore,
  timescaledb.segmentby = 'meter_id',
  timescaledb.orderby   = 'day DESC'
);

CALL add_columnstore_policy(:'schema'||'.daily_usage', after => INTERVAL '1 day');

-- ── district_hourly ───────────────────────────────────────────────────────────
-- Third CAgg level: 1-hour buckets per district, built from hourly_usage.
-- Stores total/avg/min/max per-meter consumption for district comparison panels.
-- min/max reflect the spread of hourly per-meter values within the district.
-- Built from hourly_usage (not raw) to keep refresh cheap — 5 output rows/hour.
CREATE MATERIALIZED VIEW IF NOT EXISTS district_hourly
WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 hour', hu.bucket)  AS bucket,
  m.district,
  SUM(hu.hourly_usage_m3)            AS total_m3,
  AVG(hu.hourly_usage_m3)            AS avg_m3,
  MIN(hu.hourly_usage_m3)            AS min_m3,
  MAX(hu.hourly_usage_m3)            AS max_m3,
  COUNT(*)                            AS meter_count  -- one row per meter per hour
FROM hourly_usage hu
JOIN meters m USING (meter_id)
GROUP BY 1, 2;

SELECT add_continuous_aggregate_policy(
  :'schema'||'.district_hourly',
  start_offset      => INTERVAL '3 hours',
  end_offset        => INTERVAL '1 hour',
  schedule_interval => INTERVAL '1 hour'
);

ALTER MATERIALIZED VIEW district_hourly SET (
  timescaledb.enable_columnstore,
  timescaledb.segmentby = 'district',   -- 5 districts → tight segments
  timescaledb.orderby   = 'bucket DESC'
);

CALL add_columnstore_policy(:'schema'||'.district_hourly', after => INTERVAL '1 hour');

-- ── Rollback ──────────────────────────────────────────────────────────────────
-- See 0000_drop_schema.sql
