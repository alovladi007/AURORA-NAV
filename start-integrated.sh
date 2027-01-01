#!/usr/bin/env bash
# Run the local services defined in this checkout, with optional monitoring.
set -euo pipefail
cd "$(dirname "$0")"

compose=(docker compose -f docker-compose.yml)
case "${1:-}" in
  "") ;;
  --monitoring)
    : "${GRAFANA_ADMIN_PASSWORD:?Set a private GRAFANA_ADMIN_PASSWORD for monitoring}"
    compose+=(-f monitoring/docker-compose.monitoring.yml)
    ;;
  *) printf 'Usage: %s [--monitoring]\n' "$0" >&2; exit 2 ;;
esac
docker compose version >/dev/null
"${compose[@]}" config --quiet
"${compose[@]}" up -d --build --wait --wait-timeout 300
frontend=$("${compose[@]}" port frontend 3000)
api=$("${compose[@]}" port backend 8000)
printf 'Ocean workspace  http://localhost:%s/geoantilles\n' "${frontend##*:}"
printf 'API reference    http://localhost:%s/api/v1/docs\n' "${api##*:}"
printf 'Readiness        http://localhost:%s/ready\n' "${api##*:}"
