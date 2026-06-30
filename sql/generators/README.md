# SQL Generators

This folder contains pure-SQL data generators for the AquaDuck POC. Use these scripts to create synthetic meter metadata and raw meter readings directly in the database without Python.

## Workflow

1. Generate meter metadata first:
   ```bash
   psql -v meters=1000 -v start_installed='2025-01-01' -v end_installed='2025-03-01' -f sql/generators/generate_meters.sql
   ```
2. Generate meter readings after the meters exist:
   ```bash
   psql -v rate=12 -v start_ts='2025-01-01T00:00:00Z' -v end_ts='2025-01-31T23:55:00Z' -f sql/generators/generate_meter_readings.sql
   ```

## Parameters

- `meters`: number of unique meter rows to create in `meters`
- `start_installed`: earliest installation date for generated meters
- `end_installed`: latest installation date for generated meters
- `rate`: target readings per meter per hour (used by `generate_meter_readings.sql`)
- `start_ts`: beginning of the reading history to generate
- `end_ts`: end of the reading history to generate

## Referential integrity

- `generate_meter_readings.sql` reads from the existing `meters` table.
- It only generates readings for `meter_id`s that already exist in `meters`.
- Install dates in `meters` are used as a lower bound for generated readings.

## Notes

- Both scripts use standard PostgreSQL SQL and can be run from `psql` against the target database.
- If records already exist, the meter generator uses `ON CONFLICT DO NOTHING` to avoid duplicate meter IDs.
- The readings generator assumes `meters` contains valid `meter_id` and `installed` values.
- The meter reading generator builds `reading_m3` as a cumulative sum of `interval_m3`, starting from zero for each meter.

## Validation

After loading, verify the first few readings for a meter with:

```sql
SELECT meter_id, ts, reading_m3, interval_m3
FROM meter_readings
WHERE meter_id = 'WM-100000'
ORDER BY ts
LIMIT 10;
```

or run the automated validator:

```bash
psql -f sql/generators/validate_readings.sql
```

The validator checks that `reading_m3` equals the running sum of `interval_m3` for each meter.
