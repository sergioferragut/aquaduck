# PLATFORM.md — Technical Stack & Architecture

## TigerData Cloud (TimescaleDB)

- **Service:** TigerData Cloud (managed TimescaleDB on Postgres 16)
- **Connection:** via `.env` — `TIGERDATA_HOST`, `TIGERDATA_PORT`, `TIGERDATA_DB`, `TIGERDATA_USER`, `TIGERDATA_PASSWORD`
- **Client libs:** `psycopg2-binary` (sync scripts), `asyncpg` (throughput benchmarking)
- **TimescaleDB version:** 2.x — hierarchical continuous aggregates are available
- **Documentation source:** use the TigerData MCP server for TigerData-specific docs, API guidance, and platform validation when it is available.

## Current schema state

### Hypertable: `meter_readings`
```sql
meter_id      TEXT             NOT NULL
ts            TIMESTAMPTZ      NOT NULL
reading_m3    DOUBLE PRECISION NOT NULL   -- cumulative, monotonically increasing per meter
interval_m3   DOUBLE PRECISION NOT NULL   -- per-5-min delta; Normal(0.21, 0.03) clipped [0.05, 0.8]
```
- Chunk interval: **1 day**
- Compression: enabled after **14 days**, `segmentby = meter_id`, `orderby = ts DESC`
- Retention policy: drop raw after **12 months**
- Index: `(meter_id, ts DESC)`

### Dimension table: `meters`
```sql
meter_id    TEXT PRIMARY KEY
city        TEXT              -- Vancouver, Surrey, Burnaby, Richmond, Delta
district    TEXT
installed   DATE
coord_x     FLOAT4
coord_y     FLOAT4
```
- Simplifying assumption: meters do not change location, so metadata and pure meter readings are kept separate.
- Index: `(city)`

### Continuous aggregates (hierarchy)
```
meter_readings → hourly_usage → daily_usage
```
- `hourly_usage`: `time_bucket('1 hour', ts)`, per `meter_id`, refresh every 1h, lag 1h
- `daily_usage`: built FROM `hourly_usage` (not raw), `time_bucket('1 day', bucket)`, refresh every 1h
- `daily_usage` source is explicitly `hourly_usage` to preserve the hierarchical CAgg design and avoid scanning raw `meter_readings`

## Grafana Cloud

- **Datasource:** native Postgres connector pointed at TigerData Cloud
- **Grafana macros in use:**
  - `$__timeFilter(ts)` — all panels
  - `$__timeGroupAlias(ts, $__interval)` — time series auto-bucketing
- **Dashboard template variables:**
  - `$meter_id` — multi-value, text, from `SELECT DISTINCT meter_id FROM meters LIMIT 500`
  - `$city` — single-value, text, from `SELECT DISTINCT city FROM meters`
- **Dashboard files:** `grafana/dashboards/`

## Demo data profile

| Scenario | Meters | Days seeded | Raw rows | Est. compressed |
|---|---|---|---|---|
| Dev/quick | 1,000 | 30 | ~3.6M | ~240MB |
| Demo baseline | 10,000 | 90 | ~108M | ~720MB |
| Scale demo | 100,000 | 90 | ~1.08B | ~7.2GB |

Seed script: `scripts/seed_data.py --meters N --days D --city CITY`

## Python environment

- Python 3.11+
- `requirements.txt` at repo root
- Key packages: `psycopg2-binary`, `asyncpg`, `python-dotenv`, `faker`, `tqdm`, `click`
- Scripts use COPY via `psycopg2.copy_expert` — not individual INSERTs
