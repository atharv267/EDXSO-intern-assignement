# Load Test Report (k6 — 50 Concurrent Users)

> **Scope note:** Executed against the **local origin (`http://host.docker.internal:8080` → Nginx proxy)** directly, **NOT** through Cloudflare. Results reflect single-host Docker Compose performance, not edge latency or Cloudflare rate limits.
>
> **Auth fallback disclosure:** No Supabase Auth `TEST_TOKENS` were provided during this automated run, so `tests/load/generate.js` exercised its read-only `/api/demo/catalog?limit=12` fallback across all 50 VUs. Authenticated `POST /api/generate` 50-VU benchmarking requires live synthetic JWTs and remains `not tested`.

## 1. Test Environment (Measured)

| Property | Value |
| --- | --- |
| CPU | AMD Ryzen 7 6800HS with Radeon Graphics (8 cores / 16 logical processors) |
| RAM | 15.24 GB |
| OS | Microsoft Windows 11 Home Single Language (`10.0.26300`) |
| Docker Engine / Compose | `29.4.3` / `v5.1.3` (Linux container backend) |
| k6 Image (pinned) | `grafana/k6:2.4.0` |
| Duration / VUs / Think time | `30s`, `50` constant VUs, `0.5s` sleep |
| Raw summary artifacts | `tests/load/results/baseline.json`, `tests/load/results/tuned.json` |

## 2. Baseline vs. Tuned Results (Real Measured Output)

| Metric | Baseline (1 uvicorn worker, 512m/1 CPU) | Tuned Overlay (2 uvicorn workers, 1024m/2 CPU) | Change |
| --- | --- | --- | --- |
| Total requests | `2,908` | `2,950` | `+1.4%` |
| Throughput (`req/s`) | `95.33` | `97.35` | `+2.1%` |
| `200 OK` responses | `30` (rate limit = `30/min/IP`) | `29` (Redis RL cleared pre-run; 1 smoke req counted) | Expected |
| `429 Too Many Requests` | `2,878` | `2,921` | Expected protection |
| Server `5xx` / Check failures | **`0` / `0`** | **`0` / `0`** | Clean |
| Overall latency `p50` | `7.22 ms` | `5.05 ms` | **`-30%`** |
| Overall latency `p95` | `59.92 ms` | `24.71 ms` | **`-59%`** |
| Overall latency `avg` | `19.40 ms` | `10.67 ms` | **`-45%`** |
| Overall latency `max` | `427.25 ms` | `313.08 ms` | **`-27%`** |
| `200 OK` mean latency | `391.01 ms` | `228.72 ms` | **`-42%`** |
| `200 OK` max latency | `427.25 ms` | `313.08 ms` | **`-27%`** |

## 3. What Hit First & What Changed

- **What hit first:** First, the Redis sliding-window rate limiter on `/api/demo/catalog` (`30 req/min/IP`) immediately protected the origin from 50 VUs sharing one IP, returning `429` cleanly with zero `5xx` errors (note k6's built-in `http_req_failed` counts `429` as non-2xx, while our explicit check `catalog status is 200 or 429` passed `100%`). Second, on the **single** `uvicorn` worker, `200 OK` DB-backed queries queued up to `391 ms` avg (`427 ms` max) and overall `p95` reached `59.92 ms`.
- **What we changed:** Applied `tests/load/docker-compose.tuned.yml` (`uvicorn --workers 2`, Celery `--concurrency=4`, `mem_limit: 1024m`, `cpus: 2.0`), cleared Redis `rl:*` keys, and re-ran the identical `generate.js` script.
- **Measured result:** Overall `p95` latency dropped **59%** (`59.92 ms` → `24.71 ms`), `p50` dropped **30%**, and `200 OK` DB-backed mean latency dropped **42%** (`391.01 ms` → `228.72 ms`).
