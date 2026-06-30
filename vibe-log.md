# AquaDuck Vibe Log

Running record of non-obvious decisions made during the build.

---

## Initial design (pre-2026-06-28)

- **Static meter location assumption:** meters do not change location, so metadata and raw readings are separated into `meters` and `meter_readings` tables.
- **Schema design:** initial migration includes `meters`, `meter_readings`, hypertable creation, compression settings, indexes, and hierarchical CAggs `hourly_usage` and `daily_usage`.
- **Chunk interval:** `1 day` for `meter_readings` — keeps chunk row count manageable as meter volume grows toward 500K sensors.
- **MCP usage policy:** use the TigerData MCP server for TigerData-specific docs, feature validation, and platform guidance when available.
- **MCP local config:** `tiger mcp start` added to `.claude/settings.json` under `mcpServers` so the Tiger MCP client starts locally.
- **SQL generators:** `sql/generators/generate_meters.sql` and `sql/generators/generate_meter_readings.sql` for pure-SQL synthetic data generation.
- **Meter reading cumulative logic:** `generate_meter_readings.sql` computes `interval_m3` per row and derives `reading_m3` as a cumulative sum starting from zero per meter.

---

## 2026-06-28

### Switched to TigerData Hypercore API (columnstore)

TigerData Cloud runs TimescaleDB ≥ 2.23.0, which ships Hypercore. The old compression API is deprecated:

| Old | New |
|---|---|
| `ALTER TABLE SET (timescaledb.compress, timescaledb.compress_segmentby, timescaledb.compress_orderby)` | `WITH (tsdb.segmentby, tsdb.orderby)` at CREATE time, or `ALTER TABLE SET (timescaledb.enable_columnstore, ...)` |
| `SELECT add_compression_policy(...)` | `CALL add_columnstore_policy(...)` |
| `SELECT remove_compression_policy(...)` | `SELECT remove_columnstore_policy(...)` |
| `SELECT compress_chunk(...)` | `SELECT convert_to_columnstore(...)` |

### meter_readings is now a single CREATE TABLE statement

`CREATE TABLE ... WITH (tsdb.hypertable, tsdb.segmentby, tsdb.orderby, tsdb.chunk_interval)` replaces four separate statements (CREATE TABLE + create_hypertable + ALTER TABLE SET + add_compression_policy). The WITH clause auto-creates a columnstore policy with `after = chunk_interval`.

### Compression policy intervals

Chosen for the demo — not production defaults:

| Table | after | Rationale |
|---|---|---|
| `meter_readings` | 1 day (= chunk_interval) | Auto-created by WITH clause; 1-day buffer for late sensor data |
| `hourly_usage` | 1 hour | CAgg data is read-only once materialized |
| `daily_usage` | 1 day | Aligns with daily rollup boundary |

### psql variable substitution rule

For function arguments that take a schema-qualified name as a string, use `:'varname'||'.suffix'`:
- `:'schema'` expands to `'demo_10k'` (SQL string literal) → `'demo_10k'||'.hourly_usage'` = `'demo_10k.hourly_usage'` ✓
- `:schema` expands to `demo_10k` (unquoted) → PostgreSQL reads `demo_10k` as a column name → "column does not exist" ✗
- `':schema.hourly_usage'` — psql does not expand `:schema` inside a string literal ✗

Use bare `:schema` (unquoted) only where a bare word is valid: `SET search_path TO :schema`, `CREATE SCHEMA :schema`, identifier positions in DDL.

### reset_demo.sh / initial_load.py split

`reset_demo.sh` owns the drop step (`0000_drop_schema.sql` runs without ON_ERROR_STOP so partial-state errors are non-fatal). `initial_load.py` assumes a clean schema and starts from `0001_create_schema.sql`.

### Offline meter detection: GROUP BY over hourly_usage, not a CAgg window function

User prompt: *"let's add some variability to the meter_reading data, let's create multi-hour long gaps so we can add a monitor query that finds missing meter readings, showing how long it has been offline and where it is located sorted descending by offline_time, but before we do anything can you check if tigerdata continuous aggregation can use window functions to see max(ts) over each meter_id and what the performance behavior is of that?"*

Decision: window functions in CAggs are experimental (≥2.20.0) and only safe when the window stays within the time bucket. `MAX(ts) OVER (PARTITION BY meter_id)` crosses all bucket boundaries → incorrect results at refresh boundaries. Ruled out.

The offline detection query is a point-in-time `GROUP BY MAX(bucket)` against `hourly_usage` at query time. No CAgg needed. Performance is fast because the columnstore on `hourly_usage` is `segmentby=meter_id, orderby=bucket DESC` — TimescaleDB reads only the segment header per device to find the max bucket, it does not scan all historical rows.

### Two-tier gap model for realistic offline data

User prompt: *"can we make the gaps more variable, considering that some just come back online on their own and some require a technician to inspect them before they come back online. This should be rare in reality, but let's skew it so there are at least one in each hour, so that no matter when we look at the dashboard, the query returns some offline meters."*

Decision: two mutually exclusive gap categories (selected via independent hash keys):

| Category | Selection | Duration | Purpose |
|---|---|---|---|
| Active offline | `hashtext(id \|\| '::active') % 100 = 0` (~1%) | 365 days (never recovers in window) | Guarantees ≥1 offline meter per hour bucket; staggered by `ROW_NUMBER % 168` so coverage spans 7 days |
| Resolved historical | `hashtext(id \|\| '::sel') % 20 = 0` (~5%), excluding active | 80%: 1–4 h (self-resolve); 20%: 24–72 h (technician) | Realistic healed outages in the historical record |

The 168-hour cap on active offline stagger means the longest simulated outage shown is 7 days. The `span_seconds` headroom was extended from 24 h to 4 days so that technician-tier resolved gaps (≤72 h) never bleed past `end_ts` and appear to be active outages when they aren't.

### Leak detection: elevated interval_m3 in generator, compared against daily_usage baseline

User prompt: *"let's also create leak situations where the usage readings exceed the daily moving average by a significant amount, these queries are on the latest data so perhaps we put it into the ingest step."*

Added a third mutually exclusive meter category C (active leaks, `::leaking % 200 = 0`, ~0.5%) to the generator. A `LEFT JOIN leak_windows` in `meter_readings_raw` applies a per-meter multiplier to `interval_m3` for readings that fall inside the leak window:

| Severity | % of leakers | Multiplier | Example |
|---|---|---|---|
| Moderate | 80% | 2.5–5× | Running toilet, slow pipe |
| Severe | 20% | 5–15× | Burst pipe, fixture failure |

Leak windows start at `end_ts − N×6h` (staggered across 28 buckets = 7 days) with 365-day duration, ensuring the leak is ongoing at query time and the dashboard always has results.

Detection query (`monitor_leak_detection.sql`) uses:
- **Baseline**: `daily_usage` for days −30 to −8 (predates any active leaks)
- **Current**: `hourly_usage` for the last 24 h
- **Alert**: `recent_24h_m3 > baseline_avg * threshold_ratio` (default 2.0×)

The 8-day exclusion window on the baseline prevents active leaks (seeded within the last 7 days) from contaminating the historical average, keeping the ratio meaningful.

### 100k scale: performance issues and parallelization decisions

#### Why the single-query generator stalls at 100k

`generate_meter_readings.sql` is one monolithic query:
```
meter_data (100k rows)
  CROSS JOIN reading_times (10,800 timestamps for 90d @ rate=5)
  → 1.08 billion row pairs
  → Hash Anti Join for gap windows (range conditions, can't hash)
  → WindowAgg cumulative SUM (full sort on ~31M output rows)
```
At 1k or 10k meters this completes in seconds. At 100k it runs on a single core (12% CPU on an 8-core cluster) for hours. The fix is to split by meter batch and run N parallel psql processes from Python — each process handles `100k/N` meters independently with no coordination. Not yet implemented; deferred until the demo scale requirements are confirmed.

#### validate_readings rewritten to sample, not full-scan

The original `validate_readings.sql` recomputed `SUM(interval_m3) OVER (PARTITION BY meter_id ORDER BY ts)` across the full table — at 100k/90d that's ~1B rows. Rewrote it to sample 100 meters (configurable via `--sample_meters`) using a deterministic `hashtext` shuffle. Runtime: ~6s at any scale. Override: `psql -v sample_meters=500 ...`

#### benchmark_ingest.py: generate/ingest split

The old `incremental` mode interleaved row generation and COPY in the same worker function, making it impossible to isolate ingestion time. Split into two modes:

- **`generate`** — fetches latest meter states from DB, writes one hour of rows to a CSV file (no COPY)
- **`ingest`** — reads the CSV, buckets rows by `meter_id` across N workers, runs parallel COPY, measures COPY-only time, refreshes CAggs after
- **`incremental`** — convenience wrapper that calls generate → ingest in sequence

Also fixed a latent bug: `copy_rows` was not setting `search_path`, so it always targeted `public.meter_readings` regardless of `--schema`. Fixed via a `connect()` helper that passes `options="-c search_path=<schema>,public"`.

#### finalize_schema.py: parallel CAgg refresh + columnstore conversion

`0002_refresh_and_compress.sql` is a serial psql script. At 100k scale:
- `CALL refresh_continuous_aggregate('hourly_usage', NULL, NULL)` must aggregate ~1B raw rows → ~216M hourly rows — takes 10–30 min as a single transaction, times out over MCP or a dropped terminal
- `CALL convert_to_columnstore(chunk)` must be called per chunk (91 chunks); can't be driven by `SELECT ... FROM` because it's a procedure

`scripts/finalize_schema.py` parallelizes both:

| Step | Strategy | Key detail |
|---|---|---|
| CAgg refresh | Split date range into `--window-days` (default 7) windows, fan across `--workers` connections | `hourly_usage` finishes first; `daily_usage` runs after since it reads from `hourly_usage` |
| Columnstore | Fetch all uncompressed chunks from `timescaledb_information.chunks`, distribute across workers | Each worker calls `CALL convert_to_columnstore(chunk_path)` per chunk |

Date range for CAgg windows is read from `timescaledb_information.chunks` (catalog lookup) rather than `SELECT min(ts), max(ts) FROM meter_readings` (full table scan).

Each thread prints the SQL it's running before executing, so progress is visible in real time.

#### CAgg refresh LockNotAvailable: root cause was background job, not window overlap

Initial diagnosis suspected overlapping refresh windows, but per TigerData docs, non-overlapping windows CAN run concurrently. The actual cause: the background `policy_refresh_continuous_aggregate` job fired while our manual refresh was running, and the two held incompatible view-level locks.

Fix: switched from external window-splitting to `buckets_per_batch` option (available since 2.28.0), which lets TimescaleDB handle internal batching with shorter lock windows. Also added explicit job pause/resume around manual refresh:
1. `SELECT alter_job(job_id, scheduled => false)` before refresh
2. `CALL refresh_continuous_aggregate(view, NULL, NULL, options => '{"buckets_per_batch": N}')` — one call per view
3. `SELECT alter_job(job_id, scheduled => true)` in a `finally` block so jobs always resume

`--window-days` now maps to batch size: for hourly CAgg, 7 days = 168 hourly buckets per batch; for daily, 7 daily buckets.

#### psycopg2 `%I` escaping bug in fetch_uncompressed_chunks

`fetch_uncompressed_chunks` called `cur.execute("SELECT format('%I.%I', chunk_schema, chunk_name) ...")`. psycopg2 interprets `%I` in the SQL string as Python format specifiers before sending to PostgreSQL. With only one `%s` parameter `(schema,)`, the two extra `%I` triggers `IndexError: tuple index out of range`.

Fix: double the percent signs — `format('%%I.%%I', ...)` — so psycopg2 passes literal `%I.%I` to PostgreSQL.

Rule: any time a psycopg2 `execute()` call contains a PostgreSQL `format()` function with `%I`/`%s`/`%L` format specifiers in the SQL string, those `%` characters must be doubled.

#### Offline meters query: 20s at 100k — root cause and fix

**Symptom**: the offline meters Grafana panel takes ~20s at demo_100k scale.

**EXPLAIN findings** (run via TigerData MCP):
```
Finalize HashAggregate (GROUP BY meter_id)  — actual 100k rows, estimated 200 (500× miss)
  Gather (4 workers)
    Parallel Seq Scan _hyper_92_1141_chunk   23.99M rows
    Parallel Seq Scan _hyper_92_1139_chunk   23.99M rows
    Parallel Seq Scan _hyper_92_1143_chunk   23.99M rows
    Parallel Seq Scan _hyper_92_1140_chunk   23.99M rows
Buffers: shared hit=60695  read=1,762,046   I/O: 85ms (warm cache)
```
The `last_seen` CTE (`MAX(bucket) GROUP BY meter_id`) forces a full scan of all `hourly_usage` chunks — ~96M rows across 4 parallel workers.

**First attempted fix**: bound the scan to 3 days (`WHERE bucket > t - INTERVAL '3 days'`). Chunk pruning worked (168K buffers vs 1.76M), BUT I/O jumped to 34.6 seconds — those recent chunks were cold (not in shared_buffers). The old chunks were warm from a prior run, which masked the real issue.

**Root cause**: `hourly_usage` is entirely in **rowstore** (0/10 chunks in columnstore). `finalize_schema.py` only converts `meter_readings` chunks — it never touched the CAgg materialized hypertables.

**Why columnstore fixes it**: `hourly_usage` has `segmentby=meter_id, orderby=bucket DESC`. In columnstore format, each meter_id's data is a sorted segment with per-column min/max statistics stored in the segment header. `MAX(bucket) GROUP BY meter_id` becomes a **segment-statistics scan** — reads ~1M segment headers (100k meters × 10 chunks) instead of 216M rows. No query rewrite needed.

**Status** (chunk counts from `timescaledb_information.chunks`):
| Table | Compressed | Rowstore | Schema |
|---|---|---|---|
| meter_readings | 91 | 0 | demo_100k |
| hourly_usage (_materialized_hypertable_92) | 0 | 10 | _timescaledb_internal |
| daily_usage (_materialized_hypertable_94) | 0 | 1 | _timescaledb_internal |

**Fix**: updated `fetch_uncompressed_chunks` in `finalize_schema.py` to UNION in CAgg chunks:
```sql
-- CAgg chunks live in _timescaledb_internal, linked via continuous_aggregates view
SELECT format('%%I.%%I', c.chunk_schema, c.chunk_name)
FROM timescaledb_information.chunks c
JOIN timescaledb_information.continuous_aggregates ca
  ON  ca.materialization_hypertable_schema = c.hypertable_schema
  AND ca.materialization_hypertable_name   = c.hypertable_name
WHERE ca.view_schema  = %s
  AND c.is_compressed = false
```

Run to complete conversion:
```bash
python scripts/finalize_schema.py --schema demo_100k --skip-cagg --workers 4
```

**Expected after conversion**: `Parallel Seq Scan` → `Custom Scan (ColumnarScan)`, query drops from 20s to sub-second.

#### Offline meters query v3: 24-hour window + RIGHT JOIN pattern

Further optimization beyond the columnstore fix. Instead of scanning the full dashboard time range with `$__timeFilter(bucket)` (still 90 days × 100k meters = 216M rows), bound the scan to the last 24 hours and use a LEFT JOIN from `meters`:

```sql
WITH last_24h AS (
  SELECT meter_id, MAX(bucket) AS last_bucket
  FROM ${schema}.hourly_usage
  WHERE bucket >= $__timeTo()::timestamptz - INTERVAL '24 hours'
  GROUP BY meter_id
)
SELECT count(*) AS "Offline Meters"
FROM ${schema}.meters m
LEFT JOIN last_24h ls USING (meter_id)
WHERE (ls.last_bucket IS NULL OR ls.last_bucket < $__timeTo()::timestamptz - INTERVAL '2 hours')
```

Scan drops from ~216M rows (full history) to ~2.4M rows (24h × 100k meters, 1-2 chunks). Meters absent from the 24h window are `NULL` on the right side — correctly counted as offline. Table/map panels show numeric `25` for these (>24h unknown), with a Grafana value mapping `>= 25 → "24+"`.

#### City Daily Consumption: single data point at 100k — CAgg backfill incomplete

Symptom: City Daily Consumption time series panel showed a single data point when schema = demo_100k, even with a broad time range. demo_10k showed 90 days of data correctly.

Root cause confirmed via query:
```
demo_10k.daily_usage:  2026-03-30 → 2026-06-28  (909k rows, 90 days) ✓
demo_100k.daily_usage: 2026-06-27 → 2026-06-27  (99k rows, 1 day)   ✗
demo_100k.hourly_usage: 2026-03-30 → 2026-06-28 (full range)         ✓
```

`daily_usage` is built from `hourly_usage`. `hourly_usage` was fully materialized by a prior manual refresh. `daily_usage` only got the single day that the background policy refreshed automatically after the data load — the full historical backfill never ran because our finalize_schema.py CAgg refresh step had issues (LockNotAvailable from background job conflict, now fixed).

Fix: re-run finalize_schema.py with `--skip-compress` (columnstore conversion already done):
```bash
python scripts/finalize_schema.py --schema demo_100k --skip-compress
```

The updated script pauses background jobs, uses `buckets_per_batch` for internal batching, refreshes `hourly_usage` (no-op) then `daily_usage` (the missing 9M rows), then resumes jobs.

#### City Daily Consumption: metric column pattern broken in Grafana 11

The original query used the "metric column" pattern:
```sql
SELECT du.day AS "time", m.city AS metric, SUM(...) AS total_m3 ...
GROUP BY du.day, m.city
```

Confirmed via MCP: the query returns correct data (5 cities × 90 days). The issue was Grafana 11.1.0's PostgreSQL datasource not reliably rendering the `metric` column approach for multi-series time series panels.

Fix: switched to wide format with one column per city (cities are fixed in this demo: Vancouver, Surrey, Burnaby, Richmond, Delta). `NULLIF(..., 0)` hides filtered-out cities when the city variable is set:
```sql
SELECT
  du.day AS "time",
  NULLIF(SUM(CASE WHEN m.city = 'Vancouver' THEN daily_usage_m3 ELSE 0 END), 0) AS "Vancouver",
  ...
GROUP BY du.day
```

Rule: in Grafana 11 PostgreSQL, prefer wide-format (one column per series) over the `metric` column pattern for multi-series time series panels. The metric column approach is unreliable in Grafana 10+.

#### `$__timeTo()` is an ISO string, not epoch seconds

`to_timestamp($__timeTo())` fails with `invalid input syntax for type double precision: "2026-06-29T00:00:00Z"`. Grafana's PostgreSQL datasource expands `$__timeTo()` to a quoted ISO string (`'2026-06-29T00:00:00Z'`), not a Unix epoch number. `to_timestamp(float8)` cannot cast it.

Fix: `$__timeTo()::timestamptz` — direct cast works on the ISO string.

Rule: in Grafana PostgreSQL rawSql, always use `$__timeTo()::timestamptz` and `$__timeFrom()::timestamptz`, never `to_timestamp($__timeTo())`.

## 2026-06-29

### CAgg compression policies: already in schema, applied to all three demo schemas

`0001_create_schema.sql` already had `CALL add_columnstore_policy(...)` for both `hourly_usage` and `daily_usage`. Verified live via `timescaledb_information.jobs` — all three schemas had `policy_compression` on both CAgg views. No schema change needed.

`demo_100k` CAgg chunks were in rowstore (10 hourly + 1 daily before backfill, 10 + 10 after). Ran `finalize_schema.py --schema demo_100k --skip-cagg --workers 4` to convert all 20 chunks. Hourly chunks took ~70–80s each (100k meters × time range), daily chunks took 1–4s each (much smaller aggregate). Total: 196s for 20 chunks with 4 parallel workers.

### run_incremental.sh: demo-friendly wrapper for benchmark_ingest.py

Added `run_incremental.sh` to make incremental loads one-liner during the demo without having to remember Python flags or meter counts per schema.

Meter count is derived from the schema name internally (demo_1k → 1000, demo_10k → 10000, demo_100k → 100000) so callers only specify the schema. Rate is fixed at 5 readings/hour (matches the seeded data).

```bash
./run_incremental.sh --schema demo_10k                 # 1 hour (default)
./run_incremental.sh --schema demo_10k --hours 3       # multi-hour
./run_incremental.sh --schema demo_100k --fill-gap     # backfill to now
./run_incremental.sh --schema demo_100k --workers 8    # extra parallelism
```

`--hours` and `--fill-gap` are mutually exclusive; the script validates this and exits early. Uses `${SPAN_ARGS[@]+"${SPAN_ARGS[@]}"}` expansion to avoid bash `set -u` unbound-array error when no span flag is given.

### Grafana: City Consumption panel — adaptive UNION ALL across daily/hourly CAggs

Renamed panel "City Daily Consumption" → "City Consumption". Query now uses a UNION ALL with constant-predicate branch elimination to route to the appropriate CAgg based on Grafana's auto-interval:

```sql
-- daily_usage branch: active when interval ≥ 1 day
... FROM ${schema}.daily_usage du ...
WHERE $__timeFilter(du.day)
  AND $__interval_ms >= 86400000    -- constant false → planner prunes this branch
GROUP BY du.day

UNION ALL

-- hourly_usage branch: active when interval < 1 day
SELECT time_bucket($__interval_ms * INTERVAL '1 millisecond', hu.bucket) AS "time", ...
FROM ${schema}.hourly_usage hu ...
WHERE $__timeFilter(hu.bucket)
  AND $__interval_ms < 86400000     -- constant false → planner prunes this branch
GROUP BY 1

ORDER BY 1
```

**Why it works**: Grafana substitutes `$__interval_ms` to a literal integer (e.g. `3600000`) before sending SQL to PostgreSQL. PostgreSQL constant-folds `3600000 >= 86400000` → `false` at plan time and replaces the branch with a zero-row Result node — no table scan, no I/O.

**Interval → time_bucket**: `$__interval_ms * INTERVAL '1 millisecond'` converts the Grafana integer (ms) to a PostgreSQL interval. Examples: `3600000 * INTERVAL '1 millisecond'` = `INTERVAL '3600 seconds'` = 1-hour bucket; `21600000 * ...` = 6-hour bucket. This matches Grafana's auto-interval exactly.

**Threshold**: `86400000 ms = 24 × 3600 × 1000`. At this boundary the daily branch takes over; below it the hourly branch shows intra-day resolution. Wide-format CASE/NULLIF per city is preserved in both branches so Grafana renders them as the same multi-series panel regardless of zoom level.

### benchmark_ingest.py: realistic time-of-day and household usage patterns

Added two helper functions and rewrote the inner loop of `generate_reading_rows` to produce realistic residential demand patterns instead of flat Gaussian noise.

**`_household_size(meter_id)`** — stable 1–5 person count per meter via `hash(meter_id + "::hh") % 100`, weighted toward 2–3 people (8 / 30 / 35 / 20 / 7 cumulative %). Consistent across runs for the same meter ID.

**`_usage_multiplier(ts, meter_id, household_size)`** — returns a demand multiplier combining:

| Component | Implementation |
|---|---|
| Time-of-day | Piecewise multiplier in local Pacific time (UTC-7); 9 anchors from 0.04× (deep night) to 3.50× (morning shower peak) |
| Day-of-week | Midday and afternoon have separate weekend multipliers (sporadic moderate vs near-zero weekday) |
| Household size | `0.55 + (size - 1) × 0.35` → 1p=0.55×, 5p=1.95×; 2-person is the 1.0 baseline |
| Laundry | Deterministic weekday + 9–12am start hour per meter (`hash(id + "::laundry_day/hour")`), 2.5h window at 1.7× boost |

Time-of-day anchors (local Pacific):

| Local time | Multiplier | Event |
|---|---|---|
| 00:00–05:30 | 0.04× | Deep sleep |
| 06:30–07:30 | 3.50× | Morning shower peak |
| 07:30–09:00 | 2.00× | Getting ready, breakfast |
| 09:00–11:00 | 0.85× / 0.30× | Weekend mid-morning / weekday quiet |
| 11:00–13:00 | 1.00× / 0.20× | Weekend lunch cooking / weekday empty house |
| 17:30–19:00 | 1.80× | Dinner cooking |
| 19:00–20:30 | 1.30× | Dishwasher + cleanup |
| 22:00–24:00 | 0.08× | Late night |

`base_mu = 0.34` (m³ per 12-min interval at neutral 2-person midday weekday multiplier). Per-reading noise is `gauss(mu, mu × 0.20)` — proportional to the mean so quiet overnight periods stay near-zero rather than bouncing on a flat noise floor.

UTC → local conversion: `local_hour = (ts.hour + ts.minute/60 - 7) % 24` with weekday rollover when the shift crosses midnight.

Verified multipliers for a 2-person household (WM-100042):
- 02:00 local → 0.04× | 07:00 → 3.15× | 12:00 weekday → 0.18× | 18:00 → 1.62× | 20:00 → 1.17× | 23:00 → 0.07×

### benchmark_ingest.py: report filename includes worker count and fill-gap flag

Report filename pattern changed from `incremental-load-{schema}-{window_start}.md` to `incremental-load-{schema}-{window_start}-{N}w[-fill-gap].md`.

Examples:
- `incremental-load-demo_10k-2026-06-29T0300-4w.md`
- `incremental-load-demo_1k-2026-06-29T0724-4w-fill-gap.md`

`fill_gap: bool` added to `GenerateStats` (set from `args.fill_gap` in `run_generate`). The suffix is built in `write_report` as `f"-{ingest.workers}w" + ("-fill-gap" if gen.fill_gap else "")`. This makes it easy to compare reports across different worker counts or span modes without opening each file.

### benchmark_ingest.py: CAgg refresh timing in incremental report

`refresh_caggs` now returns `dict[str, float]` (view → elapsed seconds) instead of `None`. Each view is timed individually with `time.perf_counter()` and printed to stderr during the run. `IngestStats` gained a `cagg_refresh_s: dict[str, float]` field (empty dict when `--dry-run`). The report adds a **CAgg Refresh** section with per-view rows and a total row.

At demo_10k scale: `hourly_usage` 0.21s, `daily_usage` 0.14s, total 0.35s. Expect these numbers to grow visibly at demo_100k — useful contrast point during the demo.

### demo_100k daily_usage backfill: completed via MCP

`demo_100k.daily_usage` had only 1 day materialized (2026-06-27). `hourly_usage` was fully populated (March 30 → June 28). Ran `CALL refresh_continuous_aggregate('demo_100k.daily_usage', NULL, NULL, options => '{"buckets_per_batch": 7}'::jsonb)` directly via MCP with 300s timeout. Completed in 33ms — TimescaleDB detected that `hourly_usage` was already in columnstore and the aggregation over pre-materialized data is fast. Result: 9,095,348 rows across 91 days. City Daily Consumption panel now shows the full 90-day arc.

### benchmark_ingest.py: global max_ts alignment

Previous behavior: each meter generated one hour of readings starting from its own last timestamp. If meters drifted out of sync (e.g., some had data through 23:48, others through 23:36), the "one hour" window was different per meter.

Fix: compute `global_max_ts = max(ts for _, ts, _ in meter_states)` and use it as the unified baseline. All meters generate their new window starting at `global_max_ts + interval`. This ensures the ingested hour is a clean, aligned window for every meter — matching how real sensors report on a shared clock.

### benchmark_ingest.py: psycopg3 vs psycopg2 COPY API

`cur.copy("COPY ... FROM STDIN WITH CSV")` is psycopg3 (the `psycopg` package). The project uses `psycopg2`. psycopg2's equivalent is `cur.copy_expert(sql, file_obj)` with a `StringIO` buffer.

Rule: for bulk COPY in psycopg2, use:
```python
buf = io.StringIO()
for row in rows:
    buf.write(",".join(row) + "\n")
buf.seek(0)
cur.copy_expert("COPY table (col1, col2, ...) FROM STDIN WITH CSV", buf)
```

### benchmark_ingest.py: os.environ bug

`load_env()` referenced `sys.environ` instead of `os.environ`. `sys` has no `environ` attribute — this raises `AttributeError` at startup. Fix: use `os.environ` and add `import os`.

### benchmark_ingest.py: --hours and --fill-gap flags

Added two mutually exclusive span options:

| Flag | Behavior |
|---|---|
| `--hours N` (default 1) | Generate exactly N hours of readings per meter |
| `--fill-gap` | Compute gap = `now_utc − global_max_ts`, generate all missing readings |

`--fill-gap` use case: after a long break in the demo (e.g., overnight), run once to bring all schemas up to the current time instead of calling incremental N times. At 1k meters / rate=5, the gap fill for ~5 hours produces 27,000 rows in 0.5s at 54,000 rows/sec.

`generate_reading_rows` now accepts an explicit `interval_s: float | None` parameter. When `None`, falls back to `3600 / row_count` (backward compat with benchmark mode). When set, uses the fixed per-rate interval regardless of row count — required for multi-hour generation where row_count > rate.

### benchmark_ingest.py: markdown report in incremental mode

Incremental mode now writes `docs/incremental-load-<schema>-<window_start_YYYYMMDDTHHMM>.md` containing:
- TigerData service cluster info (from `tiger service get`)
- Generation parameters: meters, rate, hours covered, global max ts, window start/end, rows generated
- Ingest results: workers, rows ingested, elapsed, throughput (rows/sec)

Two frozen dataclasses carry the stats: `GenerateStats` and `IngestStats`. `write_report()` assembles them into markdown. The filename uses `window_start` (not run date) so multiple runs on the same day produce separate files by time window.

---

### Operational dashboard: $city filter replaced by $district; panel 5 rewritten from district_hourly

`$city` variable removed from `operational.json` and replaced with `$district` (query: `SELECT DISTINCT district FROM ${schema}.meters ORDER BY district`, 20 values).

All 9 panels updated: `${city:sqlstring}` → `${district:sqlstring}`, `m.city IN` → `m.district IN`, drill-down link URLs `var-city` → `var-district`.

**Panel 5 "District Consumption"** (formerly "City Consumption"): entire UNION ALL replaced by a single query directly from `district_hourly` — no join to `meters`, no `daily_usage`/`hourly_usage` scan, handles all zoom levels ≥ 1h via `time_bucket($__interval_ms * INTERVAL '1 millisecond', dh.bucket)`. 20 CASE WHEN columns (one per district), aliased as "Burnaby 1"…"Vancouver 4". Scans at most 44,000 rows regardless of schema size vs. 9.1M (`daily_usage`) or 220M (`hourly_usage`) for demo_100k at city level.

---

### Dashboard default time range changed to last 30 days

Both `operational.json` and `customer.json` changed from hardcoded absolute dates (`2026-03-30 → 2026-06-29`) to `"from": "now-30d", "to": "now"`.

**Risk:** stat and table panels that anchor to `$__timeTo()` (offline meters, active leaks, anomaly check, usage anomaly) use the dashboard's "to" boundary as their reference point for "recent" data. With `"to": "now"`, those panels will show zeros if the demo is run on a date after the seeded data ends. If that becomes a problem during a live demo, pin `"to"` back to a fixed date close to the data end (e.g. `2026-06-29T23:59:00Z`).

---

### district_hourly CAgg: per-district hourly aggregates with min/max spread

Added a fourth CAgg `district_hourly` built from `hourly_usage` (not raw `meter_readings`). Created in all three schemas and fully refreshed.

**Purpose:** eliminates the expensive district-average query that previously joined all meters in the district from `hourly_usage` or `meter_readings`. With 20 districts × ~2,200 hourly buckets, the CAgg is 44,000 rows per schema — trivial to scan vs. 20K meters × hours of raw hourly data.

**Schema:**
```sql
CREATE MATERIALIZED VIEW district_hourly WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 hour', hu.bucket) AS bucket,
  m.district,
  SUM(hu.hourly_usage_m3)  AS total_m3,
  AVG(hu.hourly_usage_m3)  AS avg_m3,
  MIN(hu.hourly_usage_m3)  AS min_m3,
  MAX(hu.hourly_usage_m3)  AS max_m3,
  COUNT(*)                  AS meter_count   -- COUNT(*) works: one row per meter in hourly_usage
FROM hourly_usage hu JOIN meters m USING (meter_id)
GROUP BY 1, 2;
```

`segmentby = 'district'` — 20 districts → tight column segments, fast scans by district.

**Refresh timing:**
- demo_1k: 36ms
- demo_10k: 58ms
- demo_100k: 1m 33s (100K meters × 2,200h of hourly data aggregated to 44K rows)

**Updated CAgg hierarchy:**
```
meter_readings (raw)
  └── hourly_usage (1h per meter)
        ├── daily_usage      (1d per meter)
        └── district_hourly  (1h per district, with min/max/avg/total/count)
```

**benchmark_ingest.py `refresh_caggs()`:** refresh order is now `hourly_usage → district_hourly → daily_usage` (both district and daily depend on hourly, so either order works for those two; district before daily keeps them in dependency order).

### Grafana customer.json panel 3: two-tier district comparison with range band

Rewrote panel 3 "My Usage vs District Average" to use `district_hourly` and collapsed from three UNION ALL branches to two.

**Routing:**
- `$__interval_ms >= 3600000` (≥ 1h): `district_hourly JOIN hourly_usage` — exact pre-aggregated values
- `$__interval_ms < 3600000` (< 1h): `meter_readings JOIN district_hourly` — my meter exact, district estimated

**Sub-hourly estimate formula:** `avg_m3 / (3600000.0 / $__interval_ms)` converts the hourly per-meter average to a per-display-interval estimate. Generalises correctly at any Grafana interval (10m → /6, 12m → /5, 30m → /2). The user's "/5" was the expected case at native 12-min cadence; the formula handles all intervals.

**Range band:** min/max series use Grafana's `fillBelowTo` override — "district max m³" fills down to "district min m³" with `lineWidth: 0` on both boundary series and `fillOpacity: 15` on the max. The avg line (dashed gray) and my-usage line (solid blue, lineWidth 3) sit in front of the band.

Note: min/max represent the spread of per-meter *hourly* consumption across the district, not daily totals. At sub-hourly zoom the raw branch scales them by the same `(3600000.0/$__interval_ms)` divisor.

### Grafana: three-tier adaptive UNION ALL in customer.json time series panels

Both time series panels in `grafana/dashboards/customer.json` use a three-tier UNION ALL. With Grafana min-interval = 10 min and max data points = 100, `$__interval_ms = time_range_ms / 100`, so the tiers align naturally to zoom level:

| Zoom range | interval | Source |
|---|---|---|
| > 100 days | ≥ 86400000ms | `daily_usage` |
| ~4–100 days | 3600000–86400000ms | `hourly_usage` |
| < ~4 days | < 3600000ms | `meter_readings` (raw, 12-min native cadence) |

PostgreSQL folds the false constant predicate (`AND 3600000 >= 86400000`) to a zero-row Result node at plan time — the pruned branches cost nothing.

**Panel 1 "My Usage"** (renamed from "My Daily Usage"):
- Daily: `daily_usage WHERE meter_id = '${meter_id}'`
- Hourly: `SUM(hourly_usage_m3)` time-bucketed
- Raw: `SUM(interval_m3)` from `meter_readings` — `interval_m3` is already the per-reading delta, no subtraction needed

**Panel 3 "My Usage vs District Average"**:
- Daily: `AVG(daily_usage_m3)` for district + `SUM(CASE WHEN meter_id = ... THEN ...)` for my meter; `SUM` not `MAX` so it works consistently in the hourly/raw branches too (unique per meter-day anyway at daily granularity)
- Hourly: district avg = `SUM(hourly_usage_m3) / COUNT(DISTINCT meter_id)` — correct per-meter total for multi-hour buckets; plain `AVG` would give average hourly rate, not bucket total
- Raw: same `SUM/COUNT(DISTINCT)` pattern from `meter_readings JOIN meters` filtered to the selected meter's district

Note: the raw branch of panel 3 joins `meter_readings` (all meters in the district) for a zoomed-in window. For demo_100k a district has ~20K meters; a 1-day zoom at 12-min reads = ~2.4M rows. Hypertable chunk exclusion via `$__timeFilter(ts)` keeps it bounded. Acceptable for a POC demo, not for production at scale.

---

### Grafana: all panels anchor to "horizon" CTE, not NOW()

All demo data ends at 2026-06-28 23:55 but the server clock is 2026-06-29. Using `NOW()` as the reference point in relative queries (last 24h, last 30 days) would show zero results. All stat and table panels use:
```sql
WITH horizon AS (SELECT max(bucket) AS t FROM ${schema}.hourly_usage)
```
...then filter `WHERE bucket >= horizon.t - INTERVAL '...'`. Time-series panels use `$__timeFilter()` which respects the Grafana dashboard time range (set to cover the seeded data window).

---

## 2026-06-29

### Window-function panels: rolling average + P10/P50/P90 distribution

Added two new panels that use PostgreSQL window / ordered-set aggregate functions, both as Grafana repeating panels keyed on `$district`.

**Customer dashboard — "30-Day Rolling Avg — ${district}" (panel 5)**
- Source: `daily_usage JOIN meters` filtered to the meter's district
- Three series: "my daily m³" (thin fill), "my 30d avg m³" (bold blue line), "district 30d avg m³" (dashed yellow)
- Window function: `AVG(...) OVER (ORDER BY day ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)` applied in a CTE outer query, on top of a `GROUP BY day` district average — valid PostgreSQL: window runs after the GROUP BY aggregate result is materialised
- `$district` is single-value, meter-derived: `SELECT district FROM ${schema}.meters WHERE meter_id = '${meter_id}'`. Customer meters are in exactly one district; making this multi-select would be misleading.
- Panel `"repeat": "district"` — with a single-value variable it renders once, for the correct district

**Operational dashboard — "Consumption Distribution — ${district}" (panel 10)**
- Source: `daily_usage JOIN meters WHERE m.district = '${district}'`
- Three series: P10, P50, P90 via `PERCENTILE_CONT(0.10/0.50/0.90) WITHIN GROUP (ORDER BY daily_usage_m3)` — ordered-set aggregates, GROUP BY day
- Rendered as shaded band: P10 invisible lower bound, P90 invisible upper bound with `fillBelowTo = "P10 m³"` (15% opacity blue), P50 as a solid blue line
- `"repeat": "district"`, `"repeatDirection": "h"`, `"maxPerRow": 2` — creates one panel per selected district, side by side, at y=42

### Operational dashboard — Grid Consumption heatmap (panel 11, geomap)

Added a full-width geomap heatmap at y=22 showing geographic consumption intensity for the most recently completed hourly bucket.

SQL joins `hourly_usage` (WHERE bucket = MAX(bucket)) with `meters` for lat/lon. Returns one row per meter with `usage m³` as the heatmap weight.

Grafana geomap heatmap layer: `"type": "heatmap"` with `"weight": {"field": "usage m³"}`, radius=20, blur=15. Distinct from the marker layers on the offline/leak geomaps — the heatmap layer interpolates a continuous density surface rather than plotting discrete points. High-density zones appear as heat blobs; isolated spikes indicate outlier meters (candidates for leak alerts).

Existing panels shifted: tables (6, 7) moved from y=22 → y=32; P10/P50/P90 repeating panel (10) from y=32 → y=42.

### Operational: Fleet Volume — Last 24h rewritten to use district_hourly

Old query joined `hourly_usage JOIN meters` (100K meters × 24 rows = 2.4M row scan for demo_100k) and used `$__timeFilter(hu.bucket)` which scans the full dashboard time range before the 24h clause narrows it.

New query hits `district_hourly` directly (20 districts × 24 rows = 480 rows max), with a tight two-sided bound:
```sql
WHERE dh.bucket >= $__timeTo()::timestamptz - INTERVAL '24 hours'
  AND dh.bucket <  $__timeTo()::timestamptz
```
`$__timeTo()` gives the planner an exact range endpoint so chunk exclusion kicks in. No join to `meters` needed — `district_hourly` already carries `district` as its segmentby column.
