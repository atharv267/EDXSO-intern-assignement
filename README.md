# EDXSO AI Video-Ad Generation Service (Fictional Demo)

> DevSecOps & Product Security Intern Assignment — synthetic data and simulated video generation (`30–90s` sleep, configurable failure rate) only. Free tiers and open-source tooling only.

## Quick Start (Fresh Clone)

### Prerequisites
- Docker Engine + Docker Compose v2/v5 (or v2+)
- Copy `.env.example` → `.env` and replace placeholder passwords/keys before live exposure (`make up` copies it automatically if missing)

### One-Command Start
```bash
# Linux / macOS / WSL
make up        # app stack (proxy on http://127.0.0.1:8080)
make up-obs    # app stack + Prometheus/Grafana/Alertmanager/Loki/Alloy/Blackbox/Canary

# Windows PowerShell
.\scripts\dev.ps1 up
```

### Key Local Endpoints (Bound to `127.0.0.1` Only)
- Studio (same-origin `/` and `/api/*`): `http://127.0.0.1:8080`
- Grafana dashboard (`admin` / `.env` password): `http://127.0.0.1:3001`
- Prometheus & alerts: `http://127.0.0.1:9090/alerts`
- Alertmanager: `http://127.0.0.1:9093`

### Deploy, Smoke Test & Rollback
```bash
# Versioned deploy (builds api + web tagged with IMAGE_TAG, runs smoke tests, auto-rolls back on failure)
./scripts/deploy.sh v0.2.0           # Windows: .\scripts\deploy.ps1 -Tag v0.2.0

# Run smoke tests standalone
./scripts/smoke.sh                   # Windows: .\scripts\smoke.ps1

# One-command rollback to previous tag in .deploy_history
./scripts/rollback.sh                # Windows: .\scripts\rollback.ps1
```

### Safe Fictional Incident Reproduction
```bash
./scripts/reproduce_incident.sh start   # injects localhost:8000/api via Nginx overlay (no app code change)
./scripts/reproduce_incident.sh stop    # restores clean same-origin proxy
```

### Run Tests & Scans Locally
```bash
# API unit, idempotency, concurrency, outbox, reconciler, auth & isolation tests
cd api && uv run pytest -v && uv run ruff check app tests --ignore E501 && uv run pip-audit

# Web typecheck, production build, bundle leak scan (blocks localhost/secrets/source maps), pnpm audit
cd web && pnpm run typecheck && pnpm run build && pnpm run scan:bundle && pnpm audit

# Controlled scraping test against our own fictional /api/demo/catalog
api/.venv/bin/python tests/security/scrape_demo.py
```

## Architecture Summary
- **Web (`web/`):** Next.js App Router, React, TypeScript strict, Tailwind, relative `/api/*` only, `productionBrowserSourceMaps: false`, `fetch()`-based SSE with polling fallback (keeps JWTs out of URLs).
- **Proxy (`infra/proxy/`):** Same-origin Nginx routing `/` → `web:3000` and `/api/*` → `api:8000`, blocking `/metrics` publicly (`403`).
- **API & Worker (`api/`):** FastAPI, Pydantic, SQLAlchemy async, Celery + Redis + Beat, transactional `job_outbox`, append-only `credit_ledger`, atomic conditional SQL credit reservation, magic-byte upload sniffing, Redis sliding-window rate limits, server-only prompt & pricing modules.
- **Data & Auth (`supabase/`):** Postgres migrations, default-deny `FORCE ROW LEVEL SECURITY`, zero client write grants, private Storage buckets (`job-assets`, `job-outputs`) with short-lived signed URLs.
- **Observability (`infra/observability/`):** Prometheus, Alertmanager, Grafana, Loki, Alloy, Blackbox, local alert sink, and a 60s Playwright synthetic canary detecting the `localhost:8000` outage within 5 minutes.
- **CI/CD (`.github/`):** SHA-pinned Actions, least-privilege `permissions`, Gitleaks, `pip-audit`, `pnpm audit`, Semgrep, Trivy, Dependabot, `localhost` bundle gate, and manual approval deploy environment.

## Environment Variables
All variables are documented with placeholders in [.env.example](.env.example). Only `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `NEXT_PUBLIC_TURNSTILE_SITE_KEY` reach the browser bundle; all secrets remain strictly server-side.

## Measured Lighthouse Scores (`/` Studio, `2026-12-29`)
| Preset | Performance | Accessibility | Best Practices | SEO | CLS | LCP | FCP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Mobile | `95` | `96` | `96` | `100` | `0.06` | `2.8 s` | `0.8 s` |
| Desktop | `100` | `96` | `96` | `100` | `0.014` | `0.6 s` | `0.2 s` |

## Deliverables Index
- Full project guide (everything built, used, local run, GitHub upload): [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)
- System architecture: [docs/architecture.mmd](docs/architecture.mmd) (PNG: [docs/architecture.png](docs/architecture.png))
- Trust boundaries: [docs/trust-boundaries.mmd](docs/trust-boundaries.mmd) (PNG: [docs/trust-boundaries.png](docs/trust-boundaries.png))
- Attack surface & threat model: [docs/attack-surface.md](docs/attack-surface.md), [docs/threat-model.md](docs/threat-model.md)
- Incident postmortem (2–4p): [docs/postmortem.md](docs/postmortem.md)
- Incident response runbook: [docs/incident-runbook.md](docs/incident-runbook.md)
- Security methodology & AI browser agent answer: [docs/security-methodology.md](docs/security-methodology.md)
- Security findings & risk heatmap: [security/findings.md](security/findings.md), [security/risk-heatmap.mmd](security/risk-heatmap.mmd)
- Load test report: [docs/load-test-report.md](docs/load-test-report.md)
- Pinned versions & honest limitations: [docs/versions.md](docs/versions.md), [docs/limitations.md](docs/limitations.md)
- Screenshot/recording checklist: [docs/evidence/checklist.md](docs/evidence/checklist.md)
- AI disclosure: [AI_USAGE.md](AI_USAGE.md)
