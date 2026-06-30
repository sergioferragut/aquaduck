#!/usr/bin/env python3
"""Benchmark parallel ingestion using COPY into TigerData Cloud.

Modes:
  benchmark   — parallel COPY of synthetic rows; measures raw throughput
  generate    — fetch latest meter states from DB, write one hour of rows to CSV
  ingest      — load a pre-generated CSV into meter_readings; measures COPY-only time
  incremental — generate + ingest in one step; writes a markdown report to docs/

Usage:
  python scripts/benchmark_ingest.py --mode benchmark --workers 4 --rows 100000 --meters 1000
  python scripts/benchmark_ingest.py --mode generate --schema demo_1k --meters 1000 --rate 5 --output logs/hour.csv
  python scripts/benchmark_ingest.py --mode ingest --schema demo_1k --input logs/hour.csv --workers 4
  python scripts/benchmark_ingest.py --mode incremental --workers 4 --meters 1000 --rate 5 --schema demo_1k
"""

from __future__ import annotations

import argparse
import dataclasses
import io
import os
import random
import re
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import psycopg2
from dotenv import load_dotenv
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark parallel COPY ingestion.")
    parser.add_argument(
        "--mode",
        choices=("benchmark", "generate", "ingest", "incremental"),
        default="benchmark",
        help="Ingestion mode.",
    )
    parser.add_argument("--workers", type=int, default=4, help="Number of parallel COPY workers.")
    parser.add_argument("--rows", type=int, default=100000, help="Total rows to generate (benchmark mode).")
    parser.add_argument("--meters", type=int, default=1000, help="Number of meters to simulate or target.")
    parser.add_argument("--rate", type=int, default=5, help="Readings per meter per hour (generate/incremental mode).")
    parser.add_argument("--schema", default="public", help="Target schema (e.g. demo_1k).")
    parser.add_argument("--output", default="", help="CSV output path for generate mode (default: logs/incremental_<schema>.csv).")
    parser.add_argument("--input", default="", help="CSV input path for ingest mode.")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without writing to the database.")

    span = parser.add_mutually_exclusive_group()
    span.add_argument("--hours", type=float, default=1.0, help="Hours of data to generate per meter (default: 1).")
    span.add_argument("--fill-gap", action="store_true", help="Generate data from max ts up to now instead of --hours.")

    return parser.parse_args()


def load_env() -> dict[str, str]:
    load_dotenv()
    env = {
        "host": os.environ.get("TIGERDATA_HOST", ""),
        "port": os.environ.get("TIGERDATA_PORT", "5432"),
        "dbname": os.environ.get("TIGERDATA_DB", ""),
        "user": os.environ.get("TIGERDATA_USER", ""),
        "password": os.environ.get("TIGERDATA_PASSWORD", ""),
    }
    missing = [k for k, v in env.items() if not v]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
    return env


def validate_schema(schema: str) -> None:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", schema):
        raise ValueError(f"Invalid schema name: {schema}")


def connect(env: dict[str, str], schema: str | None = None) -> psycopg2.extensions.connection:
    params = {k: v for k, v in env.items() if k not in ("dry_run",)}
    if schema:
        params["options"] = f"-c search_path={schema},public"
    return psycopg2.connect(**params)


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


# ── Stats dataclasses ─────────────────────────────────────────────────────────

@dataclasses.dataclass(frozen=True)
class GenerateStats:
    schema: str
    meters: int
    rate: int
    hours_covered: float
    fill_gap: bool
    global_max_ts: datetime
    window_start: datetime
    window_end: datetime
    rows_generated: int


@dataclasses.dataclass(frozen=True)
class IngestStats:
    rows_ingested: int
    elapsed_s: float
    rows_per_sec: float
    workers: int
    dry_run: bool
    cagg_refresh_s: dict[str, float]  # view → elapsed seconds; empty when dry_run


# ── Markdown report ───────────────────────────────────────────────────────────

def write_report(
    gen: GenerateStats,
    ingest: IngestStats,
    host: str,
) -> Path:
    svc = _tiger_service_info(host)
    date_str = time.strftime("%Y-%m-%d %H:%M")
    timeframe = gen.window_start.strftime("%Y-%m-%dT%H%M")
    suffix = f"-{ingest.workers}w" + ("-fill-gap" if gen.fill_gap else "")
    out = ROOT / "docs" / f"incremental-load-{gen.schema}-{timeframe}{suffix}.md"
    out.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        f"# AquaDuck Incremental Ingest — `{gen.schema}`",
        "",
        "| | |",
        "|---|---|",
        f"| **Schema** | `{gen.schema}` |",
        f"| **Date** | {date_str} |",
        f"| **Dry run** | {'yes' if ingest.dry_run else 'no'} |",
        "",
    ]

    if svc:
        lines += [
            "## Service Cluster",
            "",
            "| Property | Value |",
            "|---|---|",
        ]
        for key in ("Name", "Status", "CPU", "Memory", "Region", "Environment"):
            if key in svc:
                lines.append(f"| **{key}** | {svc[key]} |")
        lines.append("")

    lines += [
        "## Generation",
        "",
        "| Parameter | Value |",
        "|---|---|",
        f"| Meters | {gen.meters:,} |",
        f"| Rate | {gen.rate} readings / meter / hour |",
        f"| Hours covered | {gen.hours_covered:.2f} |",
        f"| Rows generated | {gen.rows_generated:,} |",
        f"| Previous high-water mark | `{gen.global_max_ts.isoformat()}` |",
        f"| Window start | `{gen.window_start.isoformat()}` |",
        f"| Window end | `{gen.window_end.isoformat()}` |",
        "",
    ]

    lines += [
        "## Ingest",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Workers | {ingest.workers} |",
        f"| Rows ingested | {ingest.rows_ingested:,} |",
        f"| Elapsed | {ingest.elapsed_s:.3f} s |",
        f"| Throughput | {ingest.rows_per_sec:,.0f} rows / sec |",
        "",
    ]

    if ingest.cagg_refresh_s:
        total_refresh = sum(ingest.cagg_refresh_s.values())
        lines += [
            "## CAgg Refresh",
            "",
            "| View | Elapsed |",
            "|---|---|",
        ]
        for view, secs in ingest.cagg_refresh_s.items():
            lines.append(f"| `{view}` | {secs:.3f} s |")
        lines += [
            f"| **Total** | **{total_refresh:.3f} s** |",
            "",
        ]

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


# ── Row generation ────────────────────────────────────────────────────────────

# UTC → Pacific offset for time-of-day patterns (PDT = UTC-7).
# Patterns are computed in local time so dashboards look right in a Pacific-timezone browser.
_LOCAL_TZ_OFFSET_H = -7


def _household_size(meter_id: str) -> int:
    """Stable 1-5 person count per meter, weighted toward 2-3 people."""
    n = abs(hash(meter_id + "::hh")) % 100
    # cumulative: 1p=8%, 2p=30%, 3p=35%, 4p=20%, 5p=7%
    if n < 8:  return 1
    if n < 38: return 2
    if n < 73: return 3
    if n < 93: return 4
    return 5


def _usage_multiplier(ts: datetime, meter_id: str, household_size: int) -> float:
    """Return a demand multiplier for a single reading.

    Combines time-of-day pattern (in local Pacific time), day-of-week behaviour,
    household size, and a per-meter weekly laundry window.
    """
    local_hour_f = (ts.hour + ts.minute / 60.0 + _LOCAL_TZ_OFFSET_H) % 24
    # Shift weekday when the UTC→local conversion crosses midnight.
    day_shift = (ts.hour + _LOCAL_TZ_OFFSET_H) // 24
    local_weekday = (ts.weekday() + day_shift) % 7
    is_weekend = local_weekday >= 5

    h = local_hour_f
    if h < 5.5:
        tod = 0.04                          # deep night — nearly zero
    elif h < 6.5:
        tod = 0.30                          # early risers stirring
    elif h < 7.5:
        tod = 3.50                          # morning shower peak
    elif h < 9.0:
        tod = 2.00                          # still getting ready, breakfast
    elif h < 11.0:
        tod = 0.85 if is_weekend else 0.30  # mid-morning
    elif h < 13.0:
        tod = 1.00 if is_weekend else 0.20  # lunch (weekend cooking vs quiet weekday)
    elif h < 16.0:
        tod = 0.65 if is_weekend else 0.20  # afternoon
    elif h < 17.5:
        tod = 0.55                          # late afternoon
    elif h < 19.0:
        tod = 1.80                          # dinner cooking
    elif h < 20.5:
        tod = 1.30                          # dishwasher + evening cleanup
    elif h < 22.0:
        tod = 0.40                          # winding down
    else:
        tod = 0.08                          # late night

    # Household size: 2-person household = 1.0 baseline
    size_factor = 0.55 + (household_size - 1) * 0.35   # 1p→0.55, 5p→1.95

    # Laundry: one weekday + start hour stable per meter, 2.5h window
    laundry_day   = abs(hash(meter_id + "::laundry_day"))  % 7
    laundry_start = abs(hash(meter_id + "::laundry_hour")) % 4 + 9   # 9–12 local
    in_laundry = (local_weekday == laundry_day and laundry_start <= h < laundry_start + 2.5)
    laundry_boost = 1.7 if in_laundry else 1.0

    return tod * size_factor * laundry_boost


def generate_reading_rows(
    meter_id: str,
    row_count: int,
    start_ts: datetime | None = None,
    start_cumulative: float | None = None,
    interval_s: float | None = None,  # seconds between readings; defaults to 3600/row_count (1 hour span)
) -> list[tuple[str, str, str, str]]:
    if start_ts is None:
        start_ts = datetime.now().replace(minute=0, second=0, microsecond=0)
    if start_cumulative is None:
        start_cumulative = random.uniform(1000.0, 5000.0)

    interval = timedelta(seconds=interval_s if interval_s is not None else 3600 / row_count)
    household_size = _household_size(meter_id)
    # Base delta at neutral multiplier (2-person household, midday weekday).
    # Noise is proportional to the mean so quiet periods stay quiet.
    base_mu = 0.34
    rows: list[tuple[str, str, str, str]] = []
    cumulative = start_cumulative
    current = start_ts

    for _ in range(row_count):
        multiplier = _usage_multiplier(current, meter_id, household_size)
        mu = base_mu * multiplier
        delta = max(0.001, random.gauss(mu, mu * 0.20))
        cumulative += delta
        rows.append((meter_id, current.isoformat(), f"{cumulative:.6f}", f"{delta:.6f}"))
        current += interval

    return rows


def copy_rows(env: dict[str, str], rows: Iterable[tuple[str, str, str, str]], schema: str | None = None) -> int:
    rows_list = list(rows)
    if not rows_list:
        return 0
    if env.get("dry_run") == "true":
        return len(rows_list)

    buf = io.StringIO()
    for row in rows_list:
        buf.write(",".join(row) + "\n")
    buf.seek(0)

    conn = connect(env, schema)
    with conn:
        with conn.cursor() as cur:
            cur.copy_expert(
                "COPY meter_readings (meter_id, ts, reading_m3, interval_m3) FROM STDIN WITH CSV",
                buf,
            )
    return len(rows_list)


def fetch_latest_meter_states(env: dict[str, str], schema: str, meter_ids: list[str]) -> list[tuple[str, datetime, float]]:
    validate_schema(schema)
    with connect(env, schema) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT meter_id, ts, reading_m3
                FROM (
                    SELECT meter_id, ts, reading_m3,
                           ROW_NUMBER() OVER (PARTITION BY meter_id ORDER BY ts DESC) AS rn
                    FROM meter_readings
                    WHERE meter_id = ANY(%s)
                ) s
                WHERE rn = 1
                ORDER BY meter_id
                """,
                (meter_ids,),
            )
            rows = cur.fetchall()
    state_by_meter = {meter_id: (ts, reading_m3) for meter_id, ts, reading_m3 in rows}
    return [
        (meter_id, *state_by_meter[meter_id])
        for meter_id in meter_ids
        if meter_id in state_by_meter
    ]


def refresh_caggs(env: dict[str, str], schema: str) -> dict[str, float]:
    """Refresh CAggs bottom-up and return per-view elapsed seconds."""
    validate_schema(schema)
    print(f"Refreshing continuous aggregates for schema '{schema}'...", file=sys.stderr)
    timings: dict[str, float] = {}
    conn = connect(env, schema)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            for view in ("hourly_usage", "district_hourly", "daily_usage"):
                t0 = time.perf_counter()
                cur.execute(f"CALL refresh_continuous_aggregate('{schema}.{view}', NULL, NULL)")
                timings[view] = time.perf_counter() - t0
                print(f"  {view} refreshed in {timings[view]:.3f}s.", file=sys.stderr)
    finally:
        conn.close()
    return timings


def meter_id_range(count: int) -> list[str]:
    start = 100000
    return [f"WM-{start + i}" for i in range(count)]


# ── modes ─────────────────────────────────────────────────────────────────────

def run_benchmark(args: argparse.Namespace, env: dict[str, str]) -> None:
    meter_ids = meter_id_range(args.meters)
    rows_per_meter = max(1, args.rows // args.meters)
    total_rows = rows_per_meter * args.meters
    chunk_size = max(1, args.meters // args.workers)

    print(f"Benchmarking {args.workers} workers, ~{total_rows:,} rows ({rows_per_meter} rows/meter).", file=sys.stderr)

    def worker(meter_chunk: list[str]) -> int:
        total = 0
        for meter_id in meter_chunk:
            rows = generate_reading_rows(meter_id, rows_per_meter)
            total += copy_rows(env, rows)
        return total

    start = time.perf_counter()
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [
            executor.submit(worker, meter_ids[i * chunk_size:(i + 1) * chunk_size])
            for i in range(args.workers)
        ]
        for future in tqdm(futures, desc="Workers", unit="worker"):
            completed += future.result()

    elapsed = time.perf_counter() - start
    print(f"Finished {completed:,} rows in {elapsed:.2f}s ({completed / elapsed:,.0f} rows/sec).", file=sys.stderr)


def run_generate(args: argparse.Namespace, env: dict[str, str]) -> tuple[Path, GenerateStats]:
    """Fetch latest meter states, generate readings, write to CSV.

    All meters align to the global MAX(ts) high-water mark.
    --hours N  : generate N hours of readings per meter (default 1).
    --fill-gap : generate from the high-water mark up to now.
    """
    validate_schema(args.schema)
    meter_ids = meter_id_range(args.meters)
    meter_states = fetch_latest_meter_states(env, args.schema, meter_ids)
    if not meter_states:
        raise SystemExit("No existing meter_readings rows found for the requested meter IDs.")

    output_path = Path(args.output) if args.output else Path("logs") / f"incremental_{args.schema}.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    interval_s = 3600.0 / args.rate  # seconds between consecutive readings
    global_max_ts = max(ts for _, ts, _ in meter_states)
    window_start = global_max_ts + timedelta(seconds=interval_s)

    if args.fill_gap:
        now_utc = datetime.now(tz=timezone.utc)
        gap_s = (now_utc - global_max_ts).total_seconds()
        if gap_s <= interval_s:
            raise SystemExit(
                f"Gap ({gap_s:.0f}s) is smaller than one reading interval ({interval_s:.0f}s) — nothing to fill."
            )
        rows_per_meter = int(gap_s / interval_s)
        hours_covered = gap_s / 3600.0
        mode_label = f"fill-gap to now ({hours_covered:.2f} h)"
    else:
        rows_per_meter = max(1, int(args.hours * args.rate))
        hours_covered = args.hours
        mode_label = f"{args.hours:.2f} h"

    window_end = window_start + timedelta(seconds=interval_s * (rows_per_meter - 1))

    print(
        f"Global max ts: {global_max_ts.isoformat()}  |  mode: {mode_label}",
        file=sys.stderr,
    )
    print(
        f"Window: [{window_start.isoformat()} … {window_end.isoformat()}]  "
        f"({rows_per_meter} readings / meter)",
        file=sys.stderr,
    )

    row_count = 0
    with output_path.open("w", encoding="utf-8") as f:
        for meter_id, _last_ts, last_cumulative in meter_states:
            rows = generate_reading_rows(
                meter_id, rows_per_meter,
                start_ts=window_start,
                start_cumulative=last_cumulative,
                interval_s=interval_s,
            )
            for row in rows:
                f.write(",".join(row) + "\n")
            row_count += len(rows)

    print(
        f"Generated {row_count:,} rows for {len(meter_states):,} meters → {output_path}",
        file=sys.stderr,
    )

    stats = GenerateStats(
        schema=args.schema,
        meters=len(meter_states),
        rate=args.rate,
        hours_covered=hours_covered,
        fill_gap=args.fill_gap,
        global_max_ts=global_max_ts,
        window_start=window_start,
        window_end=window_end,
        rows_generated=row_count,
    )
    return output_path, stats


def run_ingest(
    args: argparse.Namespace,
    env: dict[str, str],
    input_path: Path | None = None,
) -> IngestStats:
    """Load a pre-generated CSV into meter_readings; measure and report COPY-only time."""
    validate_schema(args.schema)
    path = input_path or (Path(args.input) if args.input else None)
    if not path:
        raise SystemExit("--input is required for ingest mode.")
    if not path.exists():
        raise SystemExit(f"Input file not found: {path}")

    # Bucket rows by meter_id so each worker gets a contiguous slice per meter.
    meter_rows: dict[str, list[tuple[str, str, str, str]]] = defaultdict(list)
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(",", 3)
            meter_rows[parts[0]].append((parts[0], parts[1], parts[2], parts[3]))  # type: ignore[arg-type]

    total_rows = sum(len(v) for v in meter_rows.values())
    meter_list = list(meter_rows.items())
    chunk_size = max(1, len(meter_list) // args.workers)

    print(
        f"Ingesting {total_rows:,} rows for {len(meter_list):,} meters with {args.workers} workers.",
        file=sys.stderr,
    )

    def worker(meter_chunk: list[tuple[str, list[tuple[str, str, str, str]]]]) -> int:
        all_rows = [row for _, rows in meter_chunk for row in rows]
        return copy_rows(env, all_rows, schema=args.schema)

    t0 = time.perf_counter()
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [
            executor.submit(worker, meter_list[i * chunk_size:(i + 1) * chunk_size])
            for i in range(args.workers)
        ]
        for future in tqdm(futures, desc="Workers", unit="worker"):
            completed += future.result()

    elapsed = time.perf_counter() - t0
    rps = completed / elapsed if elapsed else 0.0
    print(f"Ingested {completed:,} rows in {elapsed:.3f}s ({rps:,.0f} rows/sec).", file=sys.stderr)

    cagg_timings: dict[str, float] = {}
    if not args.dry_run:
        cagg_timings = refresh_caggs(env, args.schema)

    return IngestStats(
        rows_ingested=completed,
        elapsed_s=elapsed,
        rows_per_sec=rps,
        workers=args.workers,
        dry_run=args.dry_run,
        cagg_refresh_s=cagg_timings,
    )


def main() -> None:
    args = parse_args()
    env = load_env()
    if args.dry_run:
        env["dry_run"] = "true"

    if args.mode == "benchmark":
        run_benchmark(args, env)

    elif args.mode == "generate":
        run_generate(args, env)

    elif args.mode == "ingest":
        run_ingest(args, env)

    elif args.mode == "incremental":
        csv_path, gen_stats = run_generate(args, env)
        ingest_stats = run_ingest(args, env, input_path=csv_path)
        report_path = write_report(gen_stats, ingest_stats, host=env["host"])
        print(f"Report: {report_path.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
