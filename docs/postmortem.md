# Incident Postmortem: Production Frontend Calling `http://localhost:8000/api`

> **Classification:** Blameless postmortem for the fictional incident in the EDXSO DevSecOps & Product Security Intern assignment (PDF p.1). All times are **IST**. No individual is blamed; analysis focuses on system safeguards, detection gaps, and corrective actions.

## 1. Summary

On a Friday morning at **10:05 IST**, a manual frontend deployment shipped a production build configured to call `http://localhost:8000/api` instead of a same-origin `/api` path. Sign-ups continued to succeed because authentication talked directly to the auth provider, but every **Generate Video** click failed inside users' browsers while credits remained deducted. Because those failed requests never reached the backend, server-side error-rate alerts stayed silent. The issue was first reported by a customer over WhatsApp at **12:40 IST** (2 hours 35 minutes after deployment), diagnosed at **13:30 IST**, and rolled back manually at **14:10 IST**. Total customer-facing outage: **4 hours 5 minutes**, with **312 failed generations** awaiting idempotent credit refunds.

## 2. Impact

| Dimension | Measured / Stated Impact |
| --- | --- |
| Outage window | `10:05 IST` – `14:10 IST` (**4h 05m**) |
| Time to detect (TTD) | `2h 35m` (customer report via WhatsApp at `12:40 IST`, not automated alerting) |
| Time to diagnose | `50m` (`12:40 IST` → `13:30 IST`) |
| Time to restore (TTR) | `40m` (`13:30 IST` → `14:10 IST`, manual rollback) |
| User-facing failures | **312 failed video generations** (fictional incident count) |
| Financial / credit impact | Credits were deducted/reserved without delivering videos; refunds still outstanding |
| Secondary impact | Sign-ups continued normally, pulling new users directly into a broken core workflow and eroding trust |
| Security / data impact | No unauthorized data access or secret leak identified in the incident timeline |

## 3. Timeline (IST)

| Time (IST) | Event |
| --- | --- |
| `10:05` | New frontend version is deployed manually on a Friday morning with API base URL pointing to `http://localhost:8000/api`. |
| `10:20` | Sign-ups continue working, but every **Generate Video** click fails in the browser. Credits are still deducted. |
| `12:40` | First customer complaint arrives via WhatsApp (**2h 35m** after deploy). |
| `13:30` | Developer inspects the live frontend and discovers it is calling `http://localhost:8000/api`. |
| `14:10` | Previous frontend version is restored manually. **312 generations failed**; credits have not yet been refunded. |

## 4. Root Cause Analysis

Three contributing system flaws combined to turn a configuration mistake into a 4-hour outage:

1. **Client-side API host configuration (Direct trigger):** The frontend relied on an absolute build-time API origin instead of relative same-origin `/api/*` routing. A local development URL (`http://localhost:8000/api`) entered the production build.
2. **Unsafe credit accounting coupling (Impact multiplier):** Credits were deducted eagerly instead of using an atomic `reserve → capture (on success) | release (on failure)` ledger backed by a reconciler. When requests failed or jobs stalled, credits remained charged.
3. **Lack of automated release gates and synthetic checks (Detection & prevention gap):**
   - Manual deployment bypassed CI checks, bundle scans, smoke tests, and approval workflows.
   - No post-deploy check verified that built JavaScript assets were free of `localhost` URLs.
   - Monitoring observed server metrics only. Because browsers calling `localhost:8000` never hit the backend, server 5xx and latency alerts remained green throughout the outage.

### Five Whys Summary
1. *Why did Generate Video fail for 4 hours?* Because the frontend called `http://localhost:8000/api` in users' browsers.
2. *Why wasn't that blocked before deploy?* Because the frontend was deployed manually without a build-time bundle scan or smoke test.
3. *Why didn't alerts fire between 10:05 and 12:40?* Because alerts only watched server-side errors, and failed browser requests never reached the server.
4. *Why were credits still lost on failed generations?* Because deduction happened without a `reserve → capture | release` ledger and automated stale-job reconciliation.
5. *Why did rollback take 40 minutes after diagnosis?* Because no versioned, one-command rollback script with automated smoke verification was documented and rehearsed.

## 5. Detection Gap

| Signal | What Happened During Incident | Why It Missed |
| --- | --- | --- |
| API 5xx error rate | Stayed near 0% | Requests died inside user browsers (`ERR_CONNECTION_REFUSED` to `localhost:8000`). |
| API request volume | Dropped silently for `/api/generate` | No alert monitored unexpected zero-traffic drops or synthetic journey failures. |
| Auth sign-ups | Remained normal | Masked the outage in casual dashboard checks. |
| Synthetic browser canary | **Did not exist** | Adding a 60s Playwright canary closes this gap to **< 3–5 minutes**. |

## 6. Corrective Actions (5+ Actions with Owner & Priority)

| # | Priority | Action | Owner | Repo Control / Status |
| --- | --- | --- | --- | --- |
| A1 | **P0** | Move frontend to same-origin relative `/api/*` paths behind reverse proxy; remove configurable backend origins from client code. | Frontend Lead | Implemented (`web/src/lib/api-client.ts`, `infra/proxy/nginx.conf`). |
| A2 | **P0** | Add blocking CI bundle scan that fails build if `src/` contains `localhost`/`127.0.0.1` or `.next/static` contains `localhost:8000`, secrets, prompts, or source maps. | DevSecOps | Implemented (`web/scripts/scan-bundle.mjs`, `web/Dockerfile`, `.github/workflows/ci.yml`). |
| A3 | **P0** | Deploy a 60-second Playwright synthetic canary that loads Studio, verifies no `localhost:8000` calls, clicks Generate Video, asserts `202`, and fires `SyntheticGenerateFailed` (`for: 2m`). | SRE / On-call | Implemented (`infra/observability/canary/`, `alerts.yml`). |
| A4 | **P0** | Implement atomic `reserve → capture | release` append-only credit ledger with unique constraints, transactional outbox, and scheduled reconciler releasing stale jobs automatically. | Backend Lead | Implemented (`supabase/migrations/`, `api/app/domain/jobs.py`, `reconciler.py`). |
| A5 | **P1** | Replace manual deploys with versioned image tags, automated smoke tests, automatic rollback on smoke failure, one-command rollback script, and manual approval environment gate. | Platform / DevOps | Implemented (`scripts/deploy.*`, `scripts/rollback.*`, `.github/workflows/deploy.yml`). |
| A6 | **P1** | Restrict Friday / high-risk manual releases; require PR review + green CI security checks before any deploy. | Engineering Manager | Policy + GitHub branch protection / `production` env approval. |
| A7 | **P2** | Reconcile and idempotently refund the 312 failed generations using the verified SQL procedure in Section 7; notify affected users via support channel. | Backend + Support | Ready below (run in staging dry-run first). |

## 7. Practical Plan to Identify & Idempotently Refund the 312 Failed Generations

> These queries match the repository's actual schema (`jobs`, `credit_accounts`, `credit_ledger`, `audit_events`). Execute **Step 1** (read-only audit) first, review the exact row count (`312` expected), then run **Step 2** inside a single transaction. Running Step 2 multiple times is safe because `uq_ledger_job_entry_type` guarantees at most one `refund` row per `job_id` and `idempotency_key` (`incident-refund:<job_id>`) prevents duplicate credits.

### Step 1: Identify affected jobs and users (read-only)
```sql
-- Incident window: 2026-XX-XX 10:05 IST (04:35 UTC) to 14:15 IST (08:45 UTC)
-- Replace :win_start and :win_end with exact UTC incident timestamps.
SELECT
  j.id            AS job_id,
  j.user_id,
  j.status,
  j.credit_cost,
  j.created_at,
  count(cl.id) FILTER (WHERE cl.entry_type = 'reserve') AS reserves,
  count(cl.id) FILTER (WHERE cl.entry_type = 'capture') AS captures,
  count(cl.id) FILTER (WHERE cl.entry_type IN ('release', 'refund')) AS already_refunded
FROM public.jobs j
LEFT JOIN public.credit_ledger cl ON cl.job_id = j.id
WHERE j.created_at BETWEEN :'win_start'::timestamptz AND :'win_end'::timestamptz
  AND j.status IN ('failed', 'abandoned', 'queued')
GROUP BY j.id, j.user_id, j.status, j.credit_cost, j.created_at
HAVING count(cl.id) FILTER (WHERE cl.entry_type IN ('reserve', 'capture')) > 0
   AND count(cl.id) FILTER (WHERE cl.entry_type IN ('release', 'refund')) = 0
ORDER BY j.created_at ASC;
```

### Step 2: Dry-run summary (total users, jobs, credits)
```sql
WITH affected AS (
  SELECT j.id AS job_id, j.user_id, j.credit_cost
  FROM public.jobs j
  WHERE j.created_at BETWEEN :'win_start'::timestamptz AND :'win_end'::timestamptz
    AND j.status IN ('failed', 'abandoned')
    AND EXISTS (
      SELECT 1 FROM public.credit_ledger r
      WHERE r.job_id = j.id AND r.entry_type IN ('reserve', 'capture')
    )
    AND NOT EXISTS (
      SELECT 1 FROM public.credit_ledger x
      WHERE x.job_id = j.id AND x.entry_type IN ('release', 'refund')
    )
)
SELECT
  count(*)            AS jobs_to_refund,
  count(DISTINCT user_id) AS affected_users,
  coalesce(sum(credit_cost), 0) AS total_credits_to_refund
FROM affected;
```
*For legacy incidents where the failure happened in the browser before reaching `jobs`, cross-reference client-side analytics / billing gateway charge records with the same `idempotency_key` scheme (`incident-refund:<charge_or_job_id>`) before running the batch insert.*

### Step 3: Idempotent batch refund inside one transaction
```sql
BEGIN;

WITH to_refund AS (
  SELECT j.id AS job_id, j.user_id, j.credit_cost
  FROM public.jobs j
  WHERE j.created_at BETWEEN :'win_start'::timestamptz AND :'win_end'::timestamptz
    AND j.status IN ('failed', 'abandoned')
    AND EXISTS (
      SELECT 1 FROM public.credit_ledger r
      WHERE r.job_id = j.id AND r.entry_type IN ('reserve', 'capture')
    )
    AND NOT EXISTS (
      SELECT 1 FROM public.credit_ledger x
      WHERE x.job_id = j.id AND x.entry_type IN ('release', 'refund')
    )
  FOR UPDATE OF j
),
inserted_ledger AS (
  INSERT INTO public.credit_ledger (
    user_id, job_id, entry_type, amount, reason, idempotency_key
  )
  SELECT
    tr.user_id,
    tr.job_id,
    'refund',
    tr.credit_cost,
    'Incident postmortem refund: frontend localhost:8000 outage',
    'incident-refund:' || tr.job_id::text
  FROM to_refund tr
  ON CONFLICT (idempotency_key) WHERE idempotency_key IS NOT NULL DO NOTHING
  RETURNING user_id, job_id, amount
),
credited AS (
  UPDATE public.credit_accounts ca
  SET balance = ca.balance + sub.refund_total,
      updated_at = now()
  FROM (
    SELECT user_id, sum(amount) AS refund_total
    FROM inserted_ledger
    GROUP BY user_id
  ) sub
  WHERE ca.user_id = sub.user_id
  RETURNING ca.user_id, sub.refund_total
)
INSERT INTO public.audit_events (
  actor_id, actor_role, action, target_type, target_id, request_id, metadata
)
SELECT
  NULL,
  'incident-reconciler',
  'credit.incident_refund',
  'user',
  c.user_id::text,
  'postmortem-localhost-8000',
  jsonb_build_object('refund_total', c.refund_total)
FROM credited c;

-- Verify counts match Step 2 before switching ROLLBACK -> COMMIT!
COMMIT;
```

### Step 4: Post-refund verification & user communication
- Re-run **Step 2**: `jobs_to_refund` must equal `0`.
- Re-running **Step 3** must insert `0` rows into `credit_ledger` and `audit_events`.
- Send affected users (using pseudonymous IDs resolved inside the authorized support tool, never logged in Loki/app logs) a concise notice confirming their exact credit count was restored.

## 8. Controls That Would Have Prevented or Shortened the Incident

- **Prevented completely:** Same-origin `/api` proxy routing (A1) + blocking `scan-bundle.mjs` CI gate & Dockerfile build check (A2) + banning unreviewed manual deploys (A5/A6).
- **Shortened detection from 2h 35m → ~3m:** 60s Playwright synthetic canary + `SyntheticGenerateFailed` alert (A3).
- **Eliminated credit loss:** Atomic `reserve → capture | release` ledger + Beat reconciler (A4).
- **Shortened recovery from 40m → < 2m:** Tested `scripts/rollback.sh` with previous versioned image tag (A5).
