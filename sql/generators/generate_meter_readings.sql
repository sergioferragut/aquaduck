-- sql/generators/generate_meter_readings.sql
-- Generate synthetic meter readings with offline gaps and leak situations.
-- Usage:
--   psql -v schema=demo_10k -v rate=5 -v start_ts='2025-01-01T00:00:00Z' -v end_ts='2025-01-31T23:55:00Z' \
--        -f sql/generators/generate_meter_readings.sql
--
-- `rate` is readings per meter per hour; interval = 3600/rate seconds.
--
-- Three meter categories (mutually exclusive via independent hash keys):
--
--   A) Active offline (~1%,  ::active  % 100 = 0):
--      Gap starts at end_ts − N×1h (staggered, max 168 h), duration 365 days.
--      Guarantees ≥1 offline meter per hour bucket on the monitoring dashboard.
--
--   B) Resolved historical gaps (~5%,  ::sel  % 20 = 0, excl. A):
--      Past outages scattered through history. 80% self-resolve (1–4 h),
--      20% technician-required (24–72 h).
--
--   C) Active leaks (~0.5%,  ::leaking  % 200 = 0, excl. A and B):
--      interval_m3 multiplied by 2.5–5× (moderate) or 5–15× (severe).
--      Leak starts at end_ts − N×6h (staggered, max 7 days), duration 365 days.
--      Ensures the leak-detection query always returns results on latest data.
--
-- Expected variables: schema, rate, start_ts, end_ts.

SET search_path TO :schema, public;

WITH params AS (
  SELECT
    :'start_ts'::timestamptz                           AS start_ts,
    :'end_ts'::timestamptz                             AS end_ts,
    (3600.0 / :'rate'::numeric) * INTERVAL '1 second' AS reading_interval,
    -- 4-day headroom so resolved technician gaps (≤72 h) don't bleed past end_ts
    EXTRACT(EPOCH FROM (
      :'end_ts'::timestamptz - :'start_ts'::timestamptz - INTERVAL '4 days'
    ))                                                  AS span_seconds
),
meter_data AS (
  SELECT meter_id, installed
  FROM meters
),

-- ── A: Active offline ─────────────────────────────────────────────────────────
active_offline AS (
  SELECT
    meter_id,
    end_ts - (((ROW_NUMBER() OVER (ORDER BY meter_id) - 1) % 168) + 1)
           * INTERVAL '1 hour'                         AS gap_start,
    INTERVAL '365 days'                                AS gap_duration
  FROM meter_data
  CROSS JOIN params
  WHERE (hashtext(meter_id || '::active') & 2147483647) % 100 = 0
),

-- ── B: Resolved historical gaps ───────────────────────────────────────────────
resolved_gaps AS (
  SELECT
    md.meter_id,
    p.start_ts
      + ((hashtext(md.meter_id || '::pos' || n.n::text) & 2147483647)::numeric
         / 2147483647 * p.span_seconds
        ) * INTERVAL '1 second'                        AS gap_start,
    CASE
      WHEN (hashtext(md.meter_id || '::type') & 2147483647) % 5 < 4
        THEN (1  + (hashtext(md.meter_id || '::dur' || n.n::text) & 2147483647)::numeric
                   / 2147483647 * 3)  * INTERVAL '1 hour'   -- 80%: 1–4 h
      ELSE (24 + (hashtext(md.meter_id || '::dur' || n.n::text) & 2147483647)::numeric
                  / 2147483647 * 48) * INTERVAL '1 hour'    -- 20%: 24–72 h
    END                                                AS gap_duration
  FROM meter_data md
  CROSS JOIN params p
  CROSS JOIN generate_series(
    1,
    1 + (hashtext(md.meter_id || '::cnt') & 1)::int
  ) AS n(n)
  WHERE (hashtext(md.meter_id || '::sel')    & 2147483647) % 20  = 0
    AND (hashtext(md.meter_id || '::active') & 2147483647) % 100 != 0
),

gap_windows AS (
  SELECT meter_id, gap_start, gap_duration FROM active_offline
  UNION ALL
  SELECT meter_id, gap_start, gap_duration FROM resolved_gaps
),

-- ── C: Active leaks ───────────────────────────────────────────────────────────
-- Stagger leak_start in 6-hour steps over 7 days (28 buckets) so the detection
-- query shows leaks of varying age: 6 h, 12 h, … up to 7 days.
-- Multiplier: 80% moderate (2.5–5×), 20% severe (5–15×).
leak_windows AS (
  SELECT
    meter_id,
    end_ts - (((ROW_NUMBER() OVER (ORDER BY meter_id) - 1) % 28) + 1)
           * INTERVAL '6 hours'                        AS leak_start,
    INTERVAL '365 days'                                AS leak_duration,
    CASE
      WHEN (hashtext(meter_id || '::lsev') & 2147483647) % 5 < 4
        THEN 2.5 + (hashtext(meter_id || '::lmul') & 2147483647)::numeric
                   / 2147483647 * 2.5                  -- 80%: 2.5–5×
      ELSE  5.0 + (hashtext(meter_id || '::lmul') & 2147483647)::numeric
                  / 2147483647 * 10.0                  -- 20%: 5–15×
    END                                                AS multiplier
  FROM meter_data
  CROSS JOIN params
  WHERE (hashtext(meter_id || '::leaking') & 2147483647) % 200 = 0
    AND (hashtext(meter_id || '::active')  & 2147483647) % 100 != 0
    AND (hashtext(meter_id || '::sel')     & 2147483647) % 20  != 0
),

reading_times AS (
  SELECT generate_series(
    (SELECT start_ts FROM params),
    (SELECT end_ts   FROM params),
    (SELECT reading_interval FROM params)
  ) AS ts
),
meter_readings_raw AS (
  SELECT
    md.meter_id,
    rt.ts,
    -- Apply leak multiplier if this reading falls inside a leak window
    (0.18 + random() * 0.04) * COALESCE(lw.multiplier, 1.0) AS interval_m3
  FROM meter_data md
  CROSS JOIN reading_times rt
  LEFT JOIN leak_windows lw
    ON  lw.meter_id   = md.meter_id
    AND rt.ts        >= lw.leak_start
    AND rt.ts         < lw.leak_start + lw.leak_duration
  WHERE rt.ts >= md.installed
    AND NOT EXISTS (
      SELECT 1
      FROM gap_windows g
      WHERE g.meter_id = md.meter_id
        AND rt.ts      >= g.gap_start
        AND rt.ts       < g.gap_start + g.gap_duration
    )
),
meter_readings_cumulative AS (
  SELECT
    meter_id,
    ts,
    SUM(interval_m3) OVER (
      PARTITION BY meter_id ORDER BY ts
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS reading_m3,
    interval_m3
  FROM meter_readings_raw
)
INSERT INTO meter_readings (meter_id, ts, reading_m3, interval_m3)
SELECT meter_id, ts, reading_m3, interval_m3
FROM meter_readings_cumulative
ORDER BY meter_id, ts;
