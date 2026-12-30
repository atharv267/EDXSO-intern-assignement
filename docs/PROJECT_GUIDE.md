# Complete Project Guide — EDXSO AI Video-Ad Studio

> Everything built, used, tested, fixed, and verified in this repository — plus step-by-step instructions for running it on your own machine and pushing it safely to GitHub.
>
> All users, catalog items, and generated video outputs are **synthetic and fictional**. Video generation is simulated (`30–90s` sleep with configurable failure rate). Only free tiers and open-source tools are used.

---

## 1. What This Project Is

This repository implements a small, production-hardened **AI video-ad generation studio** built for the **EDXSO DevSecOps & Product Security Intern Assignment**:

1. A user signs in, uploads a product image (PNG/JPEG/WebP, max `5 MiB`) and description, and clicks **Generate Video**.
2. `POST /api/generate` validates input, reserves credits, creates a job, and writes an outbox record inside **one atomic database transaction**, then returns `202 Accepted` immediately with a `job_id`.
3. A separate **Celery worker** processes the job asynchronously (simulated `30–90s` render, configurable failure rate), uploads a placeholder MP4 to private storage, and captures credits only on success (or releases them on failure).
4. A **Celery Beat** scheduler dispatches pending outbox rows to Redis (so committed jobs survive Redis outages) and reconciles stuck/abandoned jobs automatically.
5. The **Next.js web UI** streams live progress over `fetch()`-based SSE (falling back automatically to polling) and plays the completed video via a short-lived signed URL.
6. The system directly solves and reproduces the assignment's **fictional Friday outage** (where a manual frontend deploy called `http://localhost:8000/api`, server error-rate alerts stayed green, and 312 generations failed with credits still deducted):
   - Same-origin `/api/*` routing behind Nginx (no backend host baked into browser code).
   - Build-time and CI bundle scan (`scan-bundle.mjs`) that **fails** on `localhost`, `127.0.0.1`, secrets, prompt templates, or source maps.
   - A 60-second **Playwright synthetic canary** that checks the live frontend and fires `SyntheticGenerateFailed` within ~3 minutes even when server 5xx alerts stay silent.
   - Safe local incident reproduction overlay so you can trigger and resolve the alert on demand.
   - Full blameless postmortem with an idempotent SQL refund procedure for the 312 failed jobs.

---

## 2. Everything That Was Built (Complete Map)

### Top-Level Files
| File | Purpose |
| --- | --- |
| `README.md` | Quick-start guide, local endpoints, measured Lighthouse table, and deliverables index |
| `Makefile` | Linux/macOS/WSL single-command runner (`up`, `up-obs`, `deploy`, `rollback`, `smoke`, `test`, `incident-start`, `incident-stop`) |
| `.env.example` | Safe placeholder-only template for all environment variables (committed) |
| `.gitignore` | Blocks `.env`, keys (`*.pem`, `*.key`), `.deploy_history`, `.venv/`, `node_modules/`, `.next/`, logs, caches |
| `.gitleaks.toml` | Extends default Gitleaks rules with one narrow allowlist for synthetic `"Idempotency-Key": "idem-*"` test fixtures in `api/tests/` (`F-011`) |
| `AI_USAGE.md` | Accurate disclosure log of AI assistance per phase; **verification column left blank for you to complete** |

### Database & Auth (`supabase/`)
| File | Purpose |
| --- | --- |
| `supabase/config.toml` | Supabase CLI local project configuration (Postgres 17, Auth, Storage `5 MiB` cap) |
| `supabase/migrations/202612290001_initial_schema.sql` | Tables (`profiles`, `credit_accounts`, `jobs`, `credit_ledger`, `job_outbox`, `audit_events`, `demo_catalog`), `CHECK (balance >= 0)`, strict job state transition trigger (`queued -> running -> succeeded \| failed \| abandoned`), append-only triggers on `credit_ledger` and `audit_events`, partial unique index preventing double `reserve`/`capture`/`release`/`refund` per job |
| `supabase/migrations/202612290002_rls_and_storage.sql` | `FORCE ROW LEVEL SECURITY` default-deny on every table, zero write grants for `anon`/`authenticated`, `is_admin()` helper reading `profiles` (never JWT metadata), private `job-assets` and `job-outputs` Storage buckets with client access denied |
| `supabase/seed.sql` | 12 strictly fictional demo catalog items for the controlled scraping test |

### Backend API, Workers & Tests (`api/`)
| Path | Purpose |
| --- | --- |
| `api/Dockerfile` | Multi-stage non-root (`appuser`, UID `10001`) image using `python:3.12-slim-trixie` + `uv:0.14.0`, healthcheck, reused for `api`, `worker`, and `beat` |
| `api/pyproject.toml` & `api/uv.lock` | Exact pinned Python dependencies (`==`) and committed lockfile (includes explicit `packaging==26.4` fix for `--no-dev`) |
| `api/app/config.py` | Typed `pydantic-settings` config separating public config from server-only secrets |
| `api/app/logging.py` | Structured JSON logging propagating `request_id`, `job_id`, `user_id` with automatic redaction of tokens, passwords, emails, secrets, cookies, and DSNs |
| `api/app/metrics.py` | Prometheus counters/gauges/histograms (request rate, errors, p50/p95/p99 latency, queue length, oldest job age, outbox pending count, worker health, outstanding credit reservations, 401/403 failures, rate-limit hits, admin actions) |
| `api/app/db/base.py`, `models.py` | Async SQLAlchemy engine for FastAPI + sync session helper for Celery; portable ORM models matching the SQL migrations |
| `api/app/domain/prompts.py` | **Server-only** proprietary ad prompt template (`INTERNAL_PROMPT_V1`) — never logged or sent to clients |
| `api/app/domain/pricing.py` | **Server-only** credit pricing logic — clients never control job cost |
| `api/app/domain/state_machine.py` | Enforces legal job transitions matching the Postgres trigger |
| `api/app/domain/storage.py` | Private `SupabaseStorageClient` (service-role signed URLs) + `LocalStorageClient` (HMAC-signed expiring links for local/offline runs) |
| `api/app/domain/jobs.py` | Atomic conditional SQL credit debit (`WHERE balance >= cost`), `Idempotency-Key` dedup, outbox insert, capture/release, and reconciler sweep |
| `api/app/security/auth.py` | Server-side Supabase JWT verification (`HS256`, `exp`/`aud`/`sub`), role read strictly from `profiles` table, `get_current_user` & `require_admin` |
| `api/app/security/uploads.py` | Magic-byte image sniffing (PNG/JPEG/WebP only), `5 MiB` cap (`HTTP_413_CONTENT_TOO_LARGE`), UUID object keys |
| `api/app/security/rate_limit.py` | Redis sliding-window rate limiter (per-user & per-IP) with safe in-memory fallback for tests/brief Redis outages |
| `api/app/security/turnstile.py` | Server-side Cloudflare Turnstile verification (fail-closed when `TURNSTILE_ENABLED=true`) |
| `api/app/security/headers.py` | Middleware adding `X-Request-ID`, security headers, `Cache-Control: no-store`, latency/request metrics |
| `api/app/routes/*.py` | `health.py`, `me.py`, `generate.py`, `jobs.py` (incl. SSE `/events` & signed local file route), `credits.py`, `demo.py`, `admin.py` |
| `api/app/workers/celery_app.py` | Celery config: `acks_late=True`, `reject_on_worker_lost=True`, prefetch `1`, soft/hard time limits, Beat schedule |
| `api/app/workers/heartbeat.py` | Worker heartbeat read/write in Redis with TTL |
| `api/app/workers/outbox.py` | Polls `job_outbox` and dispatches to Celery with exponential backoff if Redis is down |
| `api/app/workers/tasks.py` | `generate_video_task`: heartbeat updates, bounded exponential backoff + jitter on transient errors only, 30–90s simulated sleep |
| `api/app/workers/reconciler.py` | Scheduled reconciler closing stale/dead-worker jobs as `abandoned`, releasing credits once, logging to `audit_events` |
| `api/tests/` | `conftest.py`, `supabase_compat.sql` (vanilla Postgres shim), `test_jobs_credits.py`, `test_security_and_isolation.py`, `test_rls_postgres.py` (live Postgres 17 RLS + triggers + unique index tests) |

### Frontend Web UI (`web/`)
| Path | Purpose |
| --- | --- |
| `web/Dockerfile` | Multi-stage non-root (`nextjs`, UID `10001`) `node:24.24-alpine3.25` image; runs `typecheck`, `build`, and `scan:bundle` at build time; hardened with `apk upgrade --no-cache` and unused `npm`/`npx`/`corepack` deleted (`25 HIGH` → `0`) |
| `web/package.json` & `web/pnpm-lock.yaml` | Exact pinned packages and committed pnpm lockfile |
| `web/next.config.ts` | `productionBrowserSourceMaps: false`, `poweredByHeader: false`, strict CSP & security headers, optional server-only `INTERNAL_API_ORIGIN` rewrite, Linux-safe `NEXT_STANDALONE=1` toggle |
| `web/src/lib/api-client.ts` | Relative `/api` paths only, `X-Request-ID` propagation, safe error extraction |
| `web/src/lib/supabase.ts` | Client-safe Supabase helper using `NEXT_PUBLIC_*` only (gracefully warns when unconfigured) |
| `web/src/lib/use-job-stream.ts` | `fetch()`-based SSE stream (keeps JWT out of URL query strings!) with automatic polling fallback |
| `web/src/app/page.tsx` | Studio: SSR-rendered heading, upload form, stable `Idempotency-Key`, immediate submit spinner, skeletons, recent jobs |
| `web/src/app/login/page.tsx` | Supabase Auth sign-in/sign-up with synthetic-data warning |
| `web/src/app/jobs/[id]/page.tsx` | Live job progress tracker + signed-URL video player |
| `web/src/app/credits/page.tsx` | Available/reserved balance + append-only ledger table |
| `web/src/app/demo/page.tsx` | Fictional demo catalog (target for controlled scraping test) |
| `web/src/app/admin/page.tsx` | Admin-only audit events table + dry-run/live manual reconciliation |
| `web/src/components/` | `app-header.tsx`, `auth-provider.tsx`, and minimal shadcn/ui primitives (`button`, `input`, `badge`, `card`, `skeleton`) |
| `web/scripts/scan-bundle.mjs` | CI/build leak gate: zero tolerance for `localhost`/`127.0.0.1`/secrets/prompts in `src/`; blocks `localhost:<port>`, `localhost:8000`, secrets, prompts, and `.map` files in `.next/static` (documents narrow `@supabase/auth-js` `http://localhost:9999` constant) |
| `web/playwright.config.ts`, `web/e2e/smoke.spec.ts` | Desktop Chrome + Mobile Pixel 5 Playwright smoke tests |

### Infrastructure, Proxy, Edge & Observability (`infra/`)
| Path | Purpose |
| --- | --- |
| `infra/docker-compose.yml` | Core 8-service stack (`postgres`, `db-init`, `redis`, `api`, `worker`, `beat`, `web`, `proxy`) with segmented networks (`frontend` + `internal: true` `backend`), healthchecks, CPU/memory limits, `no-new-privileges`, `cap_drop: [ALL]` |
| `infra/docker-compose.observability.yml` | 8-service observability overlay (`prometheus`, `alertmanager`, `alert-sink`, `grafana`, `loki`, `alloy`, `blackbox`, `canary`), UIs bound to `127.0.0.1` only (`:9090`, `:9093`, `:3001`) |
| `infra/docker-compose.incident.yml` | Safe local incident overlay swapping only Nginx config |
| `infra/proxy/nginx.conf` | Same-origin non-root (`101:101`) Nginx proxy: `/` → `web:3000`, `/api/*` → `api:8000`, SSE unbuffered, `/metrics` blocked (`403`), dynamic Docker DNS (`resolver 127.0.0.11 valid=5s`), `proxy_hide_header` deduplication |
| `infra/proxy/nginx.incident.conf` | Local demo overlay injecting `fetch("http://localhost:8000/api/generate")` via `sub_filter` without altering app source |
| `infra/cloudflare/cloudflared.yml.example` | Cloudflare Tunnel template routing only `proxy:8080` and returning `404` for everything else |
| `infra/cloudflare/cloudflare-free-plan.md` | Verified Free-plan limits (5 custom rules, 1 IP-only 10s rate rule, global Bot Fight Mode, Turnstile limits) and what the edge cannot stop |
| `infra/observability/prometheus/` | `prometheus.yml`, `alerts.yml` (5 operational alerts), `security_alerts.yml` (3 security alerts) — every alert links to a matching `docs/incident-runbook.md` anchor |
| `infra/observability/alertmanager/alertmanager.yml` | Alert routing to local JSON webhook receiver (`alert-sink`) |
| `infra/observability/grafana/provisioning/` | Explicit `uid: Prometheus`/`uid: Loki` datasources + 11-panel overview dashboard (`edxso-overview.json`) |
| `infra/observability/loki/loki-config.yml` | 7-day TSDB local log store |
| `infra/observability/alloy/config.alloy` | Docker container log discovery, JSON field parsing, shipping to Loki |
| `infra/observability/blackbox/blackbox.yml` | HTTP 2xx probes for `/`, `/login`, `/api/health/live` |
| `infra/observability/alert-sink/sink.py` | Zero-dependency local webhook receiver printing firing alerts as JSON |
| `infra/observability/canary/` | 60s Playwright synthetic canary (`mcr.microsoft.com/playwright:v1.66.1-noble`) detecting `localhost:8000` calls and asserting `202` on `/api/generate` |

### Scripts, CI/CD, Tests & Security
| Path | Purpose |
| --- | --- |
| `scripts/dev.ps1` | Windows PowerShell parity for `Makefile` (`up`, `down`, `ps`, `logs`, `test`, `smoke`, `deploy`, `rollback`, `config`) |
| `scripts/deploy.sh` & `deploy.ps1` | Versioned image build/deploy, runs smoke tests, appends `.deploy_history`, auto-rolls back on failed smoke |
| `scripts/rollback.sh` & `rollback.ps1` | One-command rollback to previous tag in `.deploy_history` + smoke verification |
| `scripts/smoke.sh` & `smoke.ps1` | Checks `/api/health/live`, `/api/health/ready`, `/`, `/login`, `/api/demo/catalog`, `/metrics` `403`, and security headers |
| `scripts/reproduce_incident.sh` & `reproduce_incident.ps1` | Safe `start`/`stop` toggle for the fictional `localhost:8000` incident overlay |
| `.github/workflows/ci.yml` | Least-privilege CI with every Action pinned to a **40-char commit SHA**: Gitleaks, `ruff`, `pytest` + live Postgres 17 RLS, `pip-audit --strict`, `pnpm audit --audit-level=high`, `scan:bundle`, Semgrep `1.190.0`, Trivy |
| `.github/workflows/deploy.yml` | Manual-approval production deploy gate via GitHub Environment `production` |
| `.github/dependabot.yml` | Weekly updates for `uv`, `npm`, `docker`, and `github-actions` |
| `tests/security/scrape_demo.py` | Controlled scraping before/after test strictly against our own `/api/demo/catalog` |
| `tests/load/` | `generate.js` (50-VU k6 script), `run.sh`/`.ps1`, `docker-compose.tuned.yml`, real `results/baseline.json` & `results/tuned.json` |
| `security/findings.md` | Full register of real findings `F-001`–`F-012` with before/after evidence |
| `security/risk-heatmap.mmd` & `.png` | Visual risk assessment connecting assets, threats, controls, and evidence |

### Documentation & Captured Visual Evidence (`docs/`)
| Path | Purpose |
| --- | --- |
| `docs/architecture.mmd` & `.png` | Full system architecture diagram (`3654×1434` PNG) |
| `docs/trust-boundaries.mmd` & `.png` | Security trust-boundary diagram `TB1`–`TB6` (`1434×1724` PNG) |
| `docs/attack-surface.md` | Domains, routes, APIs, roles, stores, third-party integrations, and server-only IP |
| `docs/threat-model.md` | STRIDE threat matrix (`T1`–`T12`), edge vs. origin split, residual risks |
| `docs/postmortem.md` | Blameless 2–4p postmortem with exact IST timeline (`10:05`–`14:10`), 7 actions, and idempotent SQL refund plan for **312 failed jobs** |
| `docs/incident-runbook.md` | 6-step response playbook + anchor sections for all 8 alerts |
| `docs/security-methodology.md` | Layered testing methodology, CI block-vs-warn matrix, and **answer to the PDF p.5 AI browser agent question** |
| `docs/load-test-report.md` | Measured hardware specs, k6 50-VU baseline vs. tuned report, honest catalog-fallback disclosure |
| `docs/versions.md` | Complete registry-checked version log (checked `2026-12-29`) |
| `docs/limitations.md` | Honest environment constraints, Cloudflare Free limits, simulation scope, and exact test statuses |
| `docs/evidence/checklist.md` | Submission evidence checklist tracking what is captured vs. optional |
| `docs/evidence/02-compose-ps.txt` | Real 15-container `docker compose ps` snapshot |
| `docs/evidence/03-studio-desktop.png` | Live Studio desktop screenshot |
| `docs/evidence/03-demo-catalog.png` | Live Demo Catalog screenshot (seeded from Postgres 17) |
| `docs/evidence/03-studio-mobile.png` | Live Studio mobile screenshot (`390×844`) |
| `docs/evidence/05-grafana-dashboard.png` | Live Grafana overview dashboard with real Prometheus & Loki data |
| `docs/evidence/06-alert-firing-prometheus.png` | Live Prometheus showing `SyntheticGenerateFailed` **`FIRING`** while `ApiHighErrorRate` stays **`INACTIVE`** |
| `docs/evidence/06-alertmanager.png` | Live Alertmanager active critical alert view |

---

## 3. Everything Used (Pinned Versions Checked `2026-12-29`)

### Host Environment Measured
- **CPU:** AMD Ryzen 7 6800HS with Radeon Graphics (8 cores / 16 logical processors)
- **RAM:** 15.24 GB
- **OS:** Microsoft Windows 11 Home Single Language (`10.0.26300`)
- **Host Tools:** Git `2.52.0.windows.1`, Node.js `v24.13.1`, Python `3.11.4`, Docker Engine `29.4.3`, Docker Compose `v5.1.3`, `uv 0.14.0`, `pnpm 12.31.0`

### Backend Python Packages (`api/pyproject.toml` + `api/uv.lock`)
- **Runtime:** `fastapi==0.170.1`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `sqlalchemy==2.1.10`, `greenlet==3.5.6`, `asyncpg==0.32.0`, `psycopg==3.3.11`, `psycopg-binary==3.3.11`, `uvicorn==0.58.0`, `celery==5.7.0`, `redis==8.2.1`, `pyjwt==2.15.1`, `cryptography==51.0.1`, `httpx==0.29.0`, `python-multipart==0.0.37`, `prometheus-client==0.27.0`, `python-dotenv==1.2.5`, `alembic==1.20.1`, `packaging==26.4`
- **Dev/Test:** `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `aiosqlite==0.22.1`, `ruff==0.17.8`, `pip-audit==2.10.1`

### Frontend Packages (`web/package.json` + `web/pnpm-lock.yaml`)
- **Runtime:** `next@16.5.3`, `react@19.3.1`, `react-dom@19.3.1`, `@supabase/supabase-js@2.121.0`, `lucide-react@1.96.0`, `class-variance-authority@0.7.1`, `clsx@2.1.1`, `tailwind-merge@3.7.3`
- **Dev/Test:** `typescript@7.1.2`, `tailwindcss@4.3.5`, `@tailwindcss/postcss@4.3.5`, `@playwright/test@1.66.1`, `@types/node@26.6.12`, `@types/react@19.3.4`, `@types/react-dom@19.3.0`

### Container Images (Docker Hub / GHCR / MCR)
- `python:3.12-slim-trixie`, `ghcr.io/astral-sh/uv:0.14.0`, `node:24.24-alpine3.25`
- `postgres:17-alpine3.25`, `redis:7.2.17-alpine3.22`, `nginx:stable-alpine3.24-perl`
- `prom/prometheus:v3.17.0`, `grafana/grafana:11.6.16`, `prom/alertmanager:v0.35.1`, `grafana/loki:3.6.24`, `grafana/alloy:v1.23.0`, `prom/blackbox-exporter:v0.30.0`
- `mcr.microsoft.com/playwright:v1.66.1-noble`, `grafana/k6:2.4.0`, `semgrep/semgrep:1.190.0`

### GitHub Actions (All Pinned to Full 40-Char Commit SHAs)
- `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (`v7.0.1`)
- `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` (`v7.1.0`)
- `actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (`v7.2.0`)
- `pnpm/action-setup@73e46992e05b19abd31f2f3c20e0e7370d762115` (`v6.1.1`)
- `astral-sh/setup-uv@36300bab3f61b84e19f3c2b6bd26b7897f3c7e951` (`v10.4.2`)
- `gitleaks/gitleaks-action@e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e` (`v3.0.0`)
- `aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25` (`v0.36.0`)
- `docker/setup-buildx-action@f87e5991a6d7451dcb8d9637bfbc97413f497069` (`v4.4.1`)

---

## 4. Real Results Measured & Real Bugs Caught/Fixed

### Summary of Verified Results
| Check | Real Measured Result |
| --- | --- |
| API `pytest` + `ruff` | `15 passed, 1 skipped` (0 warnings); `ruff` clean |
| Live Postgres 17 RLS + triggers + unique ledger | `1 passed in 0.36s` on `postgres:17-alpine3.25` |
| Next.js production build & `scan:bundle` | `7/7` routes built; clean bundle scan; negative `localhost:8000` test exits `1` |
| Playwright E2E (desktop + mobile) | `4/4 passed` |
| Lighthouse (`/` Studio, `2026-12-29`) | Mobile: `95/96/96/100` (CLS `0.06`, LCP `2.8 s`); Desktop: `100/96/96/100` (CLS `0.014`, LCP `0.6 s`) |
| Deploy / rollback / smoke | `v0.1.0` → `v0.1.1` → rollback `v0.1.0` → `v0.1.2` (`7/7` smoke checks every time) |
| Live incident alert (`SyntheticGenerateFailed`) | Fired in ~3m (`Value: 0`) while `ApiHighErrorRate` stayed `INACTIVE`; recovery verified |
| `pip-audit` & `pnpm audit` | `0` known vulnerabilities in both |
| Trivy container scans (`v0.1.2`) | `api`: `0 CRIT / 0 HIGH`; `web`: **`25 HIGH` → `0 CRIT / 0 HIGH`** |
| Gitleaks (10 commits w/ `.gitleaks.toml`) | `0` leaks found (`exit 0`) |
| Semgrep SAST `ERROR` (`1.190.0`) | `0` findings (`exit 0`) |
| Controlled scraping (`/api/demo/catalog`) | BEFORE: `45/45` `200` (`540` items) → AFTER: `30` `200` + `15` `429` w/ `Retry-After` (`360` items) |
| k6 50-VU local origin (catalog fallback) | Baseline `95.33 req/s` (`p95=59.92 ms`) → Tuned `97.35 req/s` (`p95=24.71 ms`, **`-59%`**), `0` `5xx` |

### Real Bugs Caught & Fixed (Full Evidence in `security/findings.md`)
- **`F-001` (High):** TOCTOU concurrent credit overspend (`[202,202,202,202]`) → fixed with atomic conditional SQL `UPDATE ... WHERE balance >= cost`.
- **`F-002` (Medium):** Unthrottled demo catalog scraping → mitigated with per-IP Redis sliding window (`30/min`).
- **`F-003` (Medium):** Vendor `localhost` false positives in `scan-bundle.mjs` → tightened to zero-tolerance `src/` + targeted `.next/static` rules with negative self-test.
- **`F-004` (Low):** Fresh-clone Compose failed before `.env` existed → `required: false` on `env_file`.
- **`F-006` (Info):** PyJWT key-length warning & deprecated Starlette 413 constant → fixed (0 warnings).
- **`F-007` (High):** Nginx cached stale `api`/`web` IPs across redeploys → added dynamic Docker DNS (`resolver 127.0.0.11 valid=5s`).
- **`F-008` (Low):** Duplicate security headers (`nosniff, nosniff`) → added `proxy_hide_header` in Nginx.
- **`F-009` (High):** `worker`/`beat` crashed missing `packaging` under `--no-dev` → added `packaging==26.4` to runtime deps.
- **`F-010` (High):** `web:v0.1.0` had `25 HIGH` Trivy CVEs (`busybox` + global `npm`/`corepack` `tar`) → fixed down to `0`.
- **`F-011` (Medium):** Gitleaks false positive on synthetic `"Idempotency-Key"` test header → narrowly allowlisted in `.gitleaks.toml`.
- **Observability fixes during screenshot capture:** Added `frontend` network to `grafana`/`alertmanager` so Docker exposes `127.0.0.1:3001` & `:9093`; added explicit `uid: Prometheus` / `uid: Loki` in `datasources.yml`.

### Honestly Marked `not tested` / Known Gaps (`docs/limitations.md`)
- **Idle worker heartbeat:** `Worker Health` shows `DOWN` on Grafana when no task is running because heartbeats currently refresh during task execution (not via an idle timer).
- **Authenticated `POST /api/generate` 50-VU k6 & signed-in E2E video playback:** Requires live Supabase Auth JWTs in `.env`.
- **Semgrep `WARNING` tier locally:** Timed out on registry download; runs as non-blocking warning in GitHub Actions.
- **Live Cloudflare Tunnel / WAF / Bot Fight Mode / Turnstile:** Requires your own free Cloudflare domain.
- **Minor UI polish spotted in screenshot:** The `Generate Video` button wraps onto 2 lines on narrow flex widths (`whitespace-nowrap shrink-0` is a quick optional tweak).

---

## 5. How to Run It on Your Own Local Machine

### Prerequisites
- **Docker Desktop** installed and **running** (whale icon shows *Engine running*)
- **Git**
- *(Optional for running tests outside Docker)*: Python 3.11+ with `uv`, Node.js 24+ with `pnpm`, Google Chrome

### Option A — Windows PowerShell (Your Current Machine)
```powershell
cd "c:\Users\athar\Downloads\intern proj"

# 1. Start Docker Desktop from the Start Menu and wait until it says "Engine running".
#    (A local .env with random dev secrets already exists on your machine; on a fresh clone copy .env.example to .env.)

# 2. Boot the core app stack (builds api + web, starts all 8 services, runs smoke tests)
.\scripts\dev.ps1 up

# 3. Boot BOTH the app stack AND full observability (all 15 containers)
$env:IMAGE_TAG = "v0.1.2"
docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env up -d

# 4. Open these in your browser (all bound to localhost only):
#    Studio UI:          http://127.0.0.1:8080
#    Demo Catalog:       http://127.0.0.1:8080/demo
#    Grafana Dashboard:  http://127.0.0.1:3001   (login from GRAFANA_ADMIN_USER / GRAFANA_ADMIN_PASSWORD in .env)
#    Prometheus Alerts:  http://127.0.0.1:9090/alerts
#    Alertmanager:       http://127.0.0.1:9093

# 5. Test versioned deploy & one-command rollback
.\scripts\deploy.ps1 -Tag v0.2.0
.\scripts\rollback.ps1

# 6. Reproduce the fictional localhost:8000 outage safely (wait ~3 min to see alert fire!)
.\scripts\reproduce_incident.ps1 -Action start
#    Open http://127.0.0.1:9090/alerts -> SyntheticGenerateFailed FIRING (ApiHighErrorRate stays INACTIVE)
.\scripts\reproduce_incident.ps1 -Action stop

# 7. Run k6 50-VU load tests (local origin, NOT through Cloudflare)
.\tests\load\run.ps1 -Label baseline -Duration 30s
docker compose -f infra/docker-compose.yml -f tests/load/docker-compose.tuned.yml --env-file .env up -d
.\tests\load\run.ps1 -Label tuned -Duration 30s

# 8. Run unit tests & security scans without Docker
Push-Location api; .\.venv\Scripts\pytest.exe -v; .\.venv\Scripts\pip-audit.exe; Pop-Location
Push-Location web; pnpm run typecheck; pnpm run build; pnpm run scan:bundle; pnpm audit; Pop-Location
api\.venv\Scripts\python.exe tests\security\scrape_demo.py

# 9. Stop everything cleanly
docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env down
```

### Option B — Linux / macOS / WSL (or Fresh Clone)
```bash
git clone <your-repo-url>
cd <repo-dir>
make up        # copies .env.example -> .env if missing, builds, starts, smoke tests
make up-obs    # starts app + full observability stack
make smoke     # re-run smoke checks
make deploy IMAGE_TAG=v0.2.0
make rollback
make incident-start
make incident-stop
make down
```

### Optional: Connecting Real Free-Tier Supabase / Cloudflare
- **Supabase Free project:** Create a project, run `supabase/migrations/202612290001_initial_schema.sql`, `202612290002_rls_and_storage.sql`, and `seed.sql`. Put `NEXT_PUBLIC_SUPABASE_URL` (HTTPS project URL — never `localhost`), `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, and `STORAGE_BACKEND=supabase` inside your local `.env`.
- **Cloudflare Free Tunnel & Turnstile:** Follow `infra/cloudflare/cloudflared.yml.example` and `infra/cloudflare/cloudflare-free-plan.md`. Put `CLOUDFLARE_TUNNEL_TOKEN`, `NEXT_PUBLIC_TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, and `TURNSTILE_ENABLED=true` inside `.env`.

---

## 6. Exactly What to Upload to GitHub (and What NEVER to Upload)

### Already Tracked & Ready to Push (UPLOAD ALL OF THESE)
Every commit on branch `main` (`1ceaeb7` → `278a857`, 12 commits) contains only safe, synthetic, review-ready files:
- `.github/` (`dependabot.yml`, `workflows/ci.yml`, `workflows/deploy.yml`)
- `api/` (source, `Dockerfile`, `.dockerignore`, `pyproject.toml`, `uv.lock`, `tests/`)
- `web/` (source, `Dockerfile`, `.dockerignore`, `package.json`, `pnpm-lock.yaml`, `next.config.ts`, `tsconfig.json`, `postcss.config.mjs`, `playwright.config.ts`, `e2e/`, `scripts/scan-bundle.mjs`)
- `supabase/` (`config.toml`, `migrations/*.sql`, `seed.sql`)
- `infra/` (Compose files, Nginx proxy configs, Cloudflare templates/limits doc, full observability provisioning + canary)
- `scripts/` (`Makefile` + Bash & PowerShell deploy/rollback/smoke/incident/dev scripts)
- `tests/` (`security/scrape_demo.py`, `load/generate.js`, `load/run.*`, `load/docker-compose.tuned.yml`, `load/results/baseline.json`, `load/results/tuned.json`)
- `security/` (`findings.md`, `risk-heatmap.mmd`, `risk-heatmap.png`)
- `docs/` (all reports, postmortem, runbook, methodology, versions, limitations, architecture & trust-boundary `.mmd`/`.png`, and `docs/evidence/*`)
- Root files: `README.md`, `Makefile`, `.env.example`, `.gitignore`, `.gitleaks.toml`, `AI_USAGE.md`

### Must NEVER Be Uploaded (Already Blocked by `.gitignore`)
| Local File / Folder | Why Never Upload |
| --- | --- |
| `.env` | Contains your local passwords/JWT secrets/service-role keys |
| `.deploy_history` | Local machine deployment state |
| `api/.venv/`, `web/node_modules/`, `web/.next/` | Large generated build/dependency folders (lockfiles recreate them) |
| `*.pem`, `*.key`, `secrets/` | Private cryptographic keys |
| `infra/observability/data/`, `*.log`, `playwright-report/`, `test-results/` | Local runtime data and temporary outputs |

### Quick Pre-Push Checklist (5 Minutes)
1. **Update `AI_USAGE.md`:** Fill in the **Independently Verified By Candidate** column with what you personally checked/ran.
2. **Optional — replace placeholder `<owner>/<repo>`** inside `infra/observability/prometheus/alerts.yml` and `security_alerts.yml` with your real GitHub `username/repo-name` so every alert's `runbook_url` clicks straight to your runbook!
3. **Optional — add your real Git author** (currently local commits used `EDXSO Intern Candidate <candidate@fictional.edxso.invalid>`):
   ```powershell
   git config user.name "Your Real Name"
   git config user.email "your-email@example.com"
   ```
4. **Create a new empty Public GitHub repository**, then push:
   ```powershell
   git status                                          # confirm .env is NOT listed
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```
5. **Configure GitHub repo settings after pushing:**
   - Enable **Settings → Environments → `production` → Required reviewers** (activates the manual approval gate in `.github/workflows/deploy.yml`).
   - Check the **Actions** tab so you can capture `docs/evidence/10-ci-security-checks.png` once CI turns green!
   - Confirm repo visibility is **Public** (or shared links set to *"Anyone with the link can view"*), then submit through the assignment form using the same email you applied with.
