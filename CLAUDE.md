# AquaDuck IoT Time-Series Platform — Claude Code Context

## Project snapshot

AquaDuck.io residential water monitoring platform. Migrating from vanilla PostgreSQL to TigerData Cloud (TimescaleDB) to handle a growing IoT time-series workload: 100K flow sensors → 500K by 2028, each reporting 5 readings/hour. Grafana is the visualization layer for both operational dashboards and customer-facing analytics.

**This is a pre-sales / POC engagement.** The goal is a working demo that proves the architecture, not production hardening. Build things that are real, runnable, and explainable to an engineering team.

---

## Context files — read before starting any task

| File | When to read it |
|---|---|
| `context/PLATFORM.md` | Before touching schema, queries, or Grafana config |
| `context/PRODUCT.md` | Before building any dashboard, API, or data generator |
| `context/PROCESS.md` | Before writing any SQL migration or Python script |
| `context/PROFILE.md` | Tone and communication calibration |

---

## Core principles

- **Simplicity first.** This is a POC. Prefer readable SQL and straightforward Python over clever abstractions. If it needs a diagram to explain, simplify it.
- **TimescaleDB idioms over generic Postgres.** Use `time_bucket()`, continuous aggregates, and compression policies — not hand-rolled partitioning or cron jobs.
- **No hardcoded secrets.** Credentials always via `.env` + `python-dotenv`. Never in SQL files or notebooks.
- **Use TigerData MCP server when available.** Prefer the TigerData MCP server for TigerData/TimescaleDB documentation, feature validation, and platform-specific guidance.
- **Local MCP config convention.** Store the local Tiger MCP client definition in `.claude/settings.json` under `mcpServers.tiger` with `command: tiger` and `args: ["mcp", "start"]`.
- **Explain the trade-offs.** Every non-obvious design choice (chunk interval, compression segmentby, retention window) should have a one-line comment explaining why.
- **Demo-ready output.** SQL queries should produce clean, readable result sets. Scripts should have a `--dry-run` flag where destructive.
- **Ask before assuming.** If a requirement is ambiguous — especially around data volumes, retention, or Grafana panel behavior — ask rather than guess.

---

## Stack at a glance

```
TigerData Cloud (TimescaleDB on managed Postgres)
  └── meter_readings     hypertable, 7-day chunks
  └── meters             dimension table
  └── hourly_usage       continuous aggregate (1h)
  └── daily_usage        continuous aggregate (1d, built from hourly_usage)

Python (3.11+)
  └── psycopg2 / asyncpg for ingestion scripts
  └── faker + random for synthetic data generation
  └── python-dotenv for credential management

Grafana Cloud
  └── TimescaleDB datasource (native Postgres connector)
  └── Dashboards: operational monitoring + customer analytics
```

---

## Key schema decisions (carry forward in all tasks)

```sql
-- Hypertable
CREATE TABLE meter_readings (
  meter_id     TEXT             NOT NULL,
  ts           TIMESTAMPTZ      NOT NULL,
  reading_m3   DOUBLE PRECISION NOT NULL,   -- cumulative, always increasing
  interval_m3  DOUBLE PRECISION NOT NULL    -- per-interval delta (5-min window)
);
SELECT create_hypertable('meter_readings', 'ts', chunk_time_interval => INTERVAL '1 day');

-- Compression (applied after 14 days)
ALTER TABLE meter_readings SET (
  timescaledb.compress,
  timescaledb.compress_segmentby = 'meter_id',  -- groups readings per device for delta encoding
  timescaledb.compress_orderby   = 'ts DESC'    -- recent-first for dashboard queries
);

-- Dimension table (metadata separate from fact table)
-- Simplifying assumption: meters do not change location, so separate
-- the feed into meter/location metadata and pure meter readings.
CREATE TABLE meters (
  meter_id   TEXT PRIMARY KEY,
  city       TEXT,
  district   TEXT,
  installed  DATE,
  coord_x    FLOAT4,
  coord_y    FLOAT4
);

-- Indexes
CREATE INDEX ON meter_readings (meter_id, ts DESC);
CREATE INDEX ON meters (city);
```

---

## Continuous aggregate hierarchy

```
meter_readings (raw, 7-day chunks)
  └── hourly_usage  (time_bucket 1h, per meter_id)
        └── daily_usage  (time_bucket 1d, built FROM hourly_usage — not raw)
```

Dashboard queries target `daily_usage` or `hourly_usage`. Never scan `meter_readings` directly for aggregation in Grafana panels.

---

## Data volumes (use these in scripts and comments)

| Milestone | Sensors | Rows/day | Rows/year (raw) | Compressed (est. 15×) |
|---|---|---|---|---|
| Today | 100K | 12M | 4.4B | ~290GB |
| 2026 | 150K | 18M | 6.6B | ~440GB |
| 2028 | 500K | 60M | 21.9B | ~1.46TB |

---

## Grafana integration rules

- Use `$__timeFilter(ts)` macro in all panel queries — never hardcode time ranges.
- Use `$__timeGroupAlias(ts, $__interval)` for auto-bucketing in time series panels.
- Variable `$meter_id` (multi-value, text) should be available on all dashboards.
- Variable `$city` for city-level fan-out panels.
- Prefer `daily_usage` or `hourly_usage` as the FROM source in all Grafana queries.

---

## Files Claude should not touch

See `.claudeignore`. In general: `.env`, any file containing credentials, and generated migration output without explicit instruction.
