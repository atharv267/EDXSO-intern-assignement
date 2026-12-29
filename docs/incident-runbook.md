# Incident Response Runbook

> Linked directly from Prometheus / Alertmanager rules (`infra/observability/prometheus/alerts.yml` and `security_alerts.yml`). All log queries use pseudonymous UUIDs (`request_id`, `job_id`, `user_id`) — never log or paste bearer tokens, passwords, or personal emails into incident tickets.

## General 6-Step Response Flow

1. **Triage (0–5 min):** Confirm the alert in Prometheus (`http://127.0.0.1:9090/alerts`) and check Grafana (`http://127.0.0.1:3001`). Determine scope: frontend-only, API, worker/Redis, DB, or active abuse.
2. **Contain:** Stop further impact (rollback bad release via `./scripts/rollback.sh`, tighten rate limit, enable Cloudflare `Under Attack` / challenge if edge flood, or pause job intake).
3. **Preserve Evidence:** Export alert payload, relevant Loki JSON logs (filtered by `request_id`/`job_id`), `docker compose ps`, deployed `IMAGE_TAG` from `.deploy_history`, and read-only SQL snapshots of `audit_events` / affected `jobs` **before** restarting containers or pruning logs.
4. **Remediate:** Fix root cause in a branch (never hot-patch inside running containers), run full CI security & regression gates (`scan:bundle`, `pytest`, audits).
5. **Recover:** Deploy new versioned tag (`./scripts/deploy.sh <tag>`), pass smoke tests, run reconciler dry-run + live if stuck jobs exist, confirm alerts resolve to green.
6. **Communicate:** Share concise status update (what broke, user impact, credit refund status, ETA, next update time) and write a blameless postmortem for any P0/P1 outage.

---

## Alert-Specific Playbooks

### <a id="synthetic-generate-failed"></a>`SyntheticGenerateFailed` (Critical)
- **Meaning:** The 60s Playwright canary failed to load Studio cleanly, detected a `localhost:8000` reference, or did not receive HTTP `202` on `POST /api/generate`. Server 5xx alerts may stay silent!
- **Triage:** Check canary logs (`docker compose logs --tail=50 canary`) and open `http://127.0.0.1:8080` in DevTools Network tab.
- **Contain:** Roll back immediately (`./scripts/rollback.sh` or `.\scripts\rollback.ps1`). If running the safe incident demo overlay, stop it (`./scripts/reproduce_incident.sh stop`).
- **Preserve evidence:** Save canary JSON error output and active `.deploy_history` entry.
- **Remediate:** Run `cd web && pnpm run scan:bundle` to locate the offending chunk; verify same-origin `/api` proxy routing.
- **Recover:** Confirm `edxso_synthetic_generate_success == 1` on next 60s cycle and run credit reconciliation for any failed jobs in the window.

### <a id="api-high-error-rate"></a>`ApiHighErrorRate` (Critical)
- **Meaning:** FastAPI 5xx error ratio exceeded 5% over 5 minutes.
- **Triage:** Inspect Loki logs filtered by `level="ERROR"` and check `/api/health/ready`.
- **Contain:** If tied to a recent deploy, run `./scripts/rollback.sh`.
- **Preserve evidence:** Save failing `request_id` values and DB/Redis container logs before restart.
- **Remediate / Recover:** Fix underlying exception or DB/storage outage; confirm 5xx ratio returns `< 1%`.

### <a id="queue-backlog"></a>`QueueBacklogOrOldestJobHigh` (Warning)
- **Meaning:** Queued jobs > 25, oldest queued job > 180s, or pending `job_outbox` rows > 10.
- **Triage:** Check `redis`, `worker`, and `beat` health (`docker compose ps`) and inspect outbox retry errors.
- **Contain / Remediate:** Restart unhealthy Redis/worker/beat. Remember committed jobs remain safe in `job_outbox` and dispatch automatically once Redis recovers.
- **Recover:** Verify `edxso_outbox_pending_count` drains to `0` and queue age normalizes.

### <a id="worker-unhealthy"></a>`WorkerUnhealthy` (Critical)
- **Meaning:** No fresh worker heartbeat in Redis for > 1 minute.
- **Triage:** Check `docker compose logs worker` for OOM kills, crashes, or Redis disconnects.
- **Contain / Recover:** Restart `worker` (`docker compose restart worker`), wait for `edxso_worker_healthy == 1`. Confirm Beat reconciler releases credits for any abandoned `running` jobs and logs `job.reconciled` to `audit_events`.

### <a id="credit-reservations"></a>`OutstandingCreditReservationsHigh` (Warning)
- **Meaning:** Total reserved credits exceed 500 for 5 minutes.
- **Triage:** Run read-only dry-run reconciliation via `POST /api/admin/reconcile?dry_run=true` (admin JWT required) and inspect stuck jobs.
- **Recover:** Verify worker/reconciler health; trigger live reconcile only after confirming stuck jobs are genuinely orphaned.

### <a id="repeated-auth-failures"></a>`RepeatedAuthFailures` (Security Warning)
- **Meaning:** > 10 HTTP 401/403 responses in 5 minutes (possible probing, expired token loop, or IDOR/BOLA attempts).
- **Triage:** Inspect `edxso_auth_failures_total` by `reason` (`missing_token`, `invalid_token`, `job_ownership_denied`, `admin_required`) and query `audit_events` for `auth.admin_denied`.
- **Contain:** Block abusive IP at Cloudflare WAF custom rule if external; revoke compromised session/account in Supabase Auth if credentialed.
- **Preserve evidence:** Snapshot matching `audit_events` and Nginx JSON access logs before rotation.

### <a id="abnormal-volume"></a>`AbnormalRequestVolume` (Security Warning)
- **Meaning:** Request rate > 20 req/s or > 15 rate-limit rejections in 5 minutes (scraping or automated flood).
- **Triage:** Check `edxso_rate_limit_hits_total` by `scope` (`demo_catalog_ip`, `generate_user`, `generate_ip`).
- **Contain:** Lower API rate-limit env vars if needed, enable Cloudflare challenge / tighten the Free-tier IP rate-limit rule on the targeted path.

### <a id="unexpected-admin-action"></a>`UnexpectedAdminAction` (Security Warning)
- **Meaning:** Privileged admin mutation (e.g., `reconcile.trigger`) ran.
- **Triage:** Check `audit_events` for `actor_id`, `action`, `request_id`, and `metadata`.
- **Contain:** If unauthorized, immediately revoke the account in Supabase Auth, demote `profiles.role` to `'user'` via DB admin, rotate server secrets if compromise suspected, and initiate security review.
