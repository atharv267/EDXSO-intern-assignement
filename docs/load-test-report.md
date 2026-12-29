# Load Test Report (k6 — 50 Concurrent Users)

> **Scope note:** This test targets the **local origin (`http://127.0.0.1:8080` / Nginx proxy)** directly and does **NOT** run through Cloudflare. Results reflect single-host Docker Compose performance, not edge latency or Cloudflare rate limits.
>
> **Honesty notice:** Docker Desktop daemon was not running on the host when Phase 7 was prepared, so **neither the baseline nor the tuned k6 run has been executed yet**. No metrics are invented below.

## 1. Test Environment (Measured)

| Property | Value |
| --- | --- |
| CPU | AMD Ryzen 7 6800HS with Radeon Graphics (8 cores / 16 logical processors) |
| RAM | 15.24 GB |
| OS | Microsoft Windows 11 Home Single Language (`10.0.26300`) |
| Docker Engine / Compose | `29.4.3` / `v5.1.3` (daemon stopped during Phase 7) |
| k6 Image (pinned) | `grafana/k6:2.4.0` |
| API / Proxy / DB / Redis | `python:3.12-slim-trixie` (uvicorn 1 worker baseline), `nginx:stable-alpine3.24-perl`, `postgres:17-alpine3.25`, `redis:7.2.17-alpine3.22` |
| Load Script | `tests/load/generate.js` (`50` constant VUs, `60s` duration, `0.5s` think time) |

## 2. How to Reproduce (Baseline → Tune → Rerun)

1. Start Docker Desktop, then boot the **baseline** stack + observability:
   ```powershell
   .\scripts\dev.ps1 up
   ```
2. Mint synthetic test-user JWTs (seeded fictional users with sufficient credits) and export them to `$env:TEST_TOKENS` (comma-separated).
3. Save the **baseline** BEFORE tuning:
   ```powershell
   .\tests\load\run.ps1 -Label baseline -TestTokens $env:TEST_TOKENS
   ```
4. Inspect `tests/load/results/baseline.json`, Prometheus queue depth (`edxso_job_queue_length`), and API latency p95/p99 to confirm what broke first.
5. Apply the candidate tuned overlay (`tests/load/docker-compose.tuned.yml`):
   ```powershell
   docker compose -f infra/docker-compose.yml -f tests/load/docker-compose.tuned.yml --env-file .env up -d
   .\tests\load\run.ps1 -Label tuned -TestTokens $env:TEST_TOKENS
   ```
6. Paste the real measured JSON summaries into Section 3 below and commit.

## 3. Baseline vs. Tuned Results

| Metric | Baseline (Untuned) | Tuned Overlay | Notes |
| --- | --- | --- | --- |
| Throughput (`req/s`) | `not tested` | `not tested` | Pending Docker Desktop startup |
| Response time p50 (`ms`) | `not tested` | `not tested` | Pending |
| Response time p95 (`ms`) | `not tested` | `not tested` | Threshold: `< 2000ms` |
| Response time p99 (`ms`) | `not tested` | `not tested` | Pending |
| Accepted `202` count | `not tested` | `not tested` | Pending |
| Rate-limited `429` count | `not tested` | `not tested` | Baseline defaults: 5/min/user, 15/min/IP |
| Server `5xx` error rate | `not tested` | `not tested` | Threshold: `< 5%` |
| Peak queue length / outbox depth | `not tested` | `not tested` | Check Grafana panel 8 |
| What broke first | `not tested` | `not tested` | Fill from real baseline evidence only |

## 4. Hypotheses to Verify Once Executed (NOT Measured Findings)

- **Rate limiter:** With default `RATE_LIMIT_GENERATE_PER_MIN_IP=15`, 50 VUs from a single local IP will immediately see `429` responses after the first 15 requests/minute — expected protective behavior, not a crash.
- **Single uvicorn worker & DB pool:** Under 50 concurrent uploads, 1 uvicorn worker + `pool_size=10` may queue requests during multipart upload and disk I/O. The tuned overlay bumps uvicorn to 2 workers, Celery worker concurrency from 2→4, and container CPU/memory limits for an apples-to-apples rerun.
