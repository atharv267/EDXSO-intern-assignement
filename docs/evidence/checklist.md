# Visual Evidence Checklist (To Capture Yourself)

> Per the assignment rules, **never fabricate screenshots or recordings**. Capture the items below directly from your running stack and place them under `docs/evidence/` (or link a public view-only folder in your submission form).

## Part A — DevOps & Monitoring
- [ ] `docs/evidence/01-architecture.png` — System architecture diagram (from `docs/architecture.mmd`)
- [ ] `docs/evidence/02-compose-ps.png` — Output of `docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env ps` showing all services healthy
- [ ] `docs/evidence/03-studio-job-flow.png` (or short video) — Submitting a synthetic product image in Studio and watching live SSE progress reach `succeeded` (plus credits ledger `reserve` → `capture`)
- [ ] `docs/evidence/04-deploy-rollback.png` — Terminal capture of `scripts/deploy.ps1` followed by `scripts/rollback.ps1` passing smoke tests
- [ ] `docs/evidence/05-grafana-dashboard.png` — Live Grafana overview dashboard (`http://127.0.0.1:3001`) showing traffic, latency, queue, worker health, and logs
- [ ] `docs/evidence/06-alert-firing.png` (or short video) — Run `scripts/reproduce_incident.ps1 -Action start`, wait ~3 minutes, capture `SyntheticGenerateFailed` **FIRING** in Prometheus (`http://127.0.0.1:9090/alerts`) and Alertmanager (`http://127.0.0.1:9093`), then run `-Action stop` to show recovery
- [ ] `docs/evidence/07-load-test-before-after.png` — Saved k6 `baseline.json` vs `tuned.json` summaries and updated `docs/load-test-report.md`

## Part B — Security & IP Protection
- [ ] `docs/evidence/08-trust-boundaries.png` — Trust-boundary diagram (from `docs/trust-boundaries.mmd`)
- [ ] `docs/evidence/09-risk-heatmap.png` — Visual risk assessment heatmap (from `security/risk-heatmap.mmd`)
- [ ] `docs/evidence/10-ci-security-checks.png` — Green GitHub Actions run showing Gitleaks, `pytest` (incl. live Postgres 17 RLS), `pip-audit`, `pnpm audit`, `scan:bundle`, Semgrep, and Trivy
- [ ] `docs/evidence/11-devtools-leak-check.png` — Browser DevTools Sources + Network tabs confirming zero `.js.map` source maps, zero `service_role` keys, and relative `/api/*` calls
- [ ] `docs/evidence/12-lighthouse.png` — Chrome DevTools Lighthouse report on Studio and Login pages (desktop + mobile)
- [ ] `docs/evidence/13-cloudflare-rules.png` *(if free Cloudflare zone attached)* — Tunnel healthy status, WAF custom rules, 1 rate-limit rule, Turnstile widget

## Final Submission Check
- [ ] Set GitHub repository visibility to **Public** (or view-only per submission form)
- [ ] Fill in the **Independently Verified By Candidate** column in `AI_USAGE.md`
- [ ] Confirm `.env` and `.deploy_history` are NOT committed (`git status` clean)
- [ ] Confirm all submission links are set to **"Anyone with the link can view"**
