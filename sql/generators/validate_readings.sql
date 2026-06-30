-- sql/generators/validate_readings.sql
-- Validate that meter_readings.reading_m3 is the cumulative sum of interval_m3 per meter.
--
-- Samples :sample_meters random meters (default 100) instead of scanning the full table,
-- so this stays fast at any scale (100k meters, 1B rows).
--
-- Usage:
--   psql -v schema=demo_10k -f sql/generators/validate_readings.sql
--   psql -v schema=demo_100k -v sample_meters=200 -f sql/generators/validate_readings.sql

SET search_path TO :schema, public;

-- Allow callers to override; default to 100 sampled meters.
\if :{?sample_meters}
\else
  \set sample_meters 100
\endif

WITH sampled_meters AS (
  -- Stable random sample: hashtext gives a deterministic shuffle per schema run.
  SELECT meter_id
  FROM meters
  ORDER BY hashtext(meter_id || current_schema())
  LIMIT :sample_meters
),
sample_readings AS (
  SELECT mr.meter_id, mr.ts, mr.reading_m3, mr.interval_m3
  FROM meter_readings mr
  JOIN sampled_meters sm USING (meter_id)
),
cumulative AS (
  SELECT
    meter_id,
    ts,
    reading_m3,
    round(
      SUM(interval_m3) OVER (
        PARTITION BY meter_id ORDER BY ts
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      )::numeric, 6
    ) AS expected_reading_m3
  FROM sample_readings
),
summary AS (
  SELECT
    count(*)       AS mismatch_count,
    min(meter_id)  AS example_meter_id,
    min(ts)        AS first_mismatch_ts
  FROM cumulative
  WHERE round(reading_m3::numeric, 6) <> expected_reading_m3
),
totals AS (
  SELECT
    (SELECT count(*) FROM sampled_meters)  AS meters_sampled,
    (SELECT count(*) FROM sample_readings) AS rows_scanned
)
SELECT
  t.meters_sampled,
  t.rows_scanned,
  s.mismatch_count,
  s.example_meter_id,
  s.first_mismatch_ts
FROM summary s
CROSS JOIN totals t;

-- To inspect a specific mismatch:
-- SELECT meter_id, ts, reading_m3, interval_m3,
--   round(sum(interval_m3) OVER (PARTITION BY meter_id ORDER BY ts
--         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)::numeric, 6) AS expected
-- FROM meter_readings
-- WHERE meter_id = '<example_meter_id>'
-- ORDER BY ts
-- LIMIT 20;
