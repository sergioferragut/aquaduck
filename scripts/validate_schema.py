#!/usr/bin/env python3
"""
Validate that the AquaDuck schema objects are present and correctly configured.

Usage:
    python scripts/validate_schema.py --schema demo_10k
"""
import argparse
import os
import sys

import psycopg2
from dotenv import load_dotenv

GREEN = "\033[92m"
RED   = "\033[91m"
DIM   = "\033[2m"
BOLD  = "\033[1m"
RESET = "\033[0m"


def _check(conn, label: str, query: str, params: tuple = ()) -> bool:
    with conn.cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        ok = bool(row and row[0])
    mark = f"{GREEN}✓{RESET}" if ok else f"{RED}✗{RESET}"
    print(f"  {mark}  {label}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True)
    args = parser.parse_args()

    load_dotenv()
    conn = psycopg2.connect(
        host=os.environ["TIGERDATA_HOST"],
        port=os.environ["TIGERDATA_PORT"],
        dbname=os.environ["TIGERDATA_DB"],
        user=os.environ["TIGERDATA_USER"],
        password=os.environ["TIGERDATA_PASSWORD"],
        sslmode="require",
        options=f"-c search_path={args.schema},public",
    )

    schema = args.schema
    passed = 0
    total = 0

    def chk(label: str, query: str, params: tuple = ()) -> bool:
        nonlocal passed, total
        total += 1
        ok = _check(conn, label, query, params)
        if ok:
            passed += 1
        return ok

    print(f"\n{BOLD}Schema validation: {schema}{RESET}\n")

    print(f"{DIM}── Tables ──────────────────────────────────────────────────────{RESET}")
    chk("meters table", "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = 'meters')", (schema,))
    chk("meter_readings table", "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = 'meter_readings')", (schema,))

    print(f"\n{DIM}── Hypertable ──────────────────────────────────────────────────{RESET}")
    chk("meter_readings is a hypertable", """
        SELECT EXISTS (
            SELECT 1 FROM timescaledb_information.hypertables
            WHERE hypertable_schema = %s AND hypertable_name = 'meter_readings'
        )
    """, (schema,))
    chk("meter_readings chunk interval = 1 day", """
        SELECT EXISTS (
            SELECT 1 FROM timescaledb_information.dimensions
            WHERE hypertable_schema = %s
              AND hypertable_name   = 'meter_readings'
              AND time_interval     = INTERVAL '1 day'
        )
    """, (schema,))
    chk("meter_readings columnstore segmentby = meter_id", """
        SELECT EXISTS (
            SELECT 1 FROM timescaledb_information.compression_settings
            WHERE hypertable_schema       = %s
              AND hypertable_name         = 'meter_readings'
              AND attname                 = 'meter_id'
              AND segmentby_column_index  IS NOT NULL
        )
    """, (schema,))

    print(f"\n{DIM}── Continuous aggregates ───────────────────────────────────────{RESET}")
    for view in ("hourly_usage", "daily_usage"):
        chk(f"{view} exists", """
            SELECT EXISTS (
                SELECT 1 FROM timescaledb_information.continuous_aggregates
                WHERE view_schema = %s AND view_name = %s
            )
        """, (schema, view))

    print(f"\n{DIM}── Columnstore on CAggs ────────────────────────────────────────{RESET}")
    for view, col in (("hourly_usage", "meter_id"), ("daily_usage", "meter_id")):
        chk(f"{view} columnstore segmentby = {col}", """
            SELECT EXISTS (
                SELECT 1
                FROM timescaledb_information.compression_settings cs
                JOIN timescaledb_information.continuous_aggregates ca
                  ON cs.hypertable_schema = ca.materialization_hypertable_schema
                 AND cs.hypertable_name   = ca.materialization_hypertable_name
                WHERE ca.view_schema           = %s
                  AND ca.view_name             = %s
                  AND cs.attname               = %s
                  AND cs.segmentby_column_index IS NOT NULL
            )
        """, (schema, view, col))

    print(f"\n{DIM}── Indexes ─────────────────────────────────────────────────────{RESET}")
    for idx in ("idx_meter_readings_meter_ts_desc", "idx_meters_city"):
        chk(f"{idx}", """
            SELECT EXISTS (
                SELECT 1 FROM pg_indexes
                WHERE schemaname = %s AND indexname = %s
            )
        """, (schema, idx))

    print(f"\n{DIM}── Background policies ─────────────────────────────────────────{RESET}")
    # timescaledb_information.jobs exposes view_schema/view_name for CAG jobs
    chk("columnstore policy on meter_readings", """
        SELECT EXISTS (
            SELECT 1 FROM timescaledb_information.jobs
            WHERE hypertable_schema = %s
              AND hypertable_name   = 'meter_readings'
              AND proc_name         = 'policy_compression'
        )
    """, (schema,))
    for view in ("hourly_usage", "daily_usage"):
        chk(f"refresh policy on {view}", """
            SELECT EXISTS (
                SELECT 1 FROM timescaledb_information.jobs
                WHERE hypertable_schema = %s
                  AND hypertable_name   = %s
                  AND proc_name         = 'policy_refresh_continuous_aggregate'
            )
        """, (schema, view))
        chk(f"columnstore policy on {view}", """
            SELECT EXISTS (
                SELECT 1 FROM timescaledb_information.jobs
                WHERE hypertable_schema = %s
                  AND hypertable_name   = %s
                  AND proc_name         = 'policy_compression'
            )
        """, (schema, view))

    conn.close()

    label = f"{GREEN}passed{RESET}" if passed == total else f"{RED}FAILED{RESET}"
    print(f"\n{BOLD}{passed}/{total} checks {label}{RESET}\n")
    if passed < total:
        sys.exit(1)


if __name__ == "__main__":
    main()
