# Visual Evidence Checklist

> All checked items below are **real captures** taken directly from the live running stack (`2026-12-29`). Unchecked items remain for the candidate to capture if needed.

## Part A — DevOps & Monitoring
- [x] `docs/architecture.png` — System architecture diagram (rendered from `docs/architecture.mmd`)
- [x] `docs/evidence/02-compose-ps.txt` — Live `docker compose ps` snapshot (15/15 containers up, all healthchecked services `healthy`)
- [x] `docs/evidence/03-studio-desktop.png` — Live Studio page (`http://127.0.0.1:8080/`)
- [x] `docs/evidence/03-demo-catalog.png` — Live Demo Catalog loaded from Postgres 17 through Nginx + FastAPI
- [x] `docs/evidence/03-studio-mobile.png` — Live Studio mobile viewport (`390×844`)
- [ ] Optional short video — Signed-in Studio submit → live SSE `queued -> running -> succeeded` → signed video playback (requires Supabase Auth credentials in `.env`)
- [ ] Optional terminal screenshot — `scripts/deploy.ps1` → `scripts/rollback.ps1` (already verified via real command output in commit `eb4a396`)
- [x] `docs/evidence/05-grafana-dashboard.png` — Live Grafana overview dashboard (`http://127.0.0.1:3001`) with real request, error, latency, security `401`, and Loki JSON log panels *(note: `Worker Health` showed `DOWN` because `worker_heartbeat` currently updates during task execution rather than on idle worker tick — honest behavior noted in `docs/limitations.md`)*
- [x] `docs/evidence/06-alert-firing-prometheus.png` — Live Prometheus Alerts UI showing `SyntheticGenerateFailed` **`FIRING`** (`Active Since: 2m 49.462s`, `Value: 0`) while `ApiHighErrorRate` stays **`INACTIVE`**
- [x] `docs/evidence/06-alertmanager.png` — Live Alertmanager UI showing active critical alert group routed to `default-local`
- [x] `tests/load/results/baseline.json` & `tuned.json` — Raw k6 50-VU local-origin outputs summarized in `docs/load-test-report.md`

## Part B — Security & IP Protection
- [x] `docs/trust-boundaries.png` — Trust-boundary diagram (rendered from `docs/trust-boundaries.mmd`)
- [x] `security/risk-heatmap.png` — Visual risk assessment heatmap (rendered from `security/risk-heatmap.mmd`)
- [ ] `docs/evidence/10-ci-security-checks.png` — Green GitHub Actions run after pushing to GitHub
- [ ] `docs/evidence/11-devtools-leak-check.png` — Browser DevTools Sources + Network tabs capture
- [ ] `docs/evidence/12-lighthouse.png` — Chrome DevTools Lighthouse screenshot (CLI scores already measured and recorded in `README.md`: Mobile `95/96/96/100`, Desktop `100/96/96/100`)
- [ ] `docs/evidence/13-cloudflare-rules.png` *(if free Cloudflare zone attached)*

## Final Submission Check
- [ ] Set GitHub repository visibility to **Public** (or view-only per submission form)
- [ ] Fill in the **Independently Verified By Candidate** column in `AI_USAGE.md`
- [ ] Confirm `.env` and `.deploy_history` are NOT committed (`git status` clean)
- [ ] Confirm all submission links are set to **"Anyone with the link can view"**
