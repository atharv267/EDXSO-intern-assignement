COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
COMPOSE_OBS := docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env
IMAGE_TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo 0.1.0)

.PHONY: up up-obs down ps logs test test-api test-web scan-bundle smoke deploy rollback incident-start incident-stop

up:
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example — review placeholder values before production use.")
	IMAGE_TAG=$(IMAGE_TAG) $(COMPOSE) up -d --build
	./scripts/smoke.sh

up-obs:
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example — review placeholder values before production use.")
	IMAGE_TAG=$(IMAGE_TAG) $(COMPOSE_OBS) up -d --build
	./scripts/smoke.sh

incident-start:
	./scripts/reproduce_incident.sh start

incident-stop:
	./scripts/reproduce_incident.sh stop

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f --tail=100

test: test-api test-web

test-api:
	cd api && uv run pytest -v

test-web:
	cd web && pnpm run typecheck && pnpm run build && pnpm run scan:bundle

scan-bundle:
	cd web && pnpm run scan:bundle

smoke:
	./scripts/smoke.sh

deploy:
	./scripts/deploy.sh $(IMAGE_TAG)

rollback:
	./scripts/rollback.sh
