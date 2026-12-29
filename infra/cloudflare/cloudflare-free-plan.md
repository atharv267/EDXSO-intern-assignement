# Cloudflare Free Plan Edge Configuration & Limits

> Verified against `developers.cloudflare.com` on `2026-12-29`. Free plan only — no paid add-ons or payment method required.

## 1. Free Plan Quotas & Constraints

| Feature | Free Plan Limit | Design Impact |
| --- | --- | --- |
| **Cloudflare Tunnel** | Free | Hides origin IP; only `proxy:8080` is reachable via tunnel. Grafana/Prometheus/Postgres/Redis are never exposed. |
| **WAF Custom Rules** | **5 rules max** per zone (draft/inactive count); no regex; no `Log` action | Keep rules focused on high-signal blocks/challenges (`Block`, `Managed Challenge`, `Skip`). |
| **WAF Rate Limiting Rules** | **1 rule max** per zone, **IP-only** key, short window (~10s) | Cannot key by `user_id`, cookie, header, or JA4. Use it only as a coarse edge burst brake; rely on API + Redis sliding-window limits for per-user and per-minute enforcement. |
| **Bot Fight Mode** | Global toggle only; **cannot be skipped per path** via WAF custom rules; no bot scores | Runs outside the Ruleset Engine. Be careful: enabling it globally can challenge API clients, webhooks, or external uptime monitors. Our Playwright synthetic canary runs on the internal Docker network against `proxy:8080` so it is unaffected. |
| **Turnstile** | Unlimited verifications, 20 widgets, 10 hostnames/widget, 7-day analytics; branding required; no any-hostname widgets | Deployed on auth and generate forms with **server-side verification** (`api/app/security/turnstile.py`), failing closed when `TURNSTILE_ENABLED=true`. |

## 2. Recommended Free-Tier Rule Allocation (5/5 Custom Rules + 1/1 Rate Limit)

1. **Custom Rule 1 (`Block`):** Block direct requests to internal/hidden paths (`starts_with(http.request.uri.path, "/metrics")` or `contains(http.request.uri.path, "/.env")` or `contains(http.request.uri.path, "/.git")`).
2. **Custom Rule 2 (`Block`):** Block unexpected HTTP methods on `/api/*` (`not http.request.method in {"GET" "POST" "OPTIONS" "HEAD"}`).
3. **Custom Rule 3 (`Managed Challenge`):** Challenge requests to `/api/demo/catalog` with empty `User-Agent` header.
4. **Custom Rule 4 (`Managed Challenge`):** Challenge non-browser requests hitting `/login` without a standard referer/user-agent pattern.
5. **Custom Rule 5 (`Block`):** Block oversized bodies or unexpected hostnames not matching the exact studio hostname.
6. **Rate Limiting Rule 1 (1/1 IP-only, 10s window):** On `POST /api/generate`, block/challenge if a single client IP sends **> 10 requests in 10 seconds** (mitigation timeout: 10s–60s).

## 3. What the Edge Cannot Stop

- **Low-and-slow credentialed scraping** spaced beneath the 10-second IP window (or across distributed residential proxy IPs).
- **Authenticated authorization bugs (IDOR/BOLA)** where User A uses a valid session to ask for User B's job ID or Storage file.
- **Business-logic abuse** (credit double-spending, replay without `Idempotency-Key`, tampered form fields).
- **Origin-level leaks** (source maps, leaked `service_role` keys, prompts/pricing in JS chunks, `http://localhost:8000/api` client regressions).
- **Volumetric abuse from a compromised legitimate account** — compensated by API per-user Redis rate limits (`RATE_LIMIT_GENERATE_PER_MIN_USER=5`), Turnstile, pagination caps (`limit <= 20` on `/api/demo/catalog`), and Prometheus alerts (`AbnormalRequestVolume`, `RepeatedAuthFailures`).
