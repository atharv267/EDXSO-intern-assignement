#!/usr/bin/env bash
set -euo pipefail

HISTORY_FILE=".deploy_history"
COMPOSE="docker compose -f infra/docker-compose.yml --env-file .env"

if [ ! -f "${HISTORY_FILE}" ]; then
  echo "ERROR: No deployment history found (${HISTORY_FILE})."
  exit 1
fi

LINE_COUNT="$(wc -l < "${HISTORY_FILE}" | tr -d ' ')"
if [ "${LINE_COUNT}" -lt 2 ]; then
  echo "ERROR: Need at least two deployed tags in ${HISTORY_FILE} to roll back."
  exit 1
fi

CURRENT_TAG="$(tail -n 1 "${HISTORY_FILE}")"
TARGET_TAG="$(tail -n 2 "${HISTORY_FILE}" | head -n 1)"

echo "Rolling back from IMAGE_TAG=${CURRENT_TAG} -> IMAGE_TAG=${TARGET_TAG}"
IMAGE_TAG="${TARGET_TAG}" ${COMPOSE} up -d
./scripts/smoke.sh

echo "${TARGET_TAG}" >> "${HISTORY_FILE}"
echo "ROLLBACK SUCCEEDED: active IMAGE_TAG=${TARGET_TAG}"
