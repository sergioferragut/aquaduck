-- sql/queries/monitor_leak_detection.sql
-- Meters whose last-24h usage significantly exceeds their historical daily baseline.
--
-- Baseline window: daily_usage from 30 days ago to 8 days ago — a clean period
-- that predates any active leaks (which are seeded within the last 7 days).
-- Current window: hourly_usage for the last 24 hours.
--
-- The CAgg refresh end_offset is 1 hour, so the most recent complete hour may
-- lag by up to 1 hour. This is acceptable for leak monitoring.
--
-- Usage (psql):
--   psql -v schema=demo_10k -v threshold_ratio=2.0 \
--        -f sql/queries/monitor_leak_detection.sql
--
-- Grafana: replace :'threshold_ratio' with a $threshold_ratio dashboard variable.
-- Recommended threshold: 2.0 (flags usage ≥ 2× daily average).

SET search_path TO :schema, public;

WITH baseline AS (
  -- Historical average: clean window before any active leaks
  SELECT
    meter_id,
    AVG(daily_usage_m3) AS avg_daily_m3
  FROM daily_usage
  WHERE day >= NOW() - INTERVAL '30 days'
    AND day <  NOW() - INTERVAL '8 days'
  GROUP BY meter_id
  HAVING COUNT(*) >= 7   -- require at least 7 days of history
),
recent AS (
  -- Current 24-hour window from the hourly CAgg
  SELECT
    meter_id,
    SUM(hourly_usage_m3) AS recent_24h_m3
  FROM hourly_usage
  WHERE bucket >= NOW() - INTERVAL '24 hours'
  GROUP BY meter_id
)
SELECT
  r.meter_id,
  m.city,
  m.district,
  m.coord_x,
  m.coord_y,
  ROUND(r.recent_24h_m3::numeric,    2) AS recent_24h_m3,
  ROUND(b.avg_daily_m3::numeric,     2) AS baseline_daily_m3,
  ROUND((r.recent_24h_m3 / b.avg_daily_m3)::numeric, 2) AS usage_ratio
FROM recent r
JOIN baseline b ON b.meter_id = r.meter_id
JOIN meters   m ON m.meter_id = r.meter_id
WHERE r.recent_24h_m3 > b.avg_daily_m3 * :'threshold_ratio'::numeric
ORDER BY usage_ratio DESC;
