# Pinned Versions Registry

> Every dependency version in this file is checked against its official registry at build time (latest stable only; no betas/RCs). Exact lockfiles (`uv.lock`, `pnpm-lock.yaml`) are committed alongside this log.

## Runtime Tools

| Tool | Version | Source |
| --- | --- | --- |
| Git | `2.52.0.windows.1` | Local Windows host |
| Node.js | `v24.13.1` | Local Windows host |
| Python (API venv) | `3.11.4` | Local Windows host |
| Docker Engine / CLI | `29.4.3` (build `055a478`) | Local Windows host |
| Docker Compose | `v5.1.3` | Local Windows host |
| uv | `0.14.0` | PyPI JSON (`https://pypi.org/pypi/uv/json`) on `2026-12-29` |

## Backend / Queue / Database (Pinned in `api/pyproject.toml` + `api/uv.lock`, checked `2026-12-29`)

| Package | Exact Version | Registry |
| --- | --- | --- |
| `fastapi` | `0.170.1` | PyPI JSON |
| `pydantic` | `2.14.4` | PyPI JSON |
| `pydantic-settings` | `2.16.4` | PyPI JSON |
| `sqlalchemy` | `2.1.10` | PyPI JSON |
| `greenlet` | `3.5.6` | PyPI JSON |
| `asyncpg` | `0.32.0` | PyPI JSON |
| `psycopg` | `3.3.11` | PyPI JSON |
| `psycopg-binary` | `3.3.11` | PyPI JSON |
| `uvicorn` | `0.58.0` | PyPI JSON |
| `celery` | `5.7.0` | PyPI JSON |
| `redis` | `8.2.1` | PyPI JSON |
| `pyjwt` | `2.15.1` | PyPI JSON |
| `cryptography` | `51.0.1` | PyPI JSON |
| `httpx` | `0.29.0` | PyPI JSON |
| `python-multipart` | `0.0.37` | PyPI JSON |
| `prometheus-client` | `0.27.0` | PyPI JSON |
| `python-dotenv` | `1.2.5` | PyPI JSON |
| `alembic` | `1.20.1` | PyPI JSON |
| `pytest` (dev) | `9.2.0` | PyPI JSON |
| `pytest-asyncio` (dev) | `1.5.0` | PyPI JSON |
| `aiosqlite` (dev) | `0.22.1` | PyPI JSON |
| `ruff` (dev) | `0.17.8` | PyPI JSON |
| `pip-audit` (dev) | `2.10.1` | PyPI JSON |

## Frontend / E2E (Pinned in `web/package.json` + `web/pnpm-lock.yaml`, checked `2026-12-29`)

| Package | Exact Version | Registry |
| --- | --- | --- |
| `pnpm` | `12.31.0` | npm registry (`registry.npmjs.org`) |
| `next` | `16.5.3` | npm registry |
| `react` | `19.3.1` | npm registry |
| `react-dom` | `19.3.1` | npm registry |
| `typescript` | `7.1.2` | npm registry |
| `@tailwindcss/postcss` | `4.3.5` | npm registry |
| `tailwindcss` | `4.3.5` | npm registry |
| `@supabase/supabase-js` | `2.121.0` | npm registry |
| `lucide-react` | `1.96.0` | npm registry |
| `class-variance-authority` | `0.7.1` | npm registry |
| `clsx` | `2.1.1` | npm registry |
| `tailwind-merge` | `3.7.3` | npm registry |
| `@playwright/test` (dev) | `1.66.1` | npm registry |
| `@types/node` (dev) | `26.6.12` | npm registry |
| `@types/react` (dev) | `19.3.4` | npm registry |
| `@types/react-dom` (dev) | `19.3.0` | npm registry |

## Container Base Images (Pinned in Dockerfiles & Compose, checked `2026-12-29`)

| Image | Exact Tag | Registry |
| --- | --- | --- |
| `ghcr.io/astral-sh/uv` | `0.14.0` | GHCR (matches PyPI `uv==0.14.0`) |
| `python` | `3.12-slim-trixie` | Docker Hub API |
| `node` | `24.24-alpine3.25` | Docker Hub API |
| `postgres` | `17-alpine3.25` | Docker Hub API |
| `redis` | `7.2.17-alpine3.22` | Docker Hub API |
| `nginx` | `stable-alpine3.24-perl` | Docker Hub API |
| `prom/prometheus` | `v3.17.0` | Docker Hub API |
| `grafana/grafana` | `11.6.16` | Docker Hub API |
| `prom/alertmanager` | `v0.35.1` | Docker Hub API |
| `grafana/loki` | `3.6.24` | Docker Hub API |
| `grafana/alloy` | `v1.23.0` | Docker Hub API |
| `prom/blackbox-exporter` | `v0.30.0` | Docker Hub API |
| `mcr.microsoft.com/playwright` | `v1.66.1-noble` | MCR tags API |

## Observability / Scanners / Load Test / GitHub Actions (Phases 6–7)

| Component | Exact Version / Full SHA | Registry Checked On |
| --- | --- | --- |
| Prometheus / Grafana / Alertmanager / Loki / Alloy / Blackbox | TBD | Phase 5 |
| Gitleaks / Semgrep / Trivy | TBD | Phase 6 |
| GitHub Actions (40-char commit SHAs) | TBD | Phase 6 |
| k6 | TBD | Phase 7 |
