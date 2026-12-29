#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:8080}"
MAX_WAIT="${SMOKE_MAX_WAIT_SECONDS:-60}"

echo "Running smoke tests against ${BASE_URL}"

deadline=$(( $(date +%s) + MAX_WAIT ))
until curl -fsS "${BASE_URL}/api/health/live" >/dev/null 2>&1; do
  if [ "$(date +%s)" -ge "${deadline}" ]; then
    echo "FAIL: /api/health/live did not become ready within ${MAX_WAIT}s"
    exit 1
  fi
  sleep 2
done
echo "PASS: GET /api/health/live"

curl -fsS "${BASE_URL}/api/health/ready" | grep -Eq '"db"[[:space:]]*:[[:space:]]*"up"'
echo "PASS: GET /api/health/ready (db=up)"

curl -fsS "${BASE_URL}/" | grep -q "Generate Video Ad"
echo "PASS: GET / renders Studio UI"

curl -fsS "${BASE_URL}/login" | grep -q "Sign in"
echo "PASS: GET /login renders auth page"

curl -fsS "${BASE_URL}/api/demo/catalog" | grep -q "fictional-solar-lamp"
echo "PASS: GET /api/demo/catalog returns seeded fictional records"

metrics_code="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}/metrics")"
if [ "${metrics_code}" != "403" ]; then
  echo "FAIL: expected /metrics to be blocked with 403 at proxy, got ${metrics_code}"
  exit 1
fi
echo "PASS: GET /metrics blocked at proxy (403)"

headers="$(curl -fsSI "${BASE_URL}/api/health/live")"
echo "${headers}" | grep -qi "x-content-type-options: nosniff"
echo "${headers}" | grep -qi "x-frame-options: DENY"
echo "PASS: security headers present"

echo "ALL SMOKE TESTS PASSED"
