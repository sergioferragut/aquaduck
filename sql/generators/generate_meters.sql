-- sql/generators/generate_meters.sql
-- Generate synthetic meter metadata for AquaDuck using pure SQL.
-- Usage:
--   psql -v meters=1000 -v start_installed='2025-01-01' -v end_installed='2025-03-01' -f sql/generators/generate_meters.sql
-- Variables must be provided by the caller via `psql -v`.
-- Expected variables: `schema`, `meters`, `start_installed`, `end_installed`.

SET search_path TO :schema, public;


WITH params AS (
  SELECT
    :'meters'::int AS meters,
    :'start_installed'::date AS start_installed,
    :'end_installed'::date AS end_installed
),
city_list AS (
  SELECT unnest(array['Vancouver','Surrey','Burnaby','Richmond','Delta']) AS city, generate_series(1, 5) AS city_rank
),
meter_sequence AS (
  SELECT generate_series(1, (SELECT meters FROM params)) AS meter_idx
),
meters_to_insert AS (
  SELECT
    format('WM-%06s', 100000 + meter_idx - 1)::text AS meter_id,
    city_list.city,
    concat(city_list.city, ' District ', ((meter_idx - 1) % 4) + 1) AS district,
    ((SELECT start_installed FROM params) + ((meter_idx - 1) % ((SELECT end_installed FROM params) - (SELECT start_installed FROM params) + 1)) * INTERVAL '1 day')::date AS installed,
    round((49.20 + random() * 0.22)::numeric, 6) AS coord_x,
    round((-123.20 + random() * 0.22)::numeric, 6) AS coord_y
  FROM meter_sequence
  JOIN city_list ON city_list.city_rank = ((meter_idx - 1) % 5) + 1
)
INSERT INTO meters (meter_id, city, district, installed, coord_x, coord_y)
SELECT meter_id, city, district, installed, coord_x, coord_y
FROM meters_to_insert
ON CONFLICT (meter_id) DO NOTHING;
