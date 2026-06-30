#!/usr/bin/env bash
# Start Grafana locally for the AquaDuck demo.
# Provisions the TigerData datasource and dashboards from ./grafana/ automatically.
#
# Usage:
#   ./initialize_grafana.sh           # start (or resume a stopped container)
#   ./initialize_grafana.sh --reset   # wipe container + volume, then start fresh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER="aquaduck-grafana"
VOLUME="aquaduck-grafana-data"
IMAGE="grafana/grafana:11.1.0"
PORT="${GRAFANA_PORT:-3000}"

RESET=false
for arg in "$@"; do
  [[ "$arg" == "--reset" ]] && RESET=true
done

if [[ "$RESET" == true ]]; then
  echo "Removing existing container and volume..."
  docker rm -f "$CONTAINER" 2>/dev/null || true
  docker volume rm "$VOLUME" 2>/dev/null || true
fi

# If the container already exists (stopped or running), just start it.
if docker inspect "$CONTAINER" &>/dev/null; then
  docker start "$CONTAINER"
  echo "Grafana running → http://localhost:${PORT}  (admin / aquaduck)"
  exit 0
fi

docker volume create "$VOLUME" >/dev/null

docker run \
  --detach \
  --name "$CONTAINER" \
  --publish "${PORT}:3000" \
  --env-file "$SCRIPT_DIR/.env" \
  --env GF_SECURITY_ADMIN_USER=admin \
  --env GF_SECURITY_ADMIN_PASSWORD=aquaduck \
  --env GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH=/var/lib/grafana/dashboards/operational.json \
  --volume "${VOLUME}:/var/lib/grafana" \
  --volume "$SCRIPT_DIR/grafana/provisioning:/etc/grafana/provisioning:ro" \
  --volume "$SCRIPT_DIR/grafana/dashboards:/var/lib/grafana/dashboards:ro" \
  "$IMAGE" \
  >/dev/null

echo "Grafana started → http://localhost:${PORT}  (admin / aquaduck)"
