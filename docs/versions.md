# Pinned Versions Registry

> Every dependency version in this file is checked against its official registry at build time (latest stable only; no betas/RCs). Exact lockfiles (`uv.lock`, `pnpm-lock.yaml`) are committed alongside this log.

## Runtime Tools (Observed in Phase 1)

| Tool | Version | Source |
| --- | --- | --- |
| Git | `2.52.0.windows.1` | Local Windows host |
| Node.js | `v24.13.1` | Local Windows host |
| Docker | `29.4.3` (build `055a478`) | Local Windows host |

## Backend / Queue / Database (To be checked & pinned in Phase 2)

| Package / Image | Exact Version | Registry Checked On |
| --- | --- | --- |
| Python | TBD | Phase 2 |
| FastAPI / Pydantic / SQLAlchemy / asyncpg / uvicorn | TBD | Phase 2 |
| Celery / Redis client / redis server image | TBD | Phase 2 |
| Postgres / Supabase images & CLI | TBD | Phase 2 |

## Frontend / E2E (To be checked & pinned in Phase 3)

| Package | Exact Version | Registry Checked On |
| --- | --- | --- |
| Next.js / React / TypeScript / Tailwind / pnpm | TBD | Phase 3 |
| Playwright | TBD | Phase 3 |

## Observability / Scanners / Load Test / GitHub Actions (Phases 5–7)

| Component | Exact Version / Full SHA | Registry Checked On |
| --- | --- | --- |
| Prometheus / Grafana / Alertmanager / Loki / Alloy / Blackbox | TBD | Phase 5 |
| Gitleaks / pip-audit / Semgrep / Trivy | TBD | Phase 6 |
| GitHub Actions (40-char commit SHAs) | TBD | Phase 6 |
| k6 | TBD | Phase 7 |
