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

---

## 3. Security Checks Not Yet Run Locally (`not tested`)

- **Gitleaks / Semgrep / Trivy container scan:** Binaries not installed locally and Docker Desktop daemon is stopped; configured as blocking CI jobs in `.github/workflows/ci.yml` (pinned SHAs/tags).
- **Live Postgres RLS & direct PostgREST cross-user test (`api/tests/test_rls_postgres.py`):** Skipped locally (`POSTGRES_TEST_URL` unset while Docker Desktop is stopped); runs automatically against `postgres:17-alpine3.25` in `.github/workflows/ci.yml`.
- **Live Cloudflare Tunnel / WAF / Bot Fight Mode / Turnstile test:** Requires a free Cloudflare zone/domain attached to the origin; configuration and free-tier constraints documented in `infra/cloudflare/cloudflare-free-plan.md`.
