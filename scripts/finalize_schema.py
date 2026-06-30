#!/usr/bin/env python3
"""Parallel CAgg refresh and columnstore conversion for a loaded schema.

Splits work across N concurrent connections so the 90-day backfill at 100k scale
finishes in minutes instead of running as one giant serial transaction.

Usage:
  python scripts/finalize_schema.py --schema demo_100k
  python scripts/finalize_schema.py --schema demo_100k --workers 8 --window-days 7
  python scripts/finalize_schema.py --schema demo_100k --skip-cagg
  python scripts/finalize_schema.py --schema demo_100k --skip-compress
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Iterator

import psycopg2
from dotenv import load_dotenv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--schema", required=True, help="Target schema (e.g. demo_100k).")
    parser.add_argument("--workers", type=int, default=4, help="Parallel connections (default 4).")
    parser.add_argument("--window-days", type=int, default=7, help="CAgg refresh window size in days (default 7).")
    parser.add_argument("--skip-cagg", action="store_true", help="Skip CAgg refresh.")
    parser.add_argument("--skip-compress", action="store_true", help="Skip columnstore conversion.")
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
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")
    return env


def validate_schema(schema: str) -> None:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", schema):
        raise ValueError(f"Invalid schema name: {schema}")


def connect(env: dict[str, str], schema: str) -> psycopg2.extensions.connection:
    conn = psycopg2.connect(**env, options=f"-c search_path={schema},public")
    conn.autocommit = True
    return conn


# ── CAgg refresh ──────────────────────────────────────────────────────────────

def _cagg_refresh_job_ids(env: dict[str, str], schema: str) -> list[int]:
    """Return job IDs for background CAgg refresh policies on this schema."""
    conn = connect(env, schema)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT job_id FROM timescaledb_information.jobs
            WHERE hypertable_schema = %s
              AND proc_name = 'policy_refresh_continuous_aggregate'
            """,
            (schema,),
        )
        ids = [row[0] for row in cur.fetchall()]
    conn.close()
    return ids


def _set_jobs_scheduled(env: dict[str, str], schema: str, job_ids: list[int], scheduled: bool) -> None:
    if not job_ids:
        return
    conn = connect(env, schema)
    with conn.cursor() as cur:
        for jid in job_ids:
            cur.execute("SELECT alter_job(%s, scheduled => %s)", (jid, scheduled))
    conn.close()
    state = "resumed" if scheduled else "paused"
    print(f"  Background refresh jobs {state}: {job_ids}", flush=True)


def refresh_view(env: dict[str, str], schema: str, view: str, buckets_per_batch: int) -> tuple[str, float]:
    """Refresh a full CAgg history using buckets_per_batch for internal batching."""
    sql = (
        f"CALL refresh_continuous_aggregate('{schema}.{view}', NULL, NULL, "
        f"options => '{{\"buckets_per_batch\": {buckets_per_batch}}}'::jsonb);"
    )
    print(f"  → {sql}", flush=True)
    t0 = time.perf_counter()
    conn = connect(env, schema)
    with conn.cursor() as cur:
        cur.execute(
            "CALL refresh_continuous_aggregate(%s, NULL, NULL, options => %s)",
            (f"{schema}.{view}", f'{{"buckets_per_batch": {buckets_per_batch}}}'),
        )
    conn.close()
    return view, time.perf_counter() - t0


def run_cagg_refresh(env: dict[str, str], schema: str, workers: int, window_days: int) -> list[str]:
    # Non-overlapping windows can run concurrently per TimescaleDB docs, but the
    # background policy_refresh_continuous_aggregate jobs running at the same time
    # will collide. Pause them first, then use buckets_per_batch to let TimescaleDB
    # handle internal batching — one call per view, no external window splitting needed.
    # window_days maps to buckets_per_batch: for hourly CAgg, 7 days = 168 hourly buckets.
    hourly_batches = window_days * 24
    daily_batches  = window_days

    job_ids = _cagg_refresh_job_ids(env, schema)
    _set_jobs_scheduled(env, schema, job_ids, scheduled=False)

    print(f"\n── CAgg refresh: buckets_per_batch={hourly_batches}h / {daily_batches}d, sequential per view ──", flush=True)

    failures: list[str] = []
    try:
        # hourly_usage first; daily_usage reads from hourly so it must come second.
        for view, bpb in (("hourly_usage", hourly_batches), ("daily_usage", daily_batches)):
            try:
                label, dur = refresh_view(env, schema, view, bpb)
                print(f"  ✓ {label} done in {dur:.1f}s", flush=True)
            except Exception as exc:
                failures.append(view)
                print(f"  ✗ {view} FAILED: {exc}", flush=True)
    finally:
        _set_jobs_scheduled(env, schema, job_ids, scheduled=True)

    return failures


# ── Columnstore conversion ─────────────────────────────────────────────────────

def fetch_uncompressed_chunks(env: dict[str, str], schema: str) -> list[str]:
    """Return all uncompressed chunks for meter_readings and its CAggs.

    CAgg materialized hypertables live in _timescaledb_internal, so we join
    timescaledb_information.continuous_aggregates to pick them up alongside
    the base hypertable chunks.
    """
    conn = connect(env, schema)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                -- Base hypertable
                SELECT format('%%I.%%I', chunk_schema, chunk_name)
                FROM timescaledb_information.chunks
                WHERE hypertable_schema = %s
                  AND hypertable_name   = 'meter_readings'
                  AND is_compressed     = false

                UNION ALL

                -- CAgg materialized chunks (stored in _timescaledb_internal)
                SELECT format('%%I.%%I', c.chunk_schema, c.chunk_name)
                FROM timescaledb_information.chunks c
                JOIN timescaledb_information.continuous_aggregates ca
                  ON  ca.materialization_hypertable_schema = c.hypertable_schema
                  AND ca.materialization_hypertable_name   = c.hypertable_name
                WHERE ca.view_schema  = %s
                  AND c.is_compressed = false

                ORDER BY 1
                """,
                (schema, schema),
            )
            chunks = [row[0] for row in cur.fetchall()]
    finally:
        conn.close()
    return chunks


def convert_chunk(env: dict[str, str], schema: str, chunk_path: str) -> tuple[str, float]:
    sql = f"CALL convert_to_columnstore('{chunk_path}');"
    print(f"  → {sql}", flush=True)
    t0 = time.perf_counter()
    conn = connect(env, schema)
    with conn.cursor() as cur:
        cur.execute("CALL convert_to_columnstore(%s)", (chunk_path,))
    conn.close()
    return chunk_path, time.perf_counter() - t0


def run_columnstore(env: dict[str, str], schema: str, workers: int) -> list[str]:
    chunks = fetch_uncompressed_chunks(env, schema)
    if not chunks:
        print("\n── Columnstore: all chunks already converted ──", flush=True)
        return []

    total = len(chunks)
    print(f"\n── Columnstore: {total} chunks to convert, {workers} workers ──", flush=True)

    completed = 0
    failures: list[str] = []
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(convert_chunk, env, schema, chunk): chunk for chunk in chunks}
        for fut in as_completed(futures):
            chunk_path = futures[fut]
            try:
                _, dur = fut.result()
                completed += 1
                elapsed = time.perf_counter() - t0
                rate = completed / elapsed if elapsed else 0
                eta = (total - completed - len(failures)) / rate if rate else 0
                print(
                    f"  ✓ [{completed}/{total}] {chunk_path} ({dur:.1f}s) | "
                    f"elapsed {elapsed:.0f}s | ETA ~{eta:.0f}s",
                    flush=True,
                )
            except Exception as exc:
                failures.append(chunk_path)
                print(f"  ✗ {chunk_path} FAILED: {exc}", flush=True)

    print(
        f"  Columnstore done in {time.perf_counter() - t0:.1f}s "
        f"({completed} converted, {len(failures)} failed)",
        flush=True,
    )
    return failures


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    args = parse_args()
    validate_schema(args.schema)
    env = load_env()

    all_failures: list[str] = []

    if not args.skip_cagg:
        all_failures += run_cagg_refresh(env, args.schema, args.workers, args.window_days)

    if not args.skip_compress:
        all_failures += run_columnstore(env, args.schema, args.workers)

    if all_failures:
        print(f"\n── {len(all_failures)} item(s) failed ──", flush=True)
        for item in all_failures:
            print(f"  ✗ {item}", flush=True)
        print("\nRe-run the script to retry — completed windows/chunks are idempotent.", flush=True)
        raise SystemExit(1)

    print("\nDone.", flush=True)


if __name__ == "__main__":
    main()
