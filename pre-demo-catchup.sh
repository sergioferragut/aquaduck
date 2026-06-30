#!/usr/bin/env bash
# Bring all three demo schemas up to now and reload Grafana before a demo.
# Runs fill-gap incrementals in ascending order of scale, then restarts
# the Grafana container so dashboard JSON changes are picked up.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== AquaDuck pre-demo catchup ===" >&2
echo "" >&2

"${SCRIPT_DIR}/run_incremental.sh" --schema demo_1k   --workers 1 --fill-gap
"${SCRIPT_DIR}/run_incremental.sh" --schema demo_10k  --workers 4 --fill-gap
"${SCRIPT_DIR}/run_incremental.sh" --schema demo_100k --workers 8 --fill-gap

echo "" >&2
echo "Restarting Grafana..." >&2
docker restart aquaduck-grafana
echo "Grafana restarted." >&2

echo "" >&2
echo "=== Catchup complete. All schemas are current. ===" >&2
