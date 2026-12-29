#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-start}"
BASE_CMD="docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env"

case "${ACTION}" in
  start)
    echo "Starting SAFE local incident simulation (frontend calls http://localhost:8000/api)..."
    ${BASE_CMD} -f infra/docker-compose.incident.yml up -d proxy
    echo "Incident injected. Wait ~2-4 minutes and watch:"
    echo "  - Canary metric:  curl http://127.0.0.1:9090/api/v1/query?query=edxso_synthetic_generate_success"
    echo "  - Alerts firing:  http://127.0.0.1:9090/alerts  and  http://127.0.0.1:9093"
    echo "  - Grafana board:  http://127.0.0.1:3001"
    echo "To restore normal proxy: ./scripts/reproduce_incident.sh stop"
    ;;
  stop)
    echo "Restoring clean same-origin proxy..."
    ${BASE_CMD} up -d proxy
    ./scripts/smoke.sh
    echo "Incident simulation stopped; canary should recover on next 60s run."
    ;;
  *)
    echo "Usage: $0 [start|stop]"
    exit 1
    ;;
esac
