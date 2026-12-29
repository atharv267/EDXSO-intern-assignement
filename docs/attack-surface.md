# Attack-Surface Map

> Fictional demo system for the EDXSO DevSecOps & Product Security Intern assignment. All accounts, products, and datasets are synthetic.

## 1. Domains & Entry Points

| Surface | Path / Host | Exposure | Protocol / Notes |
| --- | --- | --- | --- |
| Public web origin | `https://<demo-domain>` (local: `http://localhost:8080`) | Public via Cloudflare Tunnel (or local proxy) | HTTPS at edge; same-origin routing for `/` and `/api/*` |
| Static Next.js assets | `/_next/static/*` | Public | JS/CSS bundles; no source maps; scanned for `localhost` and secrets |
| API reverse proxy | `/api/*` | Public / Auth-gated per route | Forwarded internally to FastAPI (`api:8000`); never directly exposed on host in prod layout |
| Metrics endpoint | `api:8000/metrics`, `canary:9108/metrics` | Internal Docker network only | Scraped by Prometheus; blocked at reverse proxy |
| Observability UIs | Grafana `:3000`, Prometheus `:9090`, Alertmanager `:9093` | Localhost / internal admin only | Never routed through public Cloudflare Tunnel |

## 2. Web Routes (Next.js App Router)

| Route | Auth | Purpose | Sensitive Data Touched |
| --- | --- | --- | --- |
| `/login` | Unauthenticated | Sign-in / sign-up via Supabase Auth + Turnstile | Session token (cookie/memory) |
| `/` (Studio) | `user`, `admin` | Upload product image + description, trigger Generate Video | Signed upload/job preview, credit balance |
| `/jobs/[id]` | `user` (owner), `admin` | Live SSE/polling status, download signed video output | Job metadata, signed Storage URL |
| `/credits` | `user`, `admin` | View own credit balance and append-only ledger | Balance, ledger entries |
| `/demo` | Public / rate-limited | Fictional ad catalog for controlled scraping tests | Synthetic demo records only |
| `/admin` | `admin` only | Job overview, reconciler log, audit events | Cross-user metadata (no passwords/tokens) |

## 3. API Endpoints (FastAPI)

| Method & Path | Auth / RBAC | Input / Validation | Key Risks |
| --- | --- | --- | --- |
| `GET /api/health/live` | Public | None | Minimal info only (no versions/env dumps) |
| `GET /api/health/ready` | Public (proxy-restricted/minimal) | DB + Redis ping | Do not leak connection strings or stack traces |
| `GET /api/me` | JWT (`user`/`admin`) | None | Role/balance spoofing if client-controlled |
| `POST /api/generate` | JWT (`user`/`admin`) + `Idempotency-Key` + Turnstile (when enabled) | Multipart image (magic-byte + size check) + description | Double-spend, replay, malicious upload, prompt/pricing disclosure, abuse |
| `GET /api/jobs` | JWT (`user` sees own; `admin` sees all) | Pagination bounds | IDOR, scraping/bulk pagination, DoS |
| `GET /api/jobs/{id}` | JWT (owner or `admin`) | UUID path validation | BOLA/IDOR, signed URL leakage |
| `GET /api/jobs/{id}/events` | JWT (owner or `admin`) | UUID path validation | Cross-user SSE subscription, connection exhaustion |
| `GET /api/credits` | JWT (`user` sees own; `admin` sees all via param) | Pagination bounds | Negative balance, balance manipulation |
| `GET /api/demo/catalog` | Public, strict IP rate limit | Page/limit caps | Automated scraping, bulk extraction |
| `GET /api/admin/audit` | JWT (`admin` only) | Pagination bounds | Privilege escalation, unlogged admin access |
| `POST /api/admin/reconcile` | JWT (`admin` only) | Optional dry-run flag | Unauthorized credit refunds, missing audit log |

## 4. User Roles

| Role | Capabilities | Explicitly Denied |
| --- | --- | --- |
| `anonymous` | View `/login`, `/demo` (rate-limited), health check | Jobs, uploads, credits, `/api/generate`, `/admin`, private Storage |
| `user` | Create jobs (with credits), read own jobs/ledger/profile, request short-lived signed URLs for own outputs | Changing own role/balance/job status; reading other users' jobs/files/rows; admin routes |
| `admin` | Read all jobs/audit logs, trigger manual reconciliation (audited) | Reading plaintext secrets/tokens; bypassing append-only ledger constraints |
| `service` (API/Worker) | Execute atomic transactions, dispatch/process jobs, sign private Storage URLs, write audit logs | Exposed to client browsers |

## 5. Data Stores & Storage

| Store | Objects | Access Path | Security Control |
| --- | --- | --- | --- |
| Postgres (Supabase) | `profiles`, `credit_accounts`, `credit_ledger`, `jobs`, `job_outbox`, `audit_events`, `demo_catalog` | FastAPI + Worker (`app_api` / service role); direct PostgREST gated by RLS | RLS enabled & default-deny on all exposed tables; DB `CHECK` & trigger constraints |
| Supabase Storage | `job-assets` (uploads), `job-outputs` (videos) | Server-side upload & short-lived signed URLs only | Private buckets; magic-byte validation; random UUID object paths (`{user_id}/{job_id}/...`) |
| Redis | Celery broker/backend, rate-limit counters, worker heartbeats | API, Worker, Beat on internal Docker network | No public port binding; no PII stored in payloads or keys |
| Loki | Structured JSON logs | Alloy → Loki → Grafana | Redaction/no-PII logging discipline; internal network only |

## 6. Third-Party & External Integrations

| Integration | Purpose | Trust Boundary | Credential Storage |
| --- | --- | --- | --- |
| Supabase Auth / Storage | Identity (JWT), private object storage | TB3 / TB4 | `SUPABASE_SERVICE_ROLE_KEY` server-only; `ANON_KEY` public-safe under RLS |
| Cloudflare (Free) | Tunnel, WAF, Bot Fight Mode, Turnstile | TB1 | `CLOUDFLARE_TUNNEL_TOKEN`, `TURNSTILE_SECRET_KEY` server-only |
| GitHub / GHCR | Source, CI/CD, vulnerability scanning, image registry | TB6 | GitHub Actions secrets + OIDC/least-privilege `GITHUB_TOKEN` |

## 7. Proprietary Assets / IP to Protect

- Server-side ad prompt templates (`api/app/domain/prompts.py`)
- Credit pricing & tier rules (`api/app/domain/pricing.py`)
- Generation orchestration / retry / reconciliation logic (`api/app/domain/`, `api/app/workers/`)
- User-uploaded product images and generated ad outputs (private Storage)
- Operational topology, internal hostnames, and server-only credentials
