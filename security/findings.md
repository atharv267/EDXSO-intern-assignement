# Security Findings Register

> **Rule:** Every entry below comes from a real test executed on this repository. Nothing is fabricated. Unrun checks are listed explicitly in Section 3 and in `docs/limitations.md`.

## 1. Summary Table

| ID | Severity | Affected Asset | Status | Owner |
| --- | --- | --- | --- | --- |
| `F-001` | High | `api/app/domain/jobs.py` (Credit Reservation) | **Fixed & Retested** | Backend / Security |
| `F-002` | Medium | `GET /api/demo/catalog` (Unthrottled Extraction) | **Mitigated & Retested** | API / Edge |
| `F-003` | Medium | `web/scripts/scan-bundle.mjs` (Bundle Leak Gate) | **Fixed & Retested** | Frontend / CI |
| `F-004` | Low | `infra/docker-compose.yml` (Fresh-Clone Config) | **Fixed & Retested** | DevOps |
| `F-005` | Info | Python & npm Dependencies (`pip-audit`, `pnpm audit`) | **0 Known Vulns** | DevSecOps |
| `F-006` | Info | API `pytest` Warnings (JWT test key length & Starlette 413 alias) | **Fixed & Retested** | Backend |
| `F-007` | High | `infra/proxy/nginx.conf` (Stale Upstream DNS on Redeploy/Rollback) | **Fixed & Retested** | DevOps |
| `F-008` | Low | `infra/proxy/nginx.conf` (Duplicate Security Headers) | **Fixed & Retested** | DevOps |
| `F-009` | High | `api/pyproject.toml` (`worker`/`beat` crash missing `packaging` in `--no-dev`) | **Fixed & Retested** | Backend / DevOps |
| `F-010` | High | `edxso-video-ad-web` Image (`25 HIGH` Trivy CVEs: `busybox` + bundled `tar`) | **Fixed & Retested (`0`)** | DevSecOps |
| `F-011` | Medium | `gitleaks` Container Scan (`1` match — synthetic `Idempotency-Key` fixture) | **Closed (False Positive)** | DevSecOps |

---

## 2. Detailed Findings & Before/After Evidence

### `F-001` — High: Concurrent Credit Overspend (TOCTOU Race Condition)
- **Affected asset:** `api/app/domain/jobs.py` → `create_job_with_reserve_and_outbox`
- **Discovery:** Phase 2 `pytest` (`test_concurrent_requests_never_overspend_or_double_charge`) fired 4 simultaneous `POST /api/generate` requests with distinct `Idempotency-Key` values when User A had 15 credits remaining (job cost = 10; max 1 job allowed).
- **Before evidence (real output):**
  ```text
  assert statuses.count(202) == 1
  E assert 4 == 1
  E  + where [202, 202, 202, 202]
  ```
- **Business impact:** Users sending concurrent requests could reserve more credits than their balance, especially on engines where row-level `FOR UPDATE` locks are ignored (SQLite test/dev) or misconfigured transactions drop locks.
- **Fix:** Replaced Python read-modify-write (`account.balance -= credit_cost`) with an atomic conditional SQL `UPDATE credit_accounts SET balance = balance - :cost, reserved_balance = reserved_balance + :cost WHERE user_id = :uid AND balance >= :cost` and checked `rowcount == 1`.
- **Owner:** Backend / Security
- **Retest result (after evidence):**
  ```text
  tests/test_jobs_credits.py::test_concurrent_requests_never_overspend_or_double_charge PASSED [ 12%]
  ================= 15 passed, 1 skipped, 2 warnings in 29.39s ==================
  ```

### `F-002` — Medium: Unthrottled Bulk Extraction on `/api/demo/catalog`
- **Affected asset:** `GET /api/demo/catalog` (`api/app/routes/demo.py`)
- **Discovery:** Phase 6 controlled scraping script (`tests/security/scrape_demo.py`) sent 45 rapid requests from a single client IP (`203.0.113.10`) using `ASGITransport` against our own fictional demo catalog (no third-party hosts touched).
- **Before evidence (`RATE_LIMIT_DEMO_CATALOG_PER_MIN_IP=1000`):**
  ```json
  { "total_requests": 45, "status_counts": { "200": 45 }, "items_extracted": 540, "retry_after_header_on_429": false }
  ```
- **Business impact:** Automated scripts can continuously scrape demo/catalog content and increase DB/API load beyond what Cloudflare Free's single 10-second IP rate-limit rule catches.
- **Fix / Mitigation:** Enforced per-IP sliding-window rate limit in `api/app/security/rate_limit.py` (default `30 req/min/IP` on `/api/demo/catalog`, `5 req/min/user` and `15 req/min/IP` on `POST /api/generate`), capped `limit <= 20`, emitted `edxso_rate_limit_hits_total`, and returned HTTP `429` with `Retry-After: 60`.
- **Owner:** API / Edge
- **Retest result (`RATE_LIMIT_DEMO_CATALOG_PER_MIN_IP=30`):**
  ```json
  { "total_requests": 45, "status_counts": { "200": 30, "429": 15 }, "items_extracted": 360, "retry_after_header_on_429": true }
  ```

### `F-003` — Medium: Bundle Scanner False-Positives & Negative Validation for `localhost:8000`
- **Affected asset:** `web/scripts/scan-bundle.mjs` and built client bundle (`.next/static`)
- **Discovery:** Phase 3 initial run flagged 3 matches inside minified vendor chunks (`@supabase/auth-js` constant `url:"http://localhost:9999"`, WebAuthn hostname check, WHATWG URL parser polyfill). Zero matches came from `web/src/`.
- **Before evidence:**
  ```text
  BUNDLE SCAN FAILED:
    - [localhost reference] .next\static\chunks\0cz1d0mv5g_q7.js
    - [localhost reference] .next\static\chunks\1s-z78tgruzda.js
    - [loopback IP (127.0.0.1)] .next\static\chunks\1s-z78tgruzda.js
  ```
- **Business impact:** Noisy false positives encourage teams to disable CI gates, allowing the real `http://localhost:8000/api` regression (fictional incident) to ship undetected.
- **Fix:** Split rules into zero-tolerance `src/` scan + targeted `.next/static` URL/port/secret/prompt/source-map scan with a single documented allowlist (`url:"http://localhost:9999"` from `@supabase/auth-js`).
- **Owner:** Frontend / CI
- **Retest result (clean build + negative test injecting `http://localhost:8000/api/generate`):**
  ```text
  # Clean build:
  BUNDLE SCAN PASSED: zero app-src localhost refs, zero localhost/secret/prompt leaks in .next/static, zero source maps.
  # Negative self-test:
  BUNDLE SCAN FAILED:
    - [localhost URL in client bundle] .next\static\incident_test.js
    - [localhost:8000 API reference] .next\static\incident_test.js
  NEGATIVE_TEST_EXIT=1
  ```

### `F-004` — Low: Fresh-Clone Compose Validation Failed Before `.env` Exists
- **Affected asset:** `infra/docker-compose.yml`
- **Before evidence:** `docker compose -f infra/docker-compose.yml --env-file .env.example config -q` failed with exit code `1` (`env file .../.env not found`).
- **Fix:** Changed `env_file` entries on `api`, `worker`, and `beat` to `path: ../.env` + `required: false`.
- **Owner:** DevOps
- **Retest result:** `COMPOSE_QUIET_EXIT=0` (same for observability and incident overlays).

### `F-005` — Info: Automated Dependency Audits (`pip-audit`, `pnpm audit`)
- **Date run:** `2026-12-29`
- **Evidence:**
  ```text
  # api/.venv/Scripts/pip-audit.exe --progress-spinner off
  No known vulnerabilities found (PIP_AUDIT_EXIT=0)

  # web/ pnpm audit
  No known vulnerabilities found (PNPM_AUDIT_EXIT=0)
  ```
- **Owner:** DevSecOps

### `F-006` — Info: Minor Test/Deprecation Warnings (Fixed)
- `api/tests/test_security_and_isolation.py`: lengthened the deliberately-wrong forged JWT test secret from 29 bytes to >=32 bytes to clear `PyJWT` `InsecureKeyLengthWarning`.
- `api/app/security/uploads.py`: switched deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` to `HTTP_413_CONTENT_TOO_LARGE`.
- **Owner:** Backend
- **Retest result:** `15 passed, 1 skipped in 26.40s` (0 warnings); `ruff check app tests --ignore E501` printed `All checks passed!`.

### `F-007` — High: Stale Nginx Upstream DNS Caused Outage After Redeploy/Rollback
- **Affected asset:** `infra/proxy/nginx.conf`, `infra/proxy/nginx.incident.conf`
- **Before evidence:** Deploying `v0.1.0` recreated `api` and `web` containers while `proxy` remained running; Nginx cached the old container IPs, causing `smoke.ps1` to time out on `/api/health/live`.
- **Fix:** Added `resolver 127.0.0.11 valid=5s ipv6=off;` and variable `proxy_pass` (`$api_upstream`, `$web_upstream`) so Nginx dynamically re-resolves Docker service IPs.
- **Owner:** DevOps
- **Retest result:** `deploy v0.1.0` → `deploy v0.1.1` → `rollback v0.1.0` all passed `7/7` smoke checks without recreating `proxy`.

### `F-008` — Low: Duplicate Security Headers From Upstream + Proxy
- **Affected asset:** `infra/proxy/nginx.conf`
- **Before evidence:** `smoke.ps1` failed with `FAIL: missing X-Content-Type-Options` because both FastAPI and Nginx emitted `nosniff`, producing duplicate header values (`nosniff, nosniff`).
- **Fix:** Added `proxy_hide_header` for `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy` in Nginx so exactly one clean value is sent.
- **Owner:** DevOps
- **Retest result:** `PASS: security headers present` across all deploys and rollback.

### `F-009` — High: `worker` & `beat` Crashed Under `--no-dev` Docker Image
- **Affected asset:** `api/pyproject.toml`, `api/uv.lock`
- **Before evidence:** `edxso-studio-worker-1` entered `Restarting (1)` with `ModuleNotFoundError: No module named 'packaging'` in `kombu/transport/redis.py` because `packaging` was previously only present via dev dependencies.
- **Fix:** Added `packaging==26.4` explicitly to `[project.dependencies]` and re-locked `api/uv.lock`.
- **Owner:** Backend / DevOps
- **Retest result:** `edxso-studio-api-1`, `edxso-studio-worker-1`, and `edxso-studio-beat-1` all report `(healthy)` in `docker compose ps` (`v0.1.2`).

### `F-010` — High: `25 HIGH` Trivy Vulnerabilities in `edxso-video-ad-web:v0.1.0`
- **Affected asset:** `web/Dockerfile` (`node:24.24-alpine3.25` runtime stage)
- **Before evidence (real Trivy JSON scan, `2026-12-29`):**
  ```text
  TRIVY [edxso-video-ad-api:v0.1.0]: CRITICAL=0 HIGH=0
  TRIVY [edxso-video-ad-web:v0.1.0]: CRITICAL=0 HIGH=25
    Packages: busybox(CVE-2026-124747), busybox-binsh(CVE-2026-124747), ssl_client(CVE-2026-124747),
              tar(CVE-2026-140118 ... CVE-2026-140252) [22 CVEs inside global npm/corepack]
  ```
- **Fix:** Added `apk upgrade --no-cache` (upgrades `busybox`/`ssl_client` `1.38.0-r9` → `1.38.0-r13`) and deleted unused `/usr/local/lib/node_modules/npm`, `/usr/local/lib/node_modules/corepack`, and `/usr/local/bin/{npm,npx,corepack}` from the runtime image.
- **Owner:** DevSecOps
- **Retest result (`v0.1.2`):**
  ```text
  TRIVY_AFTER [edxso-video-ad-api:v0.1.2]: CRITICAL=0 HIGH=0
  TRIVY_AFTER [edxso-video-ad-web:v0.1.2]: CRITICAL=0 HIGH=0
  ```

### `F-011` — Medium: Gitleaks Match on Synthetic `Idempotency-Key` Test Fixture (Closed — False Positive)
- **Before evidence:** `zricethezav/gitleaks:latest detect --source=/repo --no-banner --redact -v` flagged 1 finding across 10 commits:
  ```text
  RuleID:      generic-api-key
  File:        api/tests/test_security_and_isolation.py:38
  Finding:     ...Bearer {token_a}", "Idempotency-Key": "REDACTED"},
  Commit:      13eeeb731343f161e393e8ed90edcc50759997a7
  ```
- **Assessment:** False positive — Gitleaks' generic heuristic matched the synthetic test header `"Idempotency-Key": "idem-isolation-001"` because the header name ends in `-Key`. Zero real secrets exist anywhere in git history.
- **Fix:** Added a tightly-scoped `.gitleaks.toml` extending the default ruleset to allowlist only `"Idempotency-Key": "idem-[a-z0-9-]+"` inside `api/tests/`.
- **Owner:** DevSecOps

### `F-012` — Info: Semgrep SAST `ERROR`-Severity Scan (`semgrep/semgrep:1.190.0`)
- **Rulesets:** `p/python`, `p/typescript`, `p/owasp-top-ten` (`--severity ERROR`) over `api/app` and `web/src`.
- **Evidence:** `SEMGREP_ERR_EXIT=0`, `SEMGREP_ERRORS=0`.
- **Owner:** DevSecOps

---

## 3. Security Checks Not Yet Run Locally (`not tested`)

- **Semgrep `WARNING`-severity scan (`1.190.0`):** Configured as non-blocking warning in `.github/workflows/ci.yml`; timed out waiting on Docker session during local pass.
- **Live Cloudflare Tunnel / WAF / Bot Fight Mode / Turnstile test:** Requires a free Cloudflare zone/domain attached to the origin; configuration and free-tier constraints documented in `infra/cloudflare/cloudflare-free-plan.md`.
- **Full hosted Supabase Auth + PostgREST gateway test:** Live Postgres 17 RLS, triggers, and partial unique ledger indexes **PASSED** (`1 passed in 0.36s`); hosted Supabase Auth + PostgREST remains `not tested`.
