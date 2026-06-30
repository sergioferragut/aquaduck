#!/usr/bin/env bash
# Run the AquaDuck live demo.
# Activates the project virtual environment and passes all arguments to run_demo.py.
#
# Usage:
#   ./run_demo.sh
#   ./run_demo.sh --schema demo_10k
#   ./run_demo.sh --schema demo_10k --skip-benchmark

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SCRIPT_DIR/.venv"

if [[ ! -f "$VENV/bin/python" ]]; then
  echo "Virtual environment not found. Run:" >&2
  echo "  uv venv --python 3.11 .venv && uv pip install -r requirements.txt --python .venv/bin/python" >&2
  exit 1
fi

source "$VENV/bin/activate"
exec python "$SCRIPT_DIR/scripts/run_demo.py" "$@"
