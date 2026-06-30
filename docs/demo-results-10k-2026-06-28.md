# AquaDuck Demo Results — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-28 14:23 |
| **Host** | `jj2pisvltz.c4d0n9ctvp.tsdb.cloud.timescale.com` |

---


## Step 1 — Pre-flight Check

Verifying the database connection and confirming all objects are in place.

- ✓ meter_readings: 109,200,000 rows
- ✓ meters: 10,000 rows
- ✓ hourly_usage (CAgg): 21,840,000 rows
- ✓ daily_usage  (CAgg): 910,000 rows

**All systems go.**


## Step 2 — Schema Tour


### meter_readings — the hypertable

Raw time-series facts. Every sensor reading lands here.
Partitioned automatically by day (chunks); compressed after 14 days.
The composite index on (meter_id, ts DESC) makes single-device lookups instant.

```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = current_schema()
  AND table_name   = 'meter_readings'
ORDER BY ordinal_position
```

| column_name | data_type |
| --- | --- |
| meter_id | text |
| ts | timestamp with time zone |
| reading_m3 | double precision |
| interval_m3 | double precision |

```sql
SELECT
  count(*)                AS total_chunks,
  min(range_start)::date  AS earliest_chunk,
  max(range_end)::date    AS latest_chunk
FROM timescaledb_information.chunks
WHERE hypertable_schema = current_schema()
  AND hypertable_name   = 'meter_readings'
```

| total_chunks | earliest_chunk | latest_chunk |
| --- | --- | --- |
| 91 | 2026-03-30 | 2026-06-29 |


### meters — dimension table

Static metadata: city, district, install date, coordinates.
Kept separate from the hypertable so metadata never bloats the time-series chunks.
Joined at query time when city-level aggregation is needed.

```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = current_schema()
  AND table_name   = 'meters'
ORDER BY ordinal_position
```

| column_name | data_type |
| --- | --- |
| meter_id | text |
| city | text |
| district | text |
| installed | date |
| coord_x | real |
| coord_y | real |


### Continuous aggregates — pre-materialized rollups

TimescaleDB refreshes hourly and daily totals automatically in the background.
hourly_usage is built from raw readings; daily_usage is built from hourly_usage.
Dashboard queries hit these views. The raw table is never re-scanned.

```sql
SELECT view_name, materialized_only, compression_enabled
FROM timescaledb_information.continuous_aggregates
WHERE view_schema = current_schema()
ORDER BY view_name
```

| view_name | materialized_only | compression_enabled |
| --- | --- | --- |
| daily_usage | True | False |
| hourly_usage | True | False |


## Step 3 — Dataset Overview

What is currently in the database.

```sql
SELECT
  count(*)                        AS total_readings,
  count(DISTINCT meter_id)        AS meters,
  min(ts)::date                   AS earliest,
  max(ts)::date                   AS latest,
  (max(ts)::date - min(ts)::date) AS days_covered
FROM meter_readings
```

| total_readings | meters | earliest | latest | days_covered |
| --- | --- | --- | --- | --- |
| 109200000 | 10000 | 2026-03-30 | 2026-06-28 | 90 |

```sql
SELECT city, count(*) AS meters
FROM meters
GROUP BY city
ORDER BY city
```

| city | meters |
| --- | --- |
| Burnaby | 2000 |
| Delta | 2000 |
| Richmond | 2000 |
| Surrey | 2000 |
| Vancouver | 2000 |


## Step 4 — Query Performance Contrast


### 4a — Point Lookup

We picked a random meter from the meters table to use as our example.
The meter_id and timestamp below are live values from the database — nothing is hardcoded.

- **Meter selected:** `WM-104580` (Vancouver District 1, Vancouver)
- **Anchor timestamp:** `2026-06-28 23:48:00+00:00`

Fetching that exact row. The index on `(meter_id, ts DESC)` makes this a seek — not a scan.

```sql
SELECT meter_id, ts, reading_m3, interval_m3
FROM meter_readings
WHERE meter_id = 'WM-104580'
  AND ts       = '2026-06-28 23:48:00+00:00'
```

| meter_id | ts | reading_m3 | interval_m3 |
| --- | --- | --- | --- |
| WM-104580 | 2026-06-28 23:48:00+00:00 | 2292.5017658541865 | 0.21422385695233725 |

**23 ms** — single index seek on a 109M-row table


### 4b — Single-Meter 30-Day Trend (WM-104580)

Customer portal query: daily consumption for WM-104580 over the last 30 days.
Raw uses the index efficiently for a single meter. The CAgg is still faster:
it reads one pre-aggregated row per day instead of ~120 raw readings.

```sql
-- Query A: raw scan
SELECT
  time_bucket('1 day', ts)            AS day,
  round(SUM(interval_m3)::numeric, 4) AS daily_m3
FROM meter_readings
WHERE meter_id = 'WM-104580'
  AND ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day
```

```sql
-- Query B: continuous aggregate
SELECT
  day,
  round(daily_usage_m3::numeric, 4) AS daily_m3
FROM daily_usage
WHERE meter_id = 'WM-104580'
  AND day >= date_trunc('day', NOW() - INTERVAL '30 days')
ORDER BY day
```

Both return 31 rows — identical output. First 5 shown:

| day | daily_m3 |
| --- | --- |
| 2026-05-29 00:00:00+00:00 | 25.2370 |
| 2026-05-30 00:00:00+00:00 | 25.1837 |
| 2026-05-31 00:00:00+00:00 | 25.1228 |
| 2026-06-01 00:00:00+00:00 | 25.2226 |
| 2026-06-02 00:00:00+00:00 | 25.0348 |

*... 26 more rows*

| Query | Execution time |
|---|---|
| Raw scan (meter_readings) | **37 ms** |
| CAgg query (daily_usage) | **24 ms** |
| **Speedup** | **~2×** |


### 4c — City-Level 30-Day Trend (Vancouver)

Ops dashboard query: total daily consumption across all meters in Vancouver.
Uses the same city as our randomly chosen meter — WM-104580 is one of them.
Raw must join meter_readings to meters and aggregate across thousands of devices.

```sql
-- Query A: raw scan with join
SELECT
  time_bucket('1 day', mr.ts)             AS day,
  round(SUM(mr.interval_m3)::numeric, 2)  AS total_m3
FROM meter_readings mr
JOIN meters m USING (meter_id)
WHERE mr.ts >= date_trunc('day', NOW() - INTERVAL '30 days')
  AND m.city = 'Vancouver'
GROUP BY day
ORDER BY day
```

```sql
-- Query B: continuous aggregate with join
SELECT
  du.day,
  round(SUM(du.daily_usage_m3)::numeric, 2) AS total_m3
FROM daily_usage du
JOIN meters m USING (meter_id)
WHERE du.day >= date_trunc('day', NOW() - INTERVAL '30 days')
  AND m.city = 'Vancouver'
GROUP BY du.day
ORDER BY du.day
```

Both return 31 rows. First 5 shown:

| day | total_m3 |
| --- | --- |
| 2026-05-29 00:00:00+00:00 | 50398.46 |
| 2026-05-30 00:00:00+00:00 | 50399.43 |
| 2026-05-31 00:00:00+00:00 | 50397.13 |
| 2026-06-01 00:00:00+00:00 | 50398.80 |
| 2026-06-02 00:00:00+00:00 | 50400.93 |

*... 26 more rows*

| Query | Execution time |
|---|---|
| Raw scan (Vancouver) | **3,102 ms** |
| CAgg query (Vancouver) | **66 ms** |
| **Speedup** | **~47×** |


### 4d — Full-Fleet 30-Day Daily Totals (all cities)

The worst case for a vanilla Postgres setup: every meter, every city, last 30 days.
This is what an unoptimized dashboard runs on every page load.
At 100K meters this is already painful. At 500K it becomes unusable.

```sql
-- Query A: raw scan — all meters, all cities
SELECT
  time_bucket('1 day', ts)            AS day,
  round(SUM(interval_m3)::numeric, 2) AS total_m3
FROM meter_readings
WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day
```

```sql
-- Query B: continuous aggregate — same result, pre-materialized
SELECT
  day,
  round(SUM(daily_usage_m3)::numeric, 2) AS total_m3
FROM daily_usage
WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day
```

Both return 31 rows — identical output. First 5 shown:

| day | total_m3 |
| --- | --- |
| 2026-05-29 00:00:00+00:00 | 251987.90 |
| 2026-05-30 00:00:00+00:00 | 251997.00 |
| 2026-05-31 00:00:00+00:00 | 252006.22 |
| 2026-06-01 00:00:00+00:00 | 252008.81 |
| 2026-06-02 00:00:00+00:00 | 252002.70 |

*... 26 more rows*

| Query | Execution time |
|---|---|
| Raw scan (all meters) | **3,212 ms** |
| CAgg query (all meters) | **64 ms** |
| **Speedup** | **~50×** |


## Step 6 — Scale Projection

The schema does not change as meter count grows.
TimescaleDB absorbs the volume increase through chunking and compression.
The CAgg queries stay equally fast at 500K meters — they read
pre-materialized rows, not raw history.

| Milestone | Sensors | Rows / day | Rows / year (raw) | Compressed (est. 15×) |
| --- | --- | --- | --- | --- |
| Today | 100K | 12M | 4.4B | ~290 GB |
| 2026 | 150K | 18M | 6.6B | ~440 GB |
| 2028 | 500K | 60M | 21.9B | ~1.46 TB |


## Step 7 — Grafana — Operational Dashboard

Switch to the browser now to show the live Grafana dashboard.
The dashboard queries daily_usage and hourly_usage — the same CAgg views
that produced sub-100ms results in the terminal just now.

Key panels to highlight:
• Real-time ingestion rate (rows/sec, last 5 min)
• Sensor health — meters not reporting in the last hour
• City-level daily consumption trend
• Customer portal: single-meter 30-day rolling usage


## Step 8 — Lakehouse Architecture Path

For history beyond 12 months, storage economics change.
TimescaleDB's data tiering exports cold chunks to S3 as Parquet automatically —
no ETL pipeline, no schema changes, no application rewrites.

Operational window  (0–12 months):  TimescaleDB, sub-second dashboard queries
Cold history        (12 months+):   S3 / Parquet via tiering, queryable via FDW

The query interface stays identical. The application does not know the difference.
Only the storage layer changes — and it changes automatically on a policy you define.

---

*End of demo.*

