# AI Tool Usage Disclosure

> Required by the assignment brief (PDF p.5): disclose each AI tool used, the task it performed, and what the candidate independently verified. The **Independently Verified By Candidate** column is intentionally left blank for the candidate to complete.

| Phase | Tool / Model | Task Performed | Key Artifacts Touched | Independently Verified By Candidate |
| --- | --- | --- | --- | --- |
| Planning | Antigravity (Gemini Helium) | Read 5-page assignment PDF, checked workspace tools, looked up current Cloudflare Free plan limits in official docs, produced implementation plan & requirement-to-file traceability table | `implementation_plan.md` (artifact) | |
| Phase 1 | Antigravity (Gemini Helium) | Initialized git repo, drafted `.gitignore`, `.env.example`, attack-surface map, STRIDE threat model, Mermaid system architecture and trust-boundary diagrams, initial `versions.md` and `limitations.md` | `.gitignore`, `.env.example`, `docs/attack-surface.md`, `docs/threat-model.md`, `docs/architecture.mmd`, `docs/trust-boundaries.mmd`, `docs/versions.md`, `docs/limitations.md`, `AI_USAGE.md` | |
| Phase 2 | Antigravity (Gemini Helium) | Queried PyPI JSON API for latest stable versions, wrote Supabase SQL migrations/RLS/seed, FastAPI app, SQLAlchemy models, atomic credit/job/outbox service, Celery worker + Beat reconciler, security middleware, and pytest suite; discovered and fixed a real TOCTOU concurrent credit overspend bug caught by pytest | `supabase/**`, `api/**`, `docs/versions.md`, `docs/limitations.md`, `AI_USAGE.md` | |
| Phase 3 | Antigravity (Gemini Helium) | Queried npm registry for latest stable versions, built Next.js App Router UI (Studio, Login, Job SSE+polling detail, Credits ledger, Demo catalog, Admin), strict CSP/headers, `productionBrowserSourceMaps: false`, `scan-bundle.mjs` leak gate, and Playwright desktop/mobile smoke tests | `web/**`, `docs/versions.md`, `docs/limitations.md`, `AI_USAGE.md` | |
