-- sql/migrations/0002_refresh_and_compress.sql
-- Refresh continuous aggregates and force-convert all chunks to the columnstore.
-- Run after data has been loaded (initial_load.py calls this as its final step).
-- Safe to re-run: refresh is idempotent; convert_to_columnstore skips already-
-- converted chunks.
--
-- Usage:
--   psql -v schema=demo_10k -f sql/migrations/0002_refresh_and_compress.sql

SET search_path TO :schema, public;

-- Refresh CAggs bottom-up: hourly first, then daily (which reads from hourly).
\echo 'Refreshing hourly_usage...'
CALL refresh_continuous_aggregate('hourly_usage', NULL, NULL);

\echo 'Refreshing daily_usage...'
CALL refresh_continuous_aggregate('daily_usage', NULL, NULL);

-- Enable columnstore on CAggs if not already set (safe to re-apply).
\echo 'Enabling columnstore on hourly_usage...'
ALTER MATERIALIZED VIEW hourly_usage SET (
  timescaledb.enable_columnstore,
  timescaledb.segmentby = 'meter_id',
  timescaledb.orderby   = 'bucket DESC'
);

\echo 'Enabling columnstore on daily_usage...'
ALTER MATERIALIZED VIEW daily_usage SET (
  timescaledb.enable_columnstore,
  timescaledb.segmentby = 'meter_id',
  timescaledb.orderby   = 'day DESC'
);

-- Force-convert all rowstore meter_readings chunks to the columnstore.
-- convert_to_columnstore is a procedure, so CALL it inside a DO block.
\echo 'Converting meter_readings chunks to columnstore...'
DO $$
DECLARE chunk_path TEXT;
BEGIN
  FOR chunk_path IN
    SELECT format('%I.%I', chunk_schema, chunk_name)
    FROM timescaledb_information.chunks
    WHERE hypertable_schema = current_schema()
      AND hypertable_name   = 'meter_readings'
      AND is_compressed     = false
    ORDER BY range_start
  LOOP
    CALL convert_to_columnstore(chunk_path);
  END LOOP;
END;
$$;

-- Force-convert hourly_usage CAgg chunks.
\echo 'Converting hourly_usage chunks to columnstore...'
DO $$
DECLARE chunk_path TEXT;
BEGIN
  FOR chunk_path IN
    SELECT format('%I.%I', c.chunk_schema, c.chunk_name)
    FROM timescaledb_information.chunks c
    JOIN timescaledb_information.continuous_aggregates ca
      ON c.hypertable_schema = ca.materialization_hypertable_schema
     AND c.hypertable_name   = ca.materialization_hypertable_name
    WHERE ca.view_schema  = current_schema()
      AND ca.view_name    = 'hourly_usage'
      AND c.is_compressed = false
    ORDER BY c.range_start
  LOOP
    CALL convert_to_columnstore(chunk_path);
  END LOOP;
END;
$$;

-- Force-convert daily_usage CAgg chunks.
\echo 'Converting daily_usage chunks to columnstore...'
DO $$
DECLARE chunk_path TEXT;
BEGIN
  FOR chunk_path IN
    SELECT format('%I.%I', c.chunk_schema, c.chunk_name)
    FROM timescaledb_information.chunks c
    JOIN timescaledb_information.continuous_aggregates ca
      ON c.hypertable_schema = ca.materialization_hypertable_schema
     AND c.hypertable_name   = ca.materialization_hypertable_name
    WHERE ca.view_schema  = current_schema()
      AND ca.view_name    = 'daily_usage'
      AND c.is_compressed = false
    ORDER BY c.range_start
  LOOP
    CALL convert_to_columnstore(chunk_path);
  END LOOP;
END;
$$;
