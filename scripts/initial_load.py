#!/usr/bin/env python3
"""Run the AquaDuck initial load: create schema, generate data, validate, compress.

Usage:
  python scripts/initial_load.py --schema demo_10k --meters 10000
  python scripts/initial_load.py --schema demo_25k --meters 25000 --end-ts 2025-03-31T23:55:00Z
"""

from __future__ import annotations

import argparse
import re
import subprocess
import time
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
DOCS = ROOT / "docs"
ENV_FILE = ROOT / ".env"

SQL_CREATE    = ROOT / "sql" / "migrations" / "0001_create_schema.sql"
SQL_FINALIZE  = ROOT / "sql" / "migrations" / "0002_refresh_and_compress.sql"
SQL_GENERATE_METERS   = ROOT / "sql" / "generators" / "generate_meters.sql"
SQL_GENERATE_READINGS = ROOT / "sql" / "generators" / "generate_meter_readings.sql"
SQL_VALIDATE          = ROOT / "sql" / "generators" / "validate_readings.sql"

PSQL = "psql"


def run_step(name: str, command: Sequence[str], log_file: Path) -> tuple[int, float]:
    LOGS.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with log_file.open("w", encoding="utf-8") as fout:
        fout.write(f"-- {name}\n")
        fout.write("-- command: " + " ".join(command) + "\n")
        fout.write(f"-- started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        process = subprocess.run(command, stdout=fout, stderr=subprocess.STDOUT, cwd=ROOT)
        duration = time.perf_counter() - start
        fout.write(f"\n-- exited: {process.returncode}\n")
        fout.write(f"-- duration_seconds: {duration:.2f}\n")
    return process.returncode, duration


def load_env() -> dict[str, str]:
    env = {}
    if not ENV_FILE.exists():
        raise FileNotFoundError(f"Missing .env file at {ENV_FILE}")
    with ENV_FILE.open("r", encoding="utf-8") as fin:
        for line in fin:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    required = ["TIGERDATA_HOST", "TIGERDATA_PORT", "TIGERDATA_DB", "TIGERDATA_USER", "TIGERDATA_PASSWORD"]
    missing = [k for k in required if k not in env or not env[k]]
    if missing:
        raise ValueError(f"Missing required .env keys: {', '.join(missing)}")
    return env


def build_connection_string(env: dict[str, str]) -> str:
    return (
        f"postgres://{env['TIGERDATA_USER']}:{env['TIGERDATA_PASSWORD']}@"
        f"{env['TIGERDATA_HOST']}:{env['TIGERDATA_PORT']}/{env['TIGERDATA_DB']}?sslmode=require"
    )


def build_psql_command(sql_file: Path, connection_string: str, variables: Sequence[str] | None = None) -> list[str]:
    cmd = [PSQL, "-v", "ON_ERROR_STOP=1", "-d", connection_string, "-f", str(sql_file)]
    if variables:
        for var in variables:
            cmd.extend(["-v", var])
    return cmd


def create_schema_sql(schema: str) -> Path:
    if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', schema):
        raise ValueError(f"Invalid schema name: {schema}")
    LOGS.mkdir(parents=True, exist_ok=True)
    path = LOGS / f"create_schema_{schema}.sql"
    path.write_text(f"CREATE SCHEMA IF NOT EXISTS {schema};\n", encoding="utf-8")
    return path


def _fmt_duration(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = seconds % 60
    return f"{mins}m {secs:.1f}s" if mins else f"{secs:.1f}s"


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


def write_report(
    schema: str,
    args: argparse.Namespace,
    env: dict[str, str],
    results: list[tuple[str, int, float, Path, Path | None]],
    succeeded: bool,
) -> Path:
    DOCS.mkdir(parents=True, exist_ok=True)
    path = DOCS / f"load-{schema}-{time.strftime('%Y-%m-%d')}.md"

    total_duration = sum(d for _, _, d, _, _ in results)
    status_badge = "succeeded" if succeeded else "FAILED"

    lines: list[str] = [
        f"# AquaDuck Initial Load — `{schema}`",
        "",
        "| | |",
        "|---|---|",
        f"| **Schema** | `{schema}` |",
        f"| **Date** | {time.strftime('%Y-%m-%d %H:%M')} |",
        f"| **Status** | {status_badge} |",
        f"| **Total time** | {_fmt_duration(total_duration)} |",
        "",
    ]

    # Service cluster info
    service_info = _tiger_service_info(env.get("TIGERDATA_HOST", ""))
    if service_info:
        lines += ["## Service Cluster", "", "| | |", "|---|---|"]
        for key, val in service_info.items():
            lines.append(f"| **{key}** | {val} |")
        lines.append("")

    # Parameters
    lines += [
        "## Parameters",
        "",
        "| Parameter | Value |",
        "|---|---|",
        f"| meters | {args.meters:,} |",
        f"| rate | {args.rate} readings/hour |",
        f"| start_ts | {args.start_ts} |",
        f"| end_ts | {args.end_ts} |",
        "",
    ]

    # Steps summary table
    lines += [
        "## Steps",
        "",
        "| Step | Status | Duration |",
        "|---|---|---|",
    ]
    for name, returncode, duration, _, _ in results:
        icon = "✓" if returncode == 0 else "✗"
        lines.append(f"| `{name}` | {icon} | {_fmt_duration(duration)} |")
    lines.append("")

    # Per-step SQL
    lines += ["## SQL", ""]
    for name, returncode, duration, log_file, sql_file in results:
        icon = "✓" if returncode == 0 else "✗"
        lines += [
            f"### `{name}` — {icon} {_fmt_duration(duration)}",
            "",
        ]
        if sql_file and sql_file.exists():
            lines += [
                "```sql",
                sql_file.read_text(encoding="utf-8").strip(),
                "```",
                "",
            ]
        lines.append(f"Log: [`{log_file.name}`]({log_file.relative_to(ROOT)})")
        lines.append("")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AquaDuck initial load end to end.")
    parser.add_argument("--meters", type=int, default=100000, help="Number of meters to create.")
    parser.add_argument("--rate", type=int, default=12, help="Readings per meter per hour.")
    parser.add_argument("--start-ts", default="2025-01-01T00:00:00Z", help="Reading history start timestamp.")
    parser.add_argument("--end-ts", default="2025-01-31T23:55:00Z", help="Reading history end timestamp.")
    parser.add_argument("--schema", default="public", help="Target schema (e.g. demo_10k).")
    args = parser.parse_args()

    steps: list[tuple[str, Path, list[str] | None]] = [
        ("create_schema",        SQL_CREATE,            None),
        ("generate_meters",      SQL_GENERATE_METERS,   [f"meters={args.meters}", "start_installed=2025-01-01", "end_installed=2025-03-01"]),
        ("generate_readings",    SQL_GENERATE_READINGS, [f"rate={args.rate}", f"start_ts={args.start_ts}", f"end_ts={args.end_ts}"]),
        ("validate_readings",    SQL_VALIDATE,          None),
        ("refresh_and_compress", SQL_FINALIZE,          None),
    ]

    env = load_env()
    connection_string = build_connection_string(env)

    schema_sql = create_schema_sql(args.schema)
    schema_cmd = build_psql_command(schema_sql, connection_string)
    schema_log = LOGS / f"ensure_schema_{args.schema}.log"
    ret, dur = run_step("ensure_schema", schema_cmd, schema_log)
    if ret != 0:
        print(f"Failed to ensure schema {args.schema} (see {schema_log})")
        raise SystemExit(1)

    results: list[tuple[str, int, float, Path, Path | None]] = []
    succeeded = True

    for name, sql_file, variables in steps:
        log_file = LOGS / f"{name}.log"
        step_vars = [f"schema={args.schema}"] + (variables or [])
        command = build_psql_command(sql_file, connection_string, step_vars)
        ret, dur = run_step(name, command, log_file)
        results.append((name, ret, dur, log_file, sql_file))
        if ret != 0:
            print(f"Step failed: {name} ({_fmt_duration(dur)}) — see {log_file}")
            succeeded = False
            break
        print(f"Step succeeded: {name} ({_fmt_duration(dur)})")

    report_path = write_report(args.schema, args, env, results, succeeded)
    print(f"Report: {report_path.relative_to(ROOT)}")

    if not succeeded:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
