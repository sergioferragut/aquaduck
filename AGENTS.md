# AGENTS.md — Agentic Task Guide

> Read CLAUDE.md first. This file extends it with task-specific guidance for autonomous work.

---

## What this project is

A pre-sales POC demonstrating TigerData Cloud (TimescaleDB) for AquaDuck.io — an IoT water metering company migrating from PostgreSQL. The deliverables are: working schema with sample data, ingestion scripts, continuous aggregates, and Grafana dashboards that prove the architecture holds under realistic load.

**Audience for everything you build:** AquaDuck's engineering team. They know SQL and Python. They will run your scripts and read your queries. Make everything legible.

---

## Agentic task permissions

### You may do autonomously
- Read any file in the repo
- Write or modify SQL files under `sql/`
- Write or modify Python scripts under `scripts/`
- Write or modify Grafana dashboard JSON under `grafana/`
- Write to `context/` files when explicitly asked to update them
- Run `psql` or Python scripts against the dev database (credentials from `.env`)
- Generate synthetic data using the seed scripts
- `git add` and `git commit` after completing a clearly scoped task

### Always ask before doing
- Dropping or truncating any table (including in dev)
- Changing chunk interval on an existing hypertable (requires migrate + verify)
- Changing `compress_segmentby` or `compress_orderby` on compressed data
- Running any `add_retention_policy` or `add_compression_policy` for the first time
- Modifying `.env` or any credential file
- Pushing to remote git

### Never do
- Hardcode credentials, connection strings, or API keys in any file
- Run destructive SQL without a `--dry-run` path or explicit user confirmation
- Generate more than 1M synthetic rows in a single script run without a `--limit` flag
- Modify `CLAUDE.md` or `AGENTS.md` without being explicitly asked

---

## Task patterns

### Schema migration task
1. Read `context/PLATFORM.md` for current schema state.
2. Write migration SQL to `sql/migrations/NNNN_description.sql`.
3. Include a rollback block as a comment at the bottom of the file.
4. Verify with `\d+ meter_readings` and `SELECT * FROM timescaledb_information.hypertables;`.
5. Update `context/PLATFORM.md` to reflect the new state.

### Synthetic data generation task
1. Read `scripts/seed_data.py` if it exists; extend rather than replace.
2. Use realistic distributions: `reading_m3` monotonically increases per meter; `interval_m3` ~ Normal(0.21, 0.03) clipped to [0.05, 0.8].
3. Meter IDs: `WM-{100000..999999}`. Cities: Vancouver, Surrey, Burnaby, Richmond, Delta.
4. Default: generate 30 days of data for 1,000 meters unless `--meters` and `--days` are passed.
5. Use COPY (via `psycopg2.copy_expert`) not individual INSERTs.

### Continuous aggregate task
1. Always build daily agg FROM `hourly_usage`, not from `meter_readings`.
2. Add `add_continuous_aggregate_policy()` immediately after `CREATE MATERIALIZED VIEW`.
3. Run `CALL refresh_continuous_aggregate('hourly_usage', NULL, NULL);` after creation to backfill.
4. Verify with `SELECT * FROM timescaledb_information.continuous_aggregates;`.

### Data model assumption
- Meters do not change location, so metadata and pure meter readings are kept separate.

### Grafana dashboard task
1. Export dashboard JSON to `grafana/dashboards/{dashboard-name}.json`.
2. All panels must use `$__timeFilter(ts)` and reference `hourly_usage` or `daily_usage`.
3. Include a template variable definition block for `$meter_id` and `$city` in the JSON.
4. Write a `grafana/README.md` explaining how to import each dashboard and what each panel shows.

### Performance validation task
1. Use `EXPLAIN (ANALYZE, BUFFERS)` for every query being validated.
2. Capture baseline (vanilla Postgres path) vs. optimized (TimescaleDB with CAgg) for comparison.
3. Write results to `docs/perf-results.md` in a table: query, rows scanned, execution time, notes.
4. Flag any query with p99 > 500ms on the dev dataset as a concern.

---

## Repository layout

```
aquaduck-tigerdata/
├── CLAUDE.md                  ← Master context (read first)
├── AGENTS.md                  ← This file
├── .env                       ← Credentials (never commit)
├── .env.example               ← Committed template with dummy values
├── context/
│   ├── PLATFORM.md            ← Schema state, TigerData Cloud config, Grafana setup
│   ├── PRODUCT.md             ← AquaDuck business context, use cases, dashboard requirements
│   ├── PROCESS.md             ← SQL style, Python conventions, testing approach
│   └── PROFILE.md             ← SA/pre-sales context, demo expectations
├── sql/
│   ├── migrations/            ← Numbered migration files (0001_, 0002_, ...)
│   ├── continuous_aggs/       ← CAgg definitions and refresh policies
│   ├── indexes/               ← Index definitions
│   └── queries/               ← Named demo queries (point_lookup.sql, rolling_30d.sql, etc.)
├── scripts/
│   ├── seed_data.py           ← Synthetic data generator (COPY-based)
│   ├── validate_schema.py     ← Runs EXPLAIN ANALYZE on key queries, prints summary
│   └── grafana_provision.py   ← Pushes dashboard JSON to Grafana Cloud API
├── grafana/
│   ├── dashboards/            ← Dashboard JSON exports
│   └── README.md              ← Import instructions
└── docs/
    ├── perf-results.md        ← Benchmark results
    └── demo-script.md         ← Step-by-step talking points for the live demo
```

---

## SQL style conventions

```sql
-- Keywords: UPPERCASE
-- Identifiers: snake_case
-- One clause per line; indent with 2 spaces
-- Always alias time_bucket output as 'bucket' or 'day' or 'hour' — never leave unnamed
-- Always include WHERE ts >= ... AND ts < ... bounds on meter_readings queries
-- Comment non-obvious choices inline

SELECT
  time_bucket('1 day', ts) AS day,
  meter_id,
  SUM(interval_m3)          AS daily_usage_m3
FROM hourly_usage
WHERE ts >= NOW() - INTERVAL '30 days'
  AND city = $1
GROUP BY day, meter_id
ORDER BY day DESC;
```

---

## Python conventions

```python
# Use psycopg2 for sync scripts, asyncpg for anything needing throughput benchmarking
# Always use context managers: with conn.cursor() as cur:
# Load credentials exclusively from .env via python-dotenv
# Every script has: if __name__ == '__main__': main() + argparse
# Print progress to stderr, data/results to stdout (keeps output pipeable)
# Required top-of-file comment: what the script does, usage example
```

---

## Environment variables expected in `.env`

```
TIGERDATA_HOST=
TIGERDATA_PORT=5432
TIGERDATA_DB=aquaduck
TIGERDATA_USER=
TIGERDATA_PASSWORD=
GRAFANA_URL=
GRAFANA_API_KEY=
```

---

## Demo checkpoints — what "done" looks like

A task is complete when ALL of these pass:

- [ ] `validate_schema.py` runs without errors
- [ ] `SELECT count(*) FROM meter_readings;` returns > 0
- [ ] `SELECT * FROM timescaledb_information.continuous_aggregates;` shows `hourly_usage` and `daily_usage`
- [ ] Point lookup query (`sql/queries/point_lookup.sql`) returns in < 10ms on dev dataset
- [ ] Daily aggregate query hits `daily_usage`, not raw table (confirmed via EXPLAIN)
- [ ] At least one Grafana dashboard imports cleanly and shows data
- [ ] No `.env` values appear in any committed file (`git grep` clean)
