#!/usr/bin/env bash
# Run an incremental meter-readings load for a demo schema.
#
# Usage:
#   ./run_incremental.sh --schema demo_10k                # 1 hour (default)
#   ./run_incremental.sh --schema demo_10k --hours 3      # exactly 3 hours
#   ./run_incremental.sh --schema demo_10k --fill-gap     # backfill to now
#   ./run_incremental.sh --schema demo_100k --fill-gap --workers 8

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${SCRIPT_DIR}/.venv/bin/activate"

SCHEMA=""
HOURS=""
FILL_GAP=false
WORKERS=4

# ── argument parsing ──────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --schema)   SCHEMA="$2";  shift 2 ;;
    --hours)    HOURS="$2";   shift 2 ;;
    --fill-gap) FILL_GAP=true; shift  ;;
    --workers)  WORKERS="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$SCHEMA" ]]; then
  echo "Usage: $0 --schema <demo_1k|demo_10k|demo_100k> [--hours N | --fill-gap] [--workers N]" >&2
  exit 1
fi

if [[ -n "$HOURS" && "$FILL_GAP" == true ]]; then
  echo "Error: --hours and --fill-gap are mutually exclusive." >&2
  exit 1
fi

# ── meter count by schema ─────────────────────────────────────────────────────
case "$SCHEMA" in
  demo_1k)   METERS=1000   ;;
  demo_10k)  METERS=10000  ;;
  demo_100k) METERS=100000 ;;
  *)
    echo "Unknown schema: $SCHEMA (expected demo_1k, demo_10k, demo_100k)" >&2
    exit 1
    ;;
esac

# ── build python args ─────────────────────────────────────────────────────────
SPAN_ARGS=()
if [[ "$FILL_GAP" == true ]]; then
  SPAN_ARGS=(--fill-gap)
elif [[ -n "$HOURS" ]]; then
  SPAN_ARGS=(--hours "$HOURS")
fi

# ── run ───────────────────────────────────────────────────────────────────────
source "$VENV"

echo "Schema: $SCHEMA  |  Meters: $METERS  |  Workers: $WORKERS" >&2
[[ "$FILL_GAP" == true ]] && echo "Mode: fill-gap to now" >&2 || echo "Mode: ${HOURS:-1} hour(s)" >&2
echo "" >&2

python3 "${SCRIPT_DIR}/scripts/benchmark_ingest.py" \
  --mode incremental \
  --schema  "$SCHEMA"  \
  --meters  "$METERS"  \
  --rate    5          \
  --workers "$WORKERS" \
  ${SPAN_ARGS[@]+"${SPAN_ARGS[@]}"}
