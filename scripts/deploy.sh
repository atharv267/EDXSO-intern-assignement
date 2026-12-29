#!/usr/bin/env bash
set -euo pipefail

TAG="${1:-$(git rev-parse --short HEAD 2>/dev/null || echo 0.1.0)}"
HISTORY_FILE=".deploy_history"
COMPOSE="docker compose -f infra/docker-compose.yml --env-file .env"

if [ ! -f .env ]; then
  echo "ERROR: .env is missing. Copy .env.example to .env and fill placeholders."
  exit 1
fi

PREV_TAG=""
if [ -f "${HISTORY_FILE}" ]; then
  PREV_TAG="$(tail -n 1 "${HISTORY_FILE}" || true)"
fi

echo "Deploying IMAGE_TAG=${TAG} (previous=${PREV_TAG:-none})"
IMAGE_TAG="${TAG}" ${COMPOSE} build api web
IMAGE_TAG="${TAG}" ${COMPOSE} up -d

if ./scripts/smoke.sh; then
  echo "${TAG}" >> "${HISTORY_FILE}"
  echo "DEPLOY SUCCEEDED: IMAGE_TAG=${TAG}"
else
  echo "ERROR: Smoke tests failed for IMAGE_TAG=${TAG}"
  if [ -n "${PREV_TAG}" ]; then
    echo "Attempting automatic rollback to IMAGE_TAG=${PREV_TAG}"
    IMAGE_TAG="${PREV_TAG}" ${COMPOSE} up -d
    ./scripts/smoke.sh
  fi
  exit 1
fi
