# Security Methodology & AI Browser Agent Risk Analysis

> Concise summary of how we assess, test, and reduce risk across the EDXSO AI Video-Ad Studio (fictional test application only — no third-party or production systems tested).

## 1. Methodology

1. **Map first (`docs/attack-surface.md`, `docs/threat-model.md`):** Enumerate entry points, roles, data stores, Storage buckets, third-party integrations, and proprietary server-side IP.
2. **Test safely in isolation:** Use synthetic users (`user_a`, `user_b`, `admin`), fictional demo catalog entries, and local `ASGITransport` / Docker Compose targets only.
3. **Verify controls by layer:**
   - **Browser / Bundle:** `next.config.ts` (`productionBrowserSourceMaps: false`, CSP), `web/scripts/scan-bundle.mjs` (zero-tolerance `src/` check + `.next/static` URL/secret/prompt/source-map scan with negative self-test).
   - **API / Auth / Business Logic:** `pytest` covering missing/expired/forged JWTs, spoofed `user_metadata` role claim, cross-user job & SSE `403` isolation, magic-byte upload validation, signed-URL tampering/expiry, idempotency replay, concurrent overspend race, redelivered task, dead worker reconciliation, and Redis outage outbox recovery.
   - **Database / RLS:** `supabase/migrations/202612290002_rls_and_storage.sql` (`FORCE ROW LEVEL SECURITY`, zero client write grants, private buckets) + `api/tests/test_rls_postgres.py` (runs against Postgres 17 in CI; local status honestly recorded in `docs/limitations.md`).
   - **Abuse / Scraping:** `tests/security/scrape_demo.py` demonstrating before/after mitigation (`45/45` `200` → `30` `200` + `15` `429` with `Retry-After`) plus Cloudflare Free plan rule design (`infra/cloudflare/cloudflare-free-plan.md`).
   - **Supply Chain / CI:** `pip-audit`, `pnpm audit`, SHA-pinned Actions, least-privilege `permissions`, Gitleaks, Semgrep, Trivy, Dependabot.

## 2. CI/CD Release Policy: Block vs. Warn

| Check | Behavior | Rationale |
| --- | --- | --- |
| Secret detected (Gitleaks) | **BLOCK** | Any committed key/token is an immediate credential exposure. |
| Fixable `CRITICAL` / `HIGH` vulnerability (`pip-audit`, `pnpm audit`, Trivy) | **BLOCK** | Actionable high-impact risk with a patch available. |
| Failing auth / credit / RLS / outbox tests (`pytest`) | **BLOCK** | Broken isolation or double-charging violates core integrity. |
| `localhost`, secret, prompt, or source map in client bundle (`scan:bundle`) | **BLOCK** | Prevents the fictional `localhost:8000` incident and IP/secret leaks. |
| Semgrep `ERROR` rules (OWASP/Python/TS) | **BLOCK** | High-confidence dangerous code pattern. |
| `MEDIUM` / `LOW` vulns, unfixed upstream advisories, Semgrep `WARNING` rules | **WARN** | Surface visibility without stalling urgent fixes; review weekly via Dependabot. |
| Deploy to production (`deploy.yml`) | **Manual approval gate** | Prevents accidental unreviewed releases. |

## 3. Answering the Assignment Question (PDF p. 5)

> **"If an AI browser agent or an unauthorized user interacts with a web application, how would you determine what they can see, what they can access, what they can extract and what controls would reduce that risk?"**

Treat an AI browser agent exactly like any curious, fast, automated client with a full DOM, JavaScript runtime, DevTools Network panel, and stored browser session:

1. **What they can see (client surface):**
   - Inspect every rendered page, HTML response, `.next/static` JS/CSS chunk, `window`/`localStorage`, and source map (if accidentally emitted).
   - Anything sent to the browser — including `NEXT_PUBLIC_*` env vars, prompt strings, pricing formulas, hidden UI fields, or admin-only client routes — must be assumed **public**.
   - *How we checked:* `web/scripts/scan-bundle.mjs` scans `src/` and built `.next/static` chunks for secrets, `service_role`, `INTERNAL_PROMPT_V1`, `localhost`, and `.map` files; `web/e2e/smoke.spec.ts` asserts rendered HTML contains no prompt or service-role markers.

2. **What they can access (authorization boundary):**
   - Ignore hidden buttons or client-side route guards — test every API endpoint, SSE stream, direct Supabase PostgREST table, and Storage object directly using: (a) no token, (b) expired/forged token, (c) User A's valid token targeting User B's UUID, and (d) User A's token claiming `role: admin` in JWT metadata.
   - *How we checked:* `api/tests/test_security_and_isolation.py` verifies `401`/`403` isolation on jobs, SSE, admin routes, and signed URLs; `supabase/migrations/202612290002_rls_and_storage.sql` denies all client writes and cross-user reads via `FORCE ROW LEVEL SECURITY` (`test_rls_postgres.py` verifies against live Postgres 17 in CI).

3. **What they can extract (bulk & inference surface):**
   - Measure paginated list endpoints, public catalogs, API error messages, response headers, and structured payloads under automated sequential requests (`tests/security/scrape_demo.py`).
   - Check whether verbose errors leak SQL/stack traces, whether JWTs appear in URLs (proxy logs/referrers), or whether sequential integer IDs allow enumeration.
   - *How we checked:* Controlled scraping test (`45` rapid requests) before/after rate limiting; UUID primary keys; sanitized 500 error envelope; SSE over `fetch()` headers instead of query-string tokens; `X-Content-Type-Options: nosniff`.

4. **Controls that reduce risk (defense in depth):**
   - **Keep IP & secrets server-only:** Prompts, pricing, orchestration, `service_role`, and JWT secret never leave `api/`. Disable production source maps.
   - **Enforce authZ at every layer:** Server-side JWT verification reading roles from DB `profiles`, object-level owner checks on every route/SSE, default-deny Postgres RLS, private Storage buckets with short-lived signed URLs (`300s` default).
   - **Throttle & detect automation:** Cloudflare Tunnel + WAF + Turnstile (noting Free-tier limits: 1 IP-only 10s rule, global Bot Fight Mode) backed by per-user and per-IP Redis sliding-window limits, pagination caps, and Prometheus security alerts (`RepeatedAuthFailures`, `AbnormalRequestVolume`, `UnexpectedAdminAction`).
   - **Prevent silent failure & supply-chain drift:** Same-origin `/api`, blocking `scan:bundle` CI gate, 60s synthetic canary, SHA-pinned Actions, dependency/SAST/image scans, and strict redaction in structured JSON logs.
   - **Honest residual risk:** A valid authenticated user or AI agent acting slowly within allowed limits *can* still read and copy data they are legitimately authorized to view. Minimize blast radius through least-privilege data exposure, watermarking/attribution where appropriate, short-lived signed links, and anomaly alerting.
