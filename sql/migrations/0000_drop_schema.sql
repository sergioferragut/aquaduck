-- sql/migrations/0000_drop_schema.sql
-- Wipe all AquaDuck objects from a schema, leaving the schema itself intact.
-- Run via reset_demo.sh, not initial_load.py.
--
-- Usage:
--   psql -v schema=demo_10k -f sql/migrations/0000_drop_schema.sql

SET search_path TO :schema, public;
SELECT remove_columnstore_policy(:'schema'||'.daily_usage');
SELECT remove_columnstore_policy(:'schema'||'.hourly_usage');
SELECT remove_columnstore_policy(:'schema'||'.meter_readings');
SELECT remove_continuous_aggregate_policy(:'schema'||'.daily_usage');
SELECT remove_continuous_aggregate_policy(:'schema'||'.hourly_usage');
DROP MATERIALIZED VIEW IF EXISTS :schema.daily_usage;
DROP MATERIALIZED VIEW IF EXISTS :schema.hourly_usage;
DROP INDEX IF EXISTS idx_meter_readings_meter_ts_desc;
DROP INDEX IF EXISTS idx_meters_city;
DROP TABLE IF EXISTS meter_readings;
DROP TABLE IF EXISTS meters;
