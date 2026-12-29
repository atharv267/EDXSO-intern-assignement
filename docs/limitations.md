# Known Limitations & Honest Status

> Items listed here reflect real environment constraints, free-tier limits, and what has or has not been tested. Nothing is claimed as verified until run and recorded.

## 1. Local Environment Snapshot (Phase 1)

- **Workspace:** `docs/assignment.pdf` is not stored inside this git repository; the plan was derived from the 5-page PDF provided with the assignment brief.
- **Missing native CLIs in sandbox PATH:** `pnpm`, `python` (only `py.exe` launcher present), `uv`, `supabase`, `k6`, `make`, `gitleaks`, `trivy`, `semgrep`, `cloudflared`, and `mmdc` were not detected. Plan uses Docker-based tool execution where possible plus `scripts/dev.ps1` alongside `Makefile`.
- **Docker Compose inside sandbox:** Docker Desktop config access is blocked inside the sandbox environment; Compose commands will be executed outside the sandbox or by the user as needed.

## 2. Cloudflare Free Plan Constraints (Verified vs Official Docs)

- **WAF Custom Rules:** Limited to **5 rules per zone** (inactive/draft rules count), no regex support, no `Log` action.
- **WAF Rate Limiting Rules:** Limited to **1 rule per zone**, IP-only counting key, short window (~10 seconds). Cannot key by user ID, cookie, header, or JA4.
- **Bot Fight Mode:** Global toggle only; **cannot be skipped per path** via WAF custom rules (runs outside the Ruleset Engine). No per-request bot scores.
- **Turnstile Free Tier:** Unlimited verifications, up to 20 widgets, 10 hostnames per widget, 7-day analytics; no any-hostname widgets, no ephemeral IDs, Cloudflare branding required.
- **What the edge cannot stop:** Low-and-slow credentialed scraping, distributed residential proxy IPs, authenticated IDOR/BOLA, business logic abuse, and origin-level secret/source-map leaks.

## 3. Scope Limitations (Simulation vs Production)

- Video generation is simulated (`30-90s` sleep with configurable failure rate) returning a synthetic placeholder MP4. Real GPU inference scaling, media-transcoder CVEs, and third-party AI video API prompt injection are not exercised.
- Single-host Docker Compose is used for reproducibility; multi-node high availability, managed secret vaults, and automated multi-region failover are out of scope for a 72-hour free-tier internship build.

## 4. Test & Verification Status

| Area | Status |
| --- | --- |
| Phase 1 docs, attack-surface map, threat model, Mermaid sources | Created & committed (`1ceaeb7`) |
| Phase 2 API, queue/outbox, reconciler, credits, auth, isolation (`pytest`) | **Passed** (15 passed, 1 skipped — SQLite + in-memory Redis fallback) |
| Phase 2 live Postgres 17 RLS, triggers, partial unique indexes (`test_rls_postgres.py`) | **Passed** (`1 passed in 0.36s` against `postgres:17-alpine3.25`) |
| Live Redis broker + multi-process Celery worker/beat containers | **Passed** (`worker` and `beat` both `healthy` on `v0.1.2` after adding explicit `packaging==26.4`) |
| Mermaid PNG renders (`architecture.png`, `trust-boundaries.png`, `risk-heatmap.png`) | **Passed** (rendered via Playwright + Chrome + Mermaid v11 ESM; visually inspected) |
| Web UI build, typecheck, `scan-bundle.mjs`, Playwright E2E (desktop + mobile) | **Passed** (`next build` 7 routes, `tsc --noEmit` clean, bundle scan clean w/ narrow documented `@supabase/auth-js` constant, 4/4 Playwright tests passed via system Chrome) |
| Lighthouse scores (`/` Studio production build, `2026-12-29`) | **Passed** — Mobile: Perf `95`, A11y `96`, BP `96`, SEO `100` (CLS `0.06`, LCP `2.8 s`, FCP `0.8 s`); Desktop: Perf `100`, A11y `96`, BP `96`, SEO `100` (CLS `0.014`, LCP `0.6 s`, FCP `0.2 s`) |
| Full end-to-end signed-in Studio → Generate → Video playback test | `not tested` (requires configured Supabase Auth project credentials in `.env`) |
| Docker Compose boot, deploy `v0.1.0` → `v0.1.1` → rollback `v0.1.0` → `v0.1.2` | **Passed** (15/15 containers up; all healthchecked services `healthy`; `7/7` smoke tests passed on every deploy & rollback) |
| Live monitoring dashboard & firing alert screenshots | **Passed** (captured real PNGs under `docs/evidence/`; note idle `Worker Health` showed `DOWN` on Grafana because heartbeats currently refresh during job execution rather than via an idle worker timer) |
| Dependency audits (`pip-audit`, `pnpm audit`) | **Passed** (0 known vulnerabilities on `2026-12-29`) |
| Trivy container image scans (`api` & `web`, `v0.1.2`) | **Passed** (`CRITICAL=0 HIGH=0` on both after `web/Dockerfile` hardening; before-fix `web:v0.1.0` had `25 HIGH`) |
| Gitleaks scan (10 commits) | **Passed** (`0` real secrets; 1 false positive on synthetic `Idempotency-Key` test fixture allowlisted narrowly in `.gitleaks.toml` — see `F-011`) |
| Semgrep SAST (`semgrep/semgrep:1.190.0`) | **Passed (`ERROR`)** — `0` ERROR findings on `api/app` & `web/src` (`p/python`, `p/typescript`, `p/owasp-top-ten`); `WARNING` tier wired in CI (`not tested` locally) |
| Controlled scraping test (`tests/security/scrape_demo.py`) | **Passed** (BEFORE: 45/45 `200`, 540 items; AFTER: 30 `200` / 15 `429` w/ `Retry-After`, 360 items) |
| GitHub Actions CI/CD workflows & Dependabot | Created (all Actions pinned to full 40-char SHAs); execution on GitHub pending push |
| Live Cloudflare Tunnel / WAF / Bot Fight Mode / Turnstile | `not tested` (requires user's free Cloudflare domain; config templates & free-tier docs in `infra/cloudflare/`) |
| k6 50-VU load test (baseline & tuned, local origin) | **Passed (catalog fallback)** — Baseline `95.33 req/s`, `p95=59.92 ms`; Tuned `97.35 req/s`, `p95=24.71 ms` (`-59%`), `0` `5xx`. Authenticated `POST /api/generate` 50-VU run remains `not tested` pending live JWTs. |
