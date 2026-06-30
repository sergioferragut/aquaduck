#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SCRIPT_DIR/.venv"
ENV_FILE="$SCRIPT_DIR/.env"
DROP_SQL="$SCRIPT_DIR/sql/migrations/0000_drop_schema.sql"
CREATE_SQL="$SCRIPT_DIR/sql/migrations/0001_create_schema.sql"

SCHEMA=""
CREATE_ONLY=0
PASSTHROUGH=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --schema)      SCHEMA="$2"; shift 2 ;;
        --create-only) CREATE_ONLY=1; shift ;;
        *)             PASSTHROUGH+=("$1"); shift ;;
    esac
done

if [[ -z "$SCHEMA" ]]; then
    echo "Usage: $0 --schema <name> [--create-only] [initial_load.py options]" >&2
    echo "  e.g. $0 --schema demo_10k --meters 10000" >&2
    echo "  e.g. $0 --schema demo_10k --create-only" >&2
    exit 1
fi

if [[ ! -f "$VENV/bin/python" ]]; then
    echo "Virtual environment not found at $VENV" >&2
    echo "Run: uv venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
    exit 1
fi

set -a; source "$ENV_FILE"; set +a

CONN="postgres://${TIGERDATA_USER}:${TIGERDATA_PASSWORD}@${TIGERDATA_HOST}:${TIGERDATA_PORT}/${TIGERDATA_DB}?sslmode=require"

echo "==> Dropping schema objects in '${SCHEMA}'..."
# Policy removal errors are expected when schema is in a partial state — non-fatal
psql "$CONN" -v "schema=${SCHEMA}" -f "$DROP_SQL" || true

source "$VENV/bin/activate"

if [[ "$CREATE_ONLY" -eq 1 ]]; then
    echo "==> Creating schema '${SCHEMA}'..."
    psql "$CONN" -v "schema=${SCHEMA}" -v ON_ERROR_STOP=1 -f "$CREATE_SQL"
    echo "==> Validating schema '${SCHEMA}'..."
    exec python "$SCRIPT_DIR/scripts/validate_schema.py" --schema "$SCHEMA"
else
    echo "==> Rebuilding '${SCHEMA}'..."
    exec python "$SCRIPT_DIR/scripts/initial_load.py" \
        --schema "$SCHEMA" \
        ${PASSTHROUGH[@]+"${PASSTHROUGH[@]}"}
fi
