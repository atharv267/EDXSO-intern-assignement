# Threat Model (STRIDE)

> Fictional application for EDXSO DevSecOps & Product Security Intern assignment. Risk levels are initial pre-test estimates and will be updated with real test evidence in `security/findings.md` during Phase 6.

## 1. Security Objectives

1. **Financial / Credit Integrity:** No double-charging, no negative balance, no permanent loss of credits on failed/abandoned jobs.
2. **Confidentiality & Tenant Isolation:** User A cannot read User B's jobs, ledger, profile, or private Storage files through the API or directly via Supabase.
3. **IP Protection:** Prompt templates, pricing rules, internal hostnames, source maps, and server-only keys never reach client bundles or API responses.
4. **Availability & Observability:** Client-side misconfigurations (e.g., `http://localhost:8000/api`) are caught automatically within 5 minutes; Redis outages do not drop committed jobs.
5. **Abuse Resistance:** High-rate scraping, credentialed automation, and DoS-like job flooding are throttled and alerted within free-tier constraints.

## 2. Threat Matrix

| ID | STRIDE | Asset | Threat Scenario | Likelihood | Impact | Initial Risk | Planned Controls | Verification / Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | Spoofing | API / Auth | Forged, expired, or unsigned JWT accepted by API | Medium | Critical | High | Server-side JWT signature, `exp`, `aud` verification; fail-closed | Phase 2 `pytest` auth tests |
| T2 | Tampering | Credits / DB | User modifies own balance, role, or job status via PostgREST/API | Medium | Critical | High | RLS default-deny; no client write policies; DB triggers & `CHECK (balance >= 0)` | Phase 2/6 cross-user & direct RLS tests |
| T3 | Tampering | Jobs / Credits | Race condition or duplicate click causes double charge or free jobs | High | High | High | `Idempotency-Key` unique constraint, `SELECT ... FOR UPDATE`, single DB txn, `unique(job_id, entry_type)` ledger | Phase 2 concurrency & replay `pytest` |
| T4 | Repudiation | Admin / Jobs | Unauthorized or unlogged manual refunds / status changes | Medium | High | Medium | `audit_events` append-only table, structured JSON logs with `request_id`/`user_id`/`job_id`, `UnexpectedAdminAction` alert | Phase 5 alert & audit log check |
| T5 | Info Disclosure | Web Bundle / API | Secrets, `service_role`, internal URLs, source maps, or prompt templates leaked to browser | Medium | Critical | High | Server-only domain modules, `productionBrowserSourceMaps: false`, strict env split, CI bundle scan | Phase 3/6 `scan_bundle.py` + CI gate |
| T6 | Info Disclosure | Storage / Jobs | User A guesses/accesses User B's job ID or Storage URL (BOLA/IDOR) | High | High | High | Owner/admin check on every job/SSE route, private Storage buckets, short-lived signed URLs, UUID paths | Phase 2/6 cross-user API & Storage tests |
| T7 | Info Disclosure | Logs | Bearer tokens, passwords, or PII leaked into Loki/stdout logs | Medium | High | Medium | Explicit structured log schema using pseudonymous UUIDs only; test/review log output | Phase 5 log inspection |
| T8 | DoS / Loss | Queue / Redis | Redis outage drops committed jobs or worker crash strands reserved credits | Medium | High | High | Transactional `job_outbox`, `acks_late=True`, bounded retries w/ jitter, Beat reconciler releasing stale jobs | Phase 2 fault-injection `pytest` |
| T9 | DoS / Abuse | API / Demo Catalog | Automated scraping or job flooding exhausts credits/capacity | High | Medium | High | Cloudflare WAF + Bot Fight Mode + Turnstile + Redis per-user & per-IP API rate limits + pagination caps | Phase 6 controlled scraping test (before/after) |
| T10 | Tampering | Upload pipeline | Malicious/oversized file masquerading as PNG/JPEG uploaded to Storage | Medium | Medium | Medium | Magic-byte content check, allowlist MIME/extensions, size limit, private bucket, `X-Content-Type-Options: nosniff` | Phase 2 upload validation `pytest` |
| T11 | Elevation | CI/CD & Supply Chain | Compromised third-party Action, vulnerable dependency, or committed secret | Medium | Critical | High | SHA-pinned Actions, least-privilege `permissions`, Gitleaks, `pip-audit`, `pnpm audit`, Semgrep, Trivy, Dependabot, manual deploy approval | Phase 6 CI workflow & scan outputs |
| T12 | Availability / Silent Outage | Frontend Deploy | Regression ships `http://localhost:8000/api` (fictional incident); server error alerts stay silent | High | Critical | High | Same-origin `/api` proxy, CI `localhost` bundle check, Playwright synthetic canary alerting in <5m | Phase 5 `reproduce_incident` script & alert |

## 3. Edge vs Origin Responsibility (Free-Tier Reality)

| Threat | Cloudflare Free Can Help? | Reason / Gap | Origin Compensation |
| --- | --- | --- | --- |
| Volumetric L3/L4/basic bot flood | Yes (partially) | DDoS + Bot Fight Mode toggle | Origin not directly internet-exposed (Tunnel) |
| API credentialed scraping | No | Free plan has 1 IP-only rate limit rule (~10s window), no bot scores, no per-user key | Per-user + per-IP Redis rate limits, pagination caps, alerts |
| Synthetic canary blocked by Bot Fight Mode | Risk | Bot Fight Mode cannot be skipped per path on Free plan | Canary targets internal proxy (or documented trade-off if external) |
| IDOR / BOLA / Role escalation | No | Edge does not understand app ownership or DB roles | JWT + RBAC + object-level checks + Postgres RLS |
| Prompt / pricing / source-map leaks | No | Edge forwards legitimate origin responses | Server-side domain logic, build-time bundle scan, CI gates |

## 4. Residual Risks (Tracked in `docs/limitations.md`)

- Low-and-slow distributed scraping via residential IPs using valid authenticated accounts cannot be completely prevented on free tiers.
- Single-host Docker Compose deployment is not multi-region HA.
- Simulated video generation does not exercise real GPU inference queues, LLM prompt-injection attacks on third-party video APIs, or media transcoding CVEs (noted explicitly as out of scope for the simulation).
