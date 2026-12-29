#!/usr/bin/env bash
set -euo pipefail

LABEL="${1:-baseline}" # baseline | tuned
BASE_URL="${BASE_URL:-http://host.docker.internal:8080}"
LOAD_DURATION="${LOAD_DURATION:-60s}"
OUT_DIR="tests/load/results"

mkdir -p "${OUT_DIR}"

echo "Running k6 load test (${LABEL}) against LOCAL ORIGIN ${BASE_URL} (NOT through Cloudflare)"
docker run --rm -i \
  --add-host=host.docker.internal:host-gateway \
  -e BASE_URL="${BASE_URL}" \
  -e LOAD_DURATION="${LOAD_DURATION}" \
  -e TEST_TOKENS="${TEST_TOKENS:-}" \
  -v "$(pwd)/tests/load:/scripts:ro" \
  -v "$(pwd)/${OUT_DIR}:/results" \
  grafana/k6:2.4.0 run \
  --summary-export="/results/${LABEL}.json" \
  /scripts/generate.js

echo "Saved summary to ${OUT_DIR}/${LABEL}.json"
