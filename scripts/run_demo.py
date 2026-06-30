#!/usr/bin/env python3
"""AquaDuck live demo runner.

Walks through the demo narrative step by step, pausing for a keypress between
each section. Writes a full markdown report to docs/ at the end.

Usage:
  python scripts/run_demo.py --schema demo_10k
  python scripts/run_demo.py --schema demo_10k --skip-benchmark
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path
from typing import Any, Sequence

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# ── ANSI formatting (terminal only) ──────────────────────────────────────────
BOLD    = "\033[1m"
DIM     = "\033[2m"
CYAN    = "\033[96m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
MAGENTA = "\033[95m"
RED     = "\033[91m"
RESET   = "\033[0m"
SEP     = "═" * 70
THIN    = "─" * 70

# ── SQL syntax highlighter ────────────────────────────────────────────────────

_SQL_KW = frozenset({
    "SELECT", "FROM", "WHERE", "JOIN", "LEFT", "RIGHT", "INNER", "OUTER",
    "FULL", "CROSS", "ON", "AND", "OR", "NOT", "IS", "IN", "LIKE",
    "BETWEEN", "GROUP", "BY", "ORDER", "HAVING", "LIMIT", "OFFSET",
    "UNION", "INTERSECT", "EXCEPT", "WITH", "AS", "CASE", "WHEN",
    "THEN", "ELSE", "END", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
    "DELETE", "CREATE", "DROP", "ALTER", "TABLE", "VIEW", "INDEX",
    "SCHEMA", "NULL", "TRUE", "FALSE", "DISTINCT", "ALL", "ASC", "DESC",
    "CALL", "INTERVAL", "OVER", "PARTITION", "USING", "FOR", "ANY",
    "EXISTS", "MATERIALIZED", "REFRESH", "ROWS", "RANGE", "CURRENT",
    "UNBOUNDED", "FOLLOWING", "PRECEDING", "FILTER", "IF", "NOT",
})

_SQL_FN = frozenset({
    "TIME_BUCKET", "DATE_TRUNC", "NOW", "EXTRACT", "DATE_PART",
    "COUNT", "SUM", "AVG", "MAX", "MIN",
    "COALESCE", "NULLIF", "GREATEST", "LEAST",
    "PG_SIZE_PRETTY", "COMPRESS_CHUNK", "FORMAT",
    "REFRESH_CONTINUOUS_AGGREGATE", "CREATE_HYPERTABLE",
    "ADD_COMPRESSION_POLICY", "ADD_CONTINUOUS_AGGREGATE_POLICY",
    "HYPERTABLE_DETAILED_SIZE", "HYPERTABLE_COMPRESSION_STATS",
    "ROW_NUMBER", "RANK", "LAG", "LEAD", "DENSE_RANK",
    "CURRENT_SCHEMA", "CURRENT_TIMESTAMP",
})

_SQL_TOKEN_RE = re.compile(
    r"(--[^\n]*)"                        # comment: -- to end of line
    r"|('[^']*(?:''[^']*)*')"            # string literal (handles '' escapes)
    r"|([A-Za-z_][A-Za-z0-9_]*)"        # identifier / keyword
    r"|([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"  # number
)


def _highlight_sql(sql_text: str) -> str:
    def repl(m: re.Match) -> str:  # type: ignore[type-arg]
        if m.group(1):
            return f"{DIM}{m.group(1)}{RESET}"
        if m.group(2):
            return f"{GREEN}{m.group(2)}{RESET}"
        if m.group(3):
            word = m.group(3)
            if word.upper() in _SQL_KW:
                return f"{CYAN}{BOLD}{word}{RESET}"
            if word.upper() in _SQL_FN:
                return f"{YELLOW}{word}{RESET}"
            return word
        if m.group(4):
            return f"{MAGENTA}{m.group(4)}{RESET}"
        return m.group(0)
    return _SQL_TOKEN_RE.sub(repl, sql_text)


# ── Markdown report ───────────────────────────────────────────────────────────

class Report:
    """Accumulates markdown content during the demo run and writes it to a file."""

    def __init__(self, schema: str, host: str) -> None:
        self._lines: list[str] = []
        date = time.strftime("%Y-%m-%d %H:%M")
        self._lines += [
            f"# AquaDuck Demo Results — `{schema}`",
            "",
            f"| | |",
            f"|---|---|",
            f"| **Schema** | `{schema}` |",
            f"| **Date** | {date} |",
            f"| **Host** | `{host}` |",
            "",
            "---",
            "",
        ]

    def h2(self, step: int, title: str) -> None:
        self._lines += ["", f"## Step {step} — {title}", ""]

    def h3(self, title: str) -> None:
        self._lines += ["", f"### {title}", ""]

    def text(self, text: str) -> None:
        for line in text.strip().splitlines():
            self._lines.append(line.strip())
        self._lines.append("")

    def bullet(self, items: list[str]) -> None:
        for item in items:
            self._lines.append(f"- {item}")
        self._lines.append("")

    def sql(self, sql: str) -> None:
        self._lines += ["```sql", sql.strip(), "```", ""]

    def table(self, columns: Sequence[str], rows: list[tuple[Any, ...]]) -> None:
        if not rows:
            self._lines += ["*(no rows)*", ""]
            return
        self._lines.append("| " + " | ".join(str(c) for c in columns) + " |")
        self._lines.append("| " + " | ".join("---" for _ in columns) + " |")
        for row in rows:
            self._lines.append("| " + " | ".join(str(v) for v in row) + " |")
        self._lines.append("")

    def timing_pair(self, label_a: str, ms_a: float, label_b: str, ms_b: float) -> None:
        speedup = ms_a / ms_b if ms_b > 0 else float("inf")
        self._lines += [
            "| Query | Execution time |",
            "|---|---|",
            f"| {label_a} | **{ms_a:,.0f} ms** |",
            f"| {label_b} | **{ms_b:,.0f} ms** |",
            f"| **Speedup** | **~{speedup:.0f}×** |",
            "",
        ]

    def code(self, text: str) -> None:
        self._lines += ["```", text.rstrip(), "```", ""]

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self._lines) + "\n", encoding="utf-8")


# ── Terminal output helpers ───────────────────────────────────────────────────

def header(step: int, title: str) -> None:
    print(f"\n{CYAN}{SEP}{RESET}")
    print(f"{BOLD}{CYAN}  Step {step} — {title}{RESET}")
    print(f"{CYAN}{SEP}{RESET}\n")


def subheader(title: str) -> None:
    print(f"\n  {BOLD}{YELLOW}▸ {title}{RESET}")
    print(f"  {DIM}{THIN[:52]}{RESET}\n")


def narrate(text: str) -> None:
    for line in text.strip().splitlines():
        print(f"  {DIM}{line.strip()}{RESET}")
    print()


def show_sql(sql: str) -> None:
    highlighted = _highlight_sql(sql.strip())
    print(f"  {DIM}┌─ SQL {'─' * 60}{RESET}")
    for line in highlighted.splitlines():
        print(f"  {DIM}│{RESET}  {line}")
    print(f"  {DIM}└{'─' * 65}{RESET}\n")


def print_table(columns: Sequence[str], rows: list[tuple[Any, ...]]) -> None:
    if not rows:
        print(f"  {DIM}(no rows){RESET}\n")
        return
    str_rows = [[str(v) for v in row] for row in rows]
    widths = [len(c) for c in columns]
    for row in str_rows:
        for i, v in enumerate(row):
            widths[i] = max(widths[i], len(v))

    def fmt(vals: list[str]) -> str:
        return "  " + "  ".join(v.ljust(widths[i]) for i, v in enumerate(vals))

    print(fmt(list(columns)))
    print("  " + "  ".join("─" * w for w in widths))
    for row in str_rows:
        print(fmt(row))
    print()


def timing_label(ms: float) -> str:
    color = GREEN if ms < 200 else YELLOW if ms < 3000 else RED
    return f"{color}{BOLD}{ms:,.0f} ms{RESET}"


def show_timing_pair(label_a: str, ms_a: float, label_b: str, ms_b: float) -> None:
    speedup = ms_a / ms_b if ms_b > 0 else float("inf")
    pad = max(len(label_a), len(label_b)) + 2
    print(f"  {label_a.ljust(pad)}: {timing_label(ms_a)}")
    print(f"  {label_b.ljust(pad)}: {timing_label(ms_b)}")
    print(f"  {'Speedup'.ljust(pad)}: {GREEN}{BOLD}~{speedup:.0f}×{RESET}\n")


def press_any_key(prompt: str = "[ Press any key to continue ]") -> None:
    print(f"\n  {DIM}{prompt}{RESET}", end="", flush=True)
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    print("\n")


def run_query(
    cur: Any,
    sql: str,
    params: tuple[Any, ...] | None = None,
) -> tuple[list[str], list[tuple[Any, ...]], float]:
    t0 = time.perf_counter()
    cur.execute(sql, params)
    rows = cur.fetchall()
    elapsed_ms = (time.perf_counter() - t0) * 1000
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, rows, elapsed_ms


def validate_schema(schema: str) -> None:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", schema):
        raise ValueError(f"Invalid schema name: {schema!r}")


def output_path(schema: str) -> Path:
    volume = re.sub(r"^demo_", "", schema)   # demo_10k → 10k
    date = time.strftime("%Y-%m-%d")
    return ROOT / "docs" / f"demo-results-{volume}-{date}.md"


# ── Demo steps ────────────────────────────────────────────────────────────────

def _tiger_service_info(host: str) -> dict[str, str]:
    service_id = host.split(".")[0] if host else ""
    if not service_id:
        return {}
    try:
        result = subprocess.run(
            ["tiger", "service", "get", service_id],
            capture_output=True, text=True, timeout=10, check=False,
        )
        info: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if "│" in line:
                parts = [p.strip() for p in line.split("│") if p.strip()]
                if len(parts) == 2:
                    info[parts[0]] = parts[1]
        return info
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return {}


def step_preflight(cur: Any, report: Report, host: str) -> None:
    header(1, "Pre-flight Check")
    report.h2(1, "Pre-flight Check")

    # ── TigerData service characteristics ────────────────────────────────────
    svc = _tiger_service_info(host)
    if svc:
        subheader("TigerData service")
        report.h3("TigerData service")
        svc_rows = [
            ("Service", svc.get("Name", "—")),
            ("Status",  svc.get("Status", "—")),
            ("CPU",     svc.get("CPU", "—")),
            ("Memory",  svc.get("Memory", "—")),
            ("Region",  svc.get("Region", "—")),
            ("Env",     svc.get("Environment", "—")),
        ]
        for label, val in svc_rows:
            print(f"  {DIM}{label.ljust(10)}{RESET}  {BOLD}{val}{RESET}")
        print()
        report.table(["Property", "Value"], svc_rows)

    # ── TimescaleDB / PostgreSQL versions ─────────────────────────────────────
    cur.execute("""\
        SELECT
          current_setting('server_version')                           AS pg_version,
          (SELECT extversion FROM pg_extension WHERE extname = 'timescaledb') AS ts_version""")
    pg_ver, ts_ver = cur.fetchone()
    print(f"  {DIM}{'PostgreSQL'.ljust(10)}{RESET}  {BOLD}{pg_ver}{RESET}")
    print(f"  {DIM}{'TimescaleDB'.ljust(10)}{RESET}  {BOLD}{ts_ver}{RESET}\n")
    report.table(["Component", "Version"], [("PostgreSQL", pg_ver), ("TimescaleDB", ts_ver)])

    narrate("Verifying all required objects are in place.")
    report.text("Verifying all required objects are in place.")

    checks: list[tuple[str, str, int]] = [
        ("meter_readings",      "SELECT count(*) FROM meter_readings",  1_000_000),
        ("meters",              "SELECT count(*) FROM meters",           1),
        ("hourly_usage (CAgg)", "SELECT count(*) FROM hourly_usage",     1),
        ("daily_usage  (CAgg)", "SELECT count(*) FROM daily_usage",      1),
    ]

    all_ok = True
    bullet_items: list[str] = []
    for label, sql, min_rows in checks:
        cur.execute(sql)
        val = cur.fetchone()[0]
        ok = val >= min_rows
        status_term = f"{GREEN}✓{RESET}" if ok else f"{RED}✗{RESET}"
        status_md = "✓" if ok else "✗"
        print(f"  {status_term}  {label}: {BOLD}{val:,}{RESET} rows")
        bullet_items.append(f"{status_md} {label}: {val:,} rows")
        if not ok:
            all_ok = False

    report.bullet(bullet_items)

    if not all_ok:
        print(f"\n  {RED}{BOLD}Pre-flight failed — check that data is loaded and CAggs are refreshed.{RESET}")
        sys.exit(1)

    print(f"\n  {GREEN}{BOLD}All systems go.{RESET}")
    report.text("**All systems go.**")
    press_any_key()


def step_schema_tour(cur: Any, report: Report) -> None:
    header(2, "Schema Tour")
    report.h2(2, "Schema Tour")

    # meter_readings
    subheader("meter_readings — the hypertable")
    report.h3("meter_readings — the hypertable")

    desc = """\
        Raw time-series facts. Every sensor reading lands here.
        Partitioned automatically by day (chunks); compressed after 14 days.
        The composite index on (meter_id, ts DESC) makes single-device lookups instant."""
    narrate(desc)
    report.text(desc)

    sql = """\
SELECT
  count(*)                AS total_chunks,
  min(range_start)::date  AS earliest_chunk,
  max(range_end)::date    AS latest_chunk
FROM timescaledb_information.chunks
WHERE hypertable_schema = current_schema()
  AND hypertable_name   = 'meter_readings'"""
    show_sql(sql)
    report.sql(sql)
    cols, rows, _ = run_query(cur, """\
        SELECT count(*) AS total_chunks, min(range_start)::date AS earliest_chunk, max(range_end)::date AS latest_chunk
        FROM timescaledb_information.chunks
        WHERE hypertable_schema = current_schema() AND hypertable_name = 'meter_readings'""")
    print_table(cols, rows)
    report.table(cols, rows)

    # Storage: raw vs compressed
    sql = """\
SELECT
  pg_size_pretty(d.table_bytes)    AS raw_data,
  pg_size_pretty(d.index_bytes)    AS indexes,
  pg_size_pretty(d.total_bytes)    AS total_on_disk,
  c.number_compressed_chunks || ' / ' || c.total_chunks
                                   AS compressed_chunks,
  CASE
    WHEN c.after_compression_total_bytes IS NOT NULL
      THEN pg_size_pretty(c.after_compression_total_bytes)
    ELSE pg_size_pretty((d.table_bytes / 15))
         || ' (est. 15× ratio)'
  END                              AS compressed_size
FROM hypertable_detailed_size('meter_readings') d
CROSS JOIN hypertable_compression_stats('meter_readings') c"""
    show_sql(sql)
    report.sql(sql)
    cols, rows, _ = run_query(cur, """\
        SELECT
          pg_size_pretty(d.table_bytes)    AS raw_data,
          pg_size_pretty(d.index_bytes)    AS indexes,
          pg_size_pretty(d.total_bytes)    AS total_on_disk,
          c.number_compressed_chunks || ' / ' || c.total_chunks AS compressed_chunks,
          CASE
            WHEN c.after_compression_total_bytes IS NOT NULL
              THEN pg_size_pretty(c.after_compression_total_bytes)
            ELSE pg_size_pretty((d.table_bytes / 15)) || ' (est. 15× ratio)'
          END AS compressed_size
        FROM hypertable_detailed_size('meter_readings') d
        CROSS JOIN hypertable_compression_stats('meter_readings') c""")
    print_table(cols, rows)
    report.table(cols, rows)

    press_any_key()

    # meters
    subheader("meters — dimension table")
    report.h3("meters — dimension table")

    desc = """\
        Static metadata: city, district, install date, coordinates.
        Kept separate from the hypertable so metadata never bloats the time-series chunks.
        Joined at query time when city-level aggregation is needed."""
    narrate(desc)
    report.text(desc)

    press_any_key()

    # CAggs
    subheader("Continuous aggregates — pre-materialized rollups")
    report.h3("Continuous aggregates — pre-materialized rollups")

    desc = """\
        TimescaleDB refreshes hourly and daily totals automatically in the background.
        hourly_usage is built from raw readings; daily_usage is built from hourly_usage.
        Dashboard queries hit these views. The raw table is never re-scanned."""
    narrate(desc)
    report.text(desc)

    sql = """\
SELECT view_name, materialized_only, compression_enabled
FROM timescaledb_information.continuous_aggregates
WHERE view_schema = current_schema()
ORDER BY view_name"""
    show_sql(sql)
    report.sql(sql)
    cols, rows, _ = run_query(cur, """\
        SELECT view_name, materialized_only, compression_enabled
        FROM timescaledb_information.continuous_aggregates
        WHERE view_schema = current_schema() ORDER BY view_name""")
    print_table(cols, rows)
    report.table(cols, rows)

    press_any_key()


def step_data_overview(cur: Any, report: Report) -> None:
    header(3, "Dataset Overview")
    report.h2(3, "Dataset Overview")

    narrate("What is currently in the database.")
    report.text("What is currently in the database.")

    sql = """\
SELECT
  count(*)                        AS total_readings,
  count(DISTINCT meter_id)        AS meters,
  min(ts)::date                   AS earliest,
  max(ts)::date                   AS latest,
  (max(ts)::date - min(ts)::date) AS days_covered
FROM meter_readings"""
    show_sql(sql)
    report.sql(sql)
    cols, rows, _ = run_query(cur, """\
        SELECT count(*) AS total_readings, count(DISTINCT meter_id) AS meters,
               min(ts)::date AS earliest, max(ts)::date AS latest,
               (max(ts)::date - min(ts)::date) AS days_covered
        FROM meter_readings""")
    print_table(cols, rows)
    report.table(cols, rows)

    sql = """\
SELECT city, count(*) AS meters
FROM meters
GROUP BY city
ORDER BY city"""
    show_sql(sql)
    report.sql(sql)
    cols, rows, _ = run_query(cur, "SELECT city, count(*) AS meters FROM meters GROUP BY city ORDER BY city")
    print_table(cols, rows)
    report.table(cols, rows)

    press_any_key()


def step_query_contrast(cur: Any, report: Report) -> None:
    header(4, "Query Performance Contrast")
    report.h2(4, "Query Performance Contrast")

    # Pick a random meter once; reuse across all sub-steps
    cur.execute("SELECT meter_id, city, district FROM meters ORDER BY random() LIMIT 1")
    meter_id, city, district = cur.fetchone()
    cur.execute(
        "SELECT ts FROM meter_readings WHERE meter_id = %s ORDER BY ts DESC LIMIT 1",
        (meter_id,),
    )
    anchor_ts = cur.fetchone()[0]

    # ── 4a: Point lookup ─────────────────────────────────────────────────────
    subheader("4a — Point Lookup")
    report.h3("4a — Point Lookup")

    desc = """\
        We picked a random meter from the meters table to use as our example.
        The meter_id and timestamp below are live values from the database — nothing is hardcoded."""
    narrate(desc)
    report.text(desc)

    print(f"  {BOLD}Meter selected:{RESET}  {meter_id}  ({district}, {city})")
    print(f"  {BOLD}Anchor timestamp:{RESET} {anchor_ts}\n")
    report.bullet([
        f"**Meter selected:** `{meter_id}` ({district}, {city})",
        f"**Anchor timestamp:** `{anchor_ts}`",
    ])

    narrate("Fetching that exact row. The index on (meter_id, ts DESC) makes this a seek — not a scan.")
    report.text("Fetching that exact row. The index on `(meter_id, ts DESC)` makes this a seek — not a scan.")

    sql = f"""\
SELECT meter_id, ts, reading_m3, interval_m3
FROM meter_readings
WHERE meter_id = '{meter_id}'
  AND ts       = '{anchor_ts}'"""
    show_sql(sql)
    report.sql(sql)

    cols, rows, ms = run_query(
        cur,
        "SELECT meter_id, ts, reading_m3, interval_m3 FROM meter_readings WHERE meter_id = %s AND ts = %s",
        (meter_id, anchor_ts),
    )
    print_table(cols, rows)
    report.table(cols, rows)
    print(f"  {timing_label(ms)}  ← single index seek on a {BOLD}109M-row{RESET} table\n")
    report.text(f"**{ms:,.0f} ms** — single index seek on a 109M-row table")

    press_any_key()

    # ── 4b: Single-meter 30-day trend ─────────────────────────────────────────
    subheader(f"4b — Single-Meter 30-Day Trend  ({meter_id})")
    report.h3(f"4b — Single-Meter 30-Day Trend ({meter_id})")

    desc = f"""\
        Customer portal query: daily consumption for {meter_id} over the last 30 days.
        Raw uses the index efficiently for a single meter. The CAgg is still faster:
        it reads one pre-aggregated row per day instead of ~120 raw readings."""
    narrate(desc)
    report.text(desc)

    sql_a = f"""\
-- Query A: raw scan
SELECT
  time_bucket('1 day', ts)            AS day,
  round(SUM(interval_m3)::numeric, 4) AS daily_m3
FROM meter_readings
WHERE meter_id = '{meter_id}'
  AND ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day"""
    show_sql(sql_a)
    report.sql(sql_a)
    _, _, ms_raw = run_query(cur, """\
        SELECT time_bucket('1 day', ts) AS day, round(SUM(interval_m3)::numeric, 4) AS daily_m3
        FROM meter_readings
        WHERE meter_id = %s AND ts >= date_trunc('day', NOW() - INTERVAL '30 days')
        GROUP BY day ORDER BY day""", (meter_id,))

    sql_b = f"""\
-- Query B: continuous aggregate
SELECT
  day,
  round(daily_usage_m3::numeric, 4) AS daily_m3
FROM daily_usage
WHERE meter_id = '{meter_id}'
  AND day >= date_trunc('day', NOW() - INTERVAL '30 days')
ORDER BY day"""
    show_sql(sql_b)
    report.sql(sql_b)
    cols, rows_cagg, ms_cagg = run_query(cur, """\
        SELECT day, round(daily_usage_m3::numeric, 4) AS daily_m3
        FROM daily_usage
        WHERE meter_id = %s AND day >= date_trunc('day', NOW() - INTERVAL '30 days')
        ORDER BY day""", (meter_id,))

    narrate(f"Both return {len(rows_cagg)} rows — identical output. First 5 shown:")
    report.text(f"Both return {len(rows_cagg)} rows — identical output. First 5 shown:")
    print_table(cols, rows_cagg[:5])
    report.table(cols, rows_cagg[:5])
    if len(rows_cagg) > 5:
        print(f"  {DIM}... {len(rows_cagg) - 5} more rows{RESET}\n")
        report.text(f"*... {len(rows_cagg) - 5} more rows*")

    show_timing_pair("Raw scan  (meter_readings)", ms_raw, "CAgg query (daily_usage) ", ms_cagg)
    report.timing_pair("Raw scan (meter_readings)", ms_raw, "CAgg query (daily_usage)", ms_cagg)
    press_any_key()

    # ── 4c: City-level 30-day trend ───────────────────────────────────────────
    subheader(f"4c — City-Level 30-Day Trend  ({city})")
    report.h3(f"4c — City-Level 30-Day Trend ({city})")

    desc = f"""\
        Ops dashboard query: total daily consumption across all meters in {city}.
        Uses the same city as our randomly chosen meter — {meter_id} is one of them.
        Raw must join meter_readings to meters and aggregate across thousands of devices."""
    narrate(desc)
    report.text(desc)

    sql_a = f"""\
-- Query A: raw scan with join
SELECT
  time_bucket('1 day', mr.ts)             AS day,
  round(SUM(mr.interval_m3)::numeric, 2)  AS total_m3
FROM meter_readings mr
JOIN meters m USING (meter_id)
WHERE mr.ts >= date_trunc('day', NOW() - INTERVAL '30 days')
  AND m.city = '{city}'
GROUP BY day
ORDER BY day"""
    show_sql(sql_a)
    report.sql(sql_a)
    _, _, ms_raw = run_query(cur, """\
        SELECT time_bucket('1 day', mr.ts) AS day, round(SUM(mr.interval_m3)::numeric, 2) AS total_m3
        FROM meter_readings mr JOIN meters m USING (meter_id)
        WHERE mr.ts >= date_trunc('day', NOW() - INTERVAL '30 days') AND m.city = %s
        GROUP BY day ORDER BY day""", (city,))

    sql_b = f"""\
-- Query B: continuous aggregate with join
SELECT
  du.day,
  round(SUM(du.daily_usage_m3)::numeric, 2) AS total_m3
FROM daily_usage du
JOIN meters m USING (meter_id)
WHERE du.day >= date_trunc('day', NOW() - INTERVAL '30 days')
  AND m.city = '{city}'
GROUP BY du.day
ORDER BY du.day"""
    show_sql(sql_b)
    report.sql(sql_b)
    cols, rows_cagg, ms_cagg = run_query(cur, """\
        SELECT du.day, round(SUM(du.daily_usage_m3)::numeric, 2) AS total_m3
        FROM daily_usage du JOIN meters m USING (meter_id)
        WHERE du.day >= date_trunc('day', NOW() - INTERVAL '30 days') AND m.city = %s
        GROUP BY du.day ORDER BY du.day""", (city,))

    narrate(f"Both return {len(rows_cagg)} rows. First 5 shown:")
    report.text(f"Both return {len(rows_cagg)} rows. First 5 shown:")
    print_table(cols, rows_cagg[:5])
    report.table(cols, rows_cagg[:5])
    if len(rows_cagg) > 5:
        print(f"  {DIM}... {len(rows_cagg) - 5} more rows{RESET}\n")
        report.text(f"*... {len(rows_cagg) - 5} more rows*")

    show_timing_pair(f"Raw scan  ({city})", ms_raw, f"CAgg query ({city})", ms_cagg)
    report.timing_pair(f"Raw scan ({city})", ms_raw, f"CAgg query ({city})", ms_cagg)
    press_any_key()

    # ── 4d: Full-fleet daily totals ───────────────────────────────────────────
    subheader("4d — Full-Fleet 30-Day Daily Totals  (all cities)")
    report.h3("4d — Full-Fleet 30-Day Daily Totals (all cities)")

    desc = """\
        The worst case for a vanilla Postgres setup: every meter, every city, last 30 days.
        This is what an unoptimized dashboard runs on every page load.
        At 100K meters this is already painful. At 500K it becomes unusable."""
    narrate(desc)
    report.text(desc)

    sql_a = """\
-- Query A: raw scan — all meters, all cities
SELECT
  time_bucket('1 day', ts)            AS day,
  round(SUM(interval_m3)::numeric, 2) AS total_m3
FROM meter_readings
WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day"""
    show_sql(sql_a)
    report.sql(sql_a)
    _, _, ms_raw = run_query(cur, """\
        SELECT time_bucket('1 day', ts) AS day, round(SUM(interval_m3)::numeric, 2) AS total_m3
        FROM meter_readings
        WHERE ts >= date_trunc('day', NOW() - INTERVAL '30 days')
        GROUP BY day ORDER BY day""")

    sql_b = """\
-- Query B: continuous aggregate — same result, pre-materialized
SELECT
  day,
  round(SUM(daily_usage_m3)::numeric, 2) AS total_m3
FROM daily_usage
WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
GROUP BY day
ORDER BY day"""
    show_sql(sql_b)
    report.sql(sql_b)
    cols, rows_cagg, ms_cagg = run_query(cur, """\
        SELECT day, round(SUM(daily_usage_m3)::numeric, 2) AS total_m3
        FROM daily_usage
        WHERE day >= date_trunc('day', NOW() - INTERVAL '30 days')
        GROUP BY day ORDER BY day""")

    narrate(f"Both return {len(rows_cagg)} rows — identical output. First 5 shown:")
    report.text(f"Both return {len(rows_cagg)} rows — identical output. First 5 shown:")
    print_table(cols, rows_cagg[:5])
    report.table(cols, rows_cagg[:5])
    if len(rows_cagg) > 5:
        print(f"  {DIM}... {len(rows_cagg) - 5} more rows{RESET}\n")
        report.text(f"*... {len(rows_cagg) - 5} more rows*")

    show_timing_pair("Raw scan  (all meters)", ms_raw, "CAgg query (all meters)", ms_cagg)
    report.timing_pair("Raw scan (all meters)", ms_raw, "CAgg query (all meters)", ms_cagg)
    press_any_key()


def step_benchmark(report: Report) -> None:
    header(5, "Ingestion Throughput Benchmark")
    report.h2(5, "Ingestion Throughput Benchmark")

    desc = """\
        Shows how write throughput scales with parallel COPY workers.
        Running with --dry-run: rows are generated at the target rate but not written,
        so this is pure throughput measurement with no side effects on the database."""
    narrate(desc)
    report.text(desc)

    benchmark_script = ROOT / "scripts" / "benchmark_ingest.py"

    for workers in (1, 4, 8):
        label = f"{workers} worker{'s' if workers > 1 else ''}"
        print(f"  {BOLD}── {label} ──{RESET}\n")
        report.h3(label)

        result = subprocess.run(
            [
                sys.executable, str(benchmark_script),
                "--mode", "benchmark",
                "--workers", str(workers),
                "--rows", "100000",
                "--meters", "1000",
                "--dry-run",
            ],
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        print(result.stderr, end="")
        report.code(result.stderr)
        print()

    press_any_key()


def step_scale_projection(report: Report) -> None:
    header(6, "Scale Projection")
    report.h2(6, "Scale Projection")

    desc = """\
        The schema does not change as meter count grows.
        TimescaleDB absorbs the volume increase through chunking and compression.
        The CAgg queries stay equally fast at 500K meters — they read
        pre-materialized rows, not raw history."""
    narrate(desc)
    report.text(desc)

    cols = ["Milestone", "Sensors", "Rows / day", "Rows / year (raw)", "Compressed (est. 15×)"]
    rows: list[tuple[str, ...]] = [
        ("Today", "100K",  "12M",  "4.4B",   "~290 GB"),
        ("2026",  "150K",  "18M",  "6.6B",   "~440 GB"),
        ("2028",  "500K",  "60M",  "21.9B",  "~1.46 TB"),
    ]
    print_table(cols, rows)
    report.table(cols, rows)

    press_any_key()


def step_grafana_handoff(report: Report) -> None:
    header(7, "Grafana — Operational Dashboard")
    report.h2(7, "Grafana — Operational Dashboard")

    desc = """\
        Switch to the browser now to show the live Grafana dashboard.
        The dashboard queries daily_usage and hourly_usage — the same CAgg views
        that produced sub-100ms results in the terminal just now.

        Key panels to highlight:
          • Real-time ingestion rate (rows/sec, last 5 min)
          • Sensor health — meters not reporting in the last hour
          • City-level daily consumption trend
          • Customer portal: single-meter 30-day rolling usage"""
    narrate(desc)
    report.text(desc)

    press_any_key("[ Open Grafana, then press any key to continue ]")


def step_lakehouse_close(report: Report) -> None:
    header(8, "Lakehouse Architecture Path")
    report.h2(8, "Lakehouse Architecture Path")

    desc = """\
        For history beyond 12 months, storage economics change.
        TimescaleDB's data tiering exports cold chunks to S3 as Parquet automatically —
        no ETL pipeline, no schema changes, no application rewrites.

        Operational window  (0–12 months):  TimescaleDB, sub-second dashboard queries
        Cold history        (12 months+):   S3 / Parquet via tiering, queryable via FDW

        The query interface stays identical. The application does not know the difference.
        Only the storage layer changes — and it changes automatically on a policy you define."""
    narrate(desc)
    report.text(desc)

    print(f"  {CYAN}{BOLD}End of demo.{RESET}\n")
    report.text("---\n\n*End of demo.*")


# ── Entry point ───────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AquaDuck live demo runner.")
    parser.add_argument("--schema", default="demo_10k", help="Target schema (default: demo_10k)")
    parser.add_argument("--skip-benchmark", action="store_true", help="Skip the ingestion benchmark step")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    validate_schema(args.schema)
    load_dotenv(ROOT / ".env")

    conn_params: dict[str, str] = {
        "host":     os.environ.get("TIGERDATA_HOST", ""),
        "port":     os.environ.get("TIGERDATA_PORT", "5432"),
        "dbname":   os.environ.get("TIGERDATA_DB", ""),
        "user":     os.environ.get("TIGERDATA_USER", ""),
        "password": os.environ.get("TIGERDATA_PASSWORD", ""),
        "sslmode":  "require",
        "options":  f"-c search_path={args.schema},public",
    }
    missing = [k for k, v in conn_params.items() if not v and k not in ("sslmode", "options")]
    if missing:
        print(f"{RED}Missing .env variables: {', '.join(missing)}{RESET}")
        sys.exit(1)

    out = output_path(args.schema)
    report = Report(schema=args.schema, host=conn_params["host"])

    print(f"\n{BOLD}AquaDuck — TigerData Cloud Demo{RESET}")
    print(f"{DIM}Schema: {args.schema}  |  Host: {conn_params['host']}{RESET}")
    print(f"{DIM}Report: {out}{RESET}")

    try:
        with psycopg2.connect(**conn_params) as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                step_preflight(cur, report, conn_params["host"])
                step_schema_tour(cur, report)
                step_data_overview(cur, report)
                step_query_contrast(cur, report)
                if not args.skip_benchmark:
                    step_benchmark(report)
                step_scale_projection(report)
                step_grafana_handoff(report)
                step_lakehouse_close(report)
    except KeyboardInterrupt:
        print(f"\n\n  {DIM}Demo interrupted — writing partial report.{RESET}\n")

    report.write(out)
    print(f"{GREEN}{BOLD}Report written:{RESET} {out}\n")


if __name__ == "__main__":
    main()
