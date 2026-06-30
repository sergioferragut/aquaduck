-- sql/queries/demo_contrast.sql
-- Performance contrast: raw hypertable scan vs. continuous aggregate.
--
-- Both queries return identical output: daily total consumption (m³) across
-- all meters for the last 30 days. The difference is in execution cost.
--
-- Usage:
--   psql -v schema=demo_10k -f sql/queries/demo_contrast.sql
--
-- To capture EXPLAIN output for docs/perf-results.md, append:
--   > logs/perf-results-raw.txt 2>&1

SET search_path TO :schema, public;
\timing on


-- ── Part 1: Verify identical output ─────────────────────────────────────────
-- Run both queries back-to-back so the audience sees the same numbers.
-- Wall-clock time difference is already visible here via \timing.

\echo ''
\echo '=== Query A: raw scan on meter_readings ==='

SELECT
  time_bucket('1 day', ts)  AS day,
  round(SUM(interval_m3)::numeric, 2) AS total_m3
FROM meter_readings
WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day;

\echo ''
\echo '=== Query B: continuous aggregate (daily_usage) ==='

SELECT
  day,
  round(SUM(daily_usage_m3)::numeric, 2) AS total_m3
FROM daily_usage
WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day;


-- ── Part 2: EXPLAIN ANALYZE — show the work difference ──────────────────────
-- Paste outputs into docs/perf-results.md before the demo.
-- Highlight: rows scanned, chunks touched, actual time.

\timing off

\echo ''
\echo '=== EXPLAIN ANALYZE A: raw scan ==='

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
  time_bucket('1 day', ts)  AS day,
  SUM(interval_m3)           AS total_m3
FROM meter_readings
WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day;

\echo ''
\echo '=== EXPLAIN ANALYZE B: continuous aggregate ==='

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
  day,
  SUM(daily_usage_m3) AS total_m3
FROM daily_usage
WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day;


-- ── Part 3: Row count sanity check ──────────────────────────────────────────
-- Confirms both queries cover the same days before the demo.

\echo ''
\echo '=== Row count check (should be equal) ==='

SELECT
  (
    SELECT count(*)
    FROM (
      SELECT time_bucket('1 day', ts) AS day
      FROM meter_readings
      WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
      GROUP BY day
    ) raw
  ) AS raw_query_days,
  (
    SELECT count(*)
    FROM (
      SELECT day
      FROM daily_usage
      WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
      GROUP BY day
    ) agg
  ) AS cagg_query_days;
