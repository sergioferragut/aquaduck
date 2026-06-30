-- sql/queries/monitor_offline_meters.sql
-- Meters that have not reported within the last :threshold_hours hours.
-- Joins hourly_usage (columnstore, segmentby=meter_id) to meters for location.
--
-- Performance: MAX(bucket) per meter is fast because the columnstore layout
-- (segmentby=meter_id, orderby=bucket DESC) lets TimescaleDB read only the
-- first row of each per-device segment.
--
-- Usage (psql):
--   psql -v schema=demo_10k -v threshold_hours=2 \
--        -f sql/queries/monitor_offline_meters.sql
--
-- Grafana: swap :'threshold_hours'::int for a $threshold_hours variable;
-- SET search_path is not needed when the schema is set on the datasource.

SET search_path TO :schema, public;

WITH last_seen AS (
  SELECT
    meter_id,
    MAX(bucket) AS last_bucket
  FROM hourly_usage
  GROUP BY meter_id
)
SELECT
  ls.meter_id,
  m.city,
  m.district,
  m.coord_x,
  m.coord_y,
  ls.last_bucket                                         AS last_seen,
  NOW() - ls.last_bucket                                 AS offline_duration,
  EXTRACT(EPOCH FROM (NOW() - ls.last_bucket)) / 3600.0 AS offline_hours
FROM last_seen ls
JOIN meters m ON m.meter_id = ls.meter_id
WHERE ls.last_bucket < NOW() - (:'threshold_hours'::int * INTERVAL '1 hour')
ORDER BY offline_duration DESC;
