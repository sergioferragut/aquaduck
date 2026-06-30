# PROCESS.md — Workflow & Standards

## Vibe log habit

After completing any significant operation — schema change, script refactor, bug fix, Grafana panel work, performance investigation — update `vibe-log.md` with:
- The non-obvious decision made and why
- Any bug encountered and how it was fixed (rule form, so it applies to future work)
- Performance findings (query plans, timings, before/after)

At the end of every completed user prompt, ask: **"Should I log this in the vibe-log?"**

Do not ask for trivial operations (running a query, checking a count, reading a file). Do ask whenever code was changed, a schema was modified, a Grafana panel was fixed, or a non-obvious debugging path was taken.

---

## Development flow

1. **Schema changes** → write to `sql/migrations/NNNN_description.sql`, consult the TigerData MCP server for feature and syntax guidance when available, run manually, update `context/PLATFORM.md`
2. **Data generation** → use pure SQL generators in `sql/generators/` instead of Python when possible. Run `sql/generators/generate_meters.sql` first, then `sql/generators/generate_meter_readings.sql`.
3. **Query validation** → run `scripts/validate_schema.py` after any schema change; capture EXPLAIN output
4. **Grafana** → build panel SQL in psql first, confirm result shape, then wire into Grafana; export JSON to `grafana/dashboards/`
5. **Demo prep** → run `docs/demo-script.md` end-to-end in a clean session before the customer call

## Scale-up demo mechanics

### Ingestion benchmark (`scripts/benchmark_ingest.py`)

The script simulates load at increasing parallelism to show throughput scaling live:

```
--workers 1   →  baseline (single COPY stream)
--workers 4   →  4× parallel writers, partitioned by meter_id range
--workers 8   →  8× parallel writers
--meters N    →  scale the device count (100K, 250K, 500K equivalent row rate)
```

Output format (printed to stdout, one line per second):
```
[worker=4 | elapsed=12s] 487,200 rows/sec | total: 5.8M rows | lag: 0.3s
```

The script does NOT need to actually insert 500K meters worth of data — it generates batches at the equivalent row rate and measures COPY throughput. Use `--dry-run` to simulate without writing.

### Query contrast demo (`sql/queries/demo_contrast.sql`)

Two queries that produce identical output, demonstrating the performance difference:

**Query A — raw scan (the "before"):**
```sql
-- Run this first. Show EXPLAIN ANALYZE. Highlight rows scanned.
SELECT time_bucket('1 day', ts) AS day, SUM(interval_m3)
FROM meter_readings
WHERE ts >= NOW() - INTERVAL '30 days'
GROUP BY day ORDER BY day;
```

**Query B — continuous agg (the "after"):**
```sql
-- Same result. Show EXPLAIN ANALYZE. Same output, fraction of the work.
SELECT day, SUM(daily_usage_m3)
FROM daily_usage
WHERE day >= NOW() - INTERVAL '30 days'
GROUP BY day ORDER BY day;
```

Capture both EXPLAIN outputs in `docs/perf-results.md` before the demo.

### Grafana contrast demo

In the operational dashboard, have two panels side by side:
- Panel A: query hits `meter_readings` directly (slow, for contrast)
- Panel B: query hits `daily_usage` (fast, production path)

Open Grafana panel inspector (Query tab) during demo to show execution time difference visually.

## TigerData MCP tools

Use the TigerData MCP server (`mcp__tiger__*`) for any question about TimescaleDB or TigerData Cloud API before writing SQL or editing migrations. Prefer MCP over web search for this project.

| Tool | When to use |
|---|---|
| `mcp__tiger__search_docs` | Look up function signatures, WITH clause options, policy syntax, deprecations |
| `mcp__tiger__db_execute_query` | Run ad-hoc SQL against the live service without leaving the editor |
| `mcp__tiger__service_get` | Fetch cluster characteristics (CPU, memory, region) for preflight/reports |
| `mcp__tiger__service_list` | List available services when the target service ID is unknown |

Search tips:
- Use `semanticWeight: 0.5` for a keyword+semantic blend on API lookups
- Use `semanticWeight: 0.7` (default) for conceptual questions
- Always verify deprecated function names (e.g. `compress_chunk` → `convert_to_columnstore`, `add_compression_policy` → `add_columnstore_policy`) before writing migrations

## SQL conventions

```sql
-- UPPERCASE keywords, snake_case identifiers
-- One clause per line, 2-space indent inside SELECT
-- Always alias time_bucket output: AS day, AS hour, AS bucket
-- Always bound ts with WHERE ts >= ... for meter_readings queries
-- Comment any non-obvious parameter (chunk interval, compression policy, etc.)
-- Include rollback block as comment at bottom of every migration file
```

### psql variable substitution in migration files

Use `:varname` (unquoted) to interpolate a psql variable into SQL text.
To build a schema-qualified string literal, concatenate with `||`:

```sql
-- CORRECT: :'schema' expands to 'demo_10k' (SQL string literal); || appends the suffix
-- Result sent to PostgreSQL: 'demo_10k' || '.meter_readings'  →  'demo_10k.meter_readings'
SELECT add_columnstore_policy(:'schema'||'.meter_readings', after => INTERVAL '1 day');

-- WRONG: :schema expands to demo_10k (unquoted); PostgreSQL reads it as a column reference
-- Error: column "demo_10k" does not exist
SELECT add_columnstore_policy(:schema||'.meter_readings', ...);

-- WRONG: psql does not expand :schema when embedded inside a string literal
-- Result: the literal string ':schema.meter_readings' is passed unchanged
SELECT add_columnstore_policy(':schema.meter_readings', ...);
```

Rule of thumb:
- `:"schema"` → `"demo_10k"` — use for SQL **identifiers** (table/schema names in DDL)
- `:'schema'` → `'demo_10k'` — use for SQL **string literals** (function arguments)
- `:schema`   → `demo_10k`   — use only where a bare word is valid (e.g. `SET search_path TO :schema`)

For `CALL` statements (e.g. `refresh_continuous_aggregate`), either:
- Use an unqualified name (relies on `SET search_path TO :schema, public` at top of file), or
- Use `:schema||'.view_name'`

For `WHERE` clauses comparing against schema/hypertable name columns, use `current_schema()`:
```sql
WHERE hypertable_schema = current_schema()
```

When running migration SQL files, capture SQL statements and output to `logs/NNNN_description.log` using:

```bash
psql -e -v ON_ERROR_STOP=1 "postgres://${TIGERDATA_USER}:${TIGERDATA_PASSWORD}@${TIGERDATA_HOST}:${TIGERDATA_PORT}/${TIGERDATA_DB}?sslmode=require" -f sql/migrations/0001_create_schema.sql > logs/0001_create_schema.log 2>&1
```

This preserves a per-migration execution record with the executed SQL and stops on the first error.

## Python conventions

```python
# Required top-of-file docstring: what the script does + usage example
# argparse for all CLI args; no positional args (named flags only)
# Credentials from .env via python-dotenv — never hardcoded
# psycopg2.copy_expert for bulk inserts — not executemany
# Progress to stderr via tqdm; results/data to stdout
# --dry-run flag on any script that writes to the database
# if __name__ == '__main__': main()
```

## Testing approach (POC-grade)

- No unit test suite required — this is a demo, not production code
- Every SQL file in `sql/queries/` must run without error on the dev dataset
- `scripts/validate_schema.py` must pass (checks hypertable, CAggs, indexes, row counts)
- EXPLAIN ANALYZE output for the three key demo queries must be captured in `docs/perf-results.md`
- Grafana dashboards must render without errors on the seeded dataset

## Demo-ready checklist (run before every customer session)

```
[ ] .env is populated with live TigerData Cloud credentials
[ ] meter_readings has > 1M rows (SELECT count(*) FROM meter_readings)
[ ] hourly_usage and daily_usage show data (SELECT max(bucket) FROM hourly_usage)
[ ] validate_schema.py passes all checks
[ ] Grafana dashboard loads and shows data in all panels
[ ] benchmark_ingest.py --dry-run --workers 4 completes without errors
[ ] demo_contrast.sql produces identical row counts for both queries
[ ] docs/perf-results.md has current EXPLAIN ANALYZE captures
```

After each demo prep step, record the result in `build/demo-log.md`.
Use a separate line item for schema migration, meter generation, reading generation, and CAgg validation.

## Git conventions

- Commit messages: `type: short description` (type = feat / fix / sql / docs / chore)
- Never commit `.env` — only `.env.example` with dummy values
- Commit `grafana/dashboards/*.json` after every dashboard change (version control for dashboards)
- Tag the repo before each customer demo: `git tag demo-YYYY-MM-DD`
