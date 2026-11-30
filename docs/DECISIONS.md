# Decisions

One line of context, the decision, the consequence. Superseded decisions stay, marked as such. Add new ones at the bottom.

| # | Decision | Why / consequence | Status |
|---|---|---|---|
| 001 | "Moved on" only when a fact in the article was **revised, contradicted or overtaken**; more coverage alone isn't a change | Date warnings exist already; needs claim-level comparison | Accepted |
| 002 | Hybrid split: on-device-first jobs in the clients via AI Logic `PREFER_ON_DEVICE`; grounded / expensive calls through our API | AI Logic can't express per-tier daily quotas; grounding is cloud-only | Accepted |
| 003 | Knowledge graph + GraphRAG (local + global search) | "What changed", story matching, cheaper repeat checks, context small enough for Nano | Accepted |
| 004 | Firestore as the graph store | One database, no extra infra | Superseded by 021 |
| 005 | Free plan: Spark + Vercel Hobby + GitHub Actions | $0 | Superseded by 017, 018 |
| 006 | Firebase ID tokens as the JWT; anonymous guests + Google members, tier from `sign_in_provider` | No custom auth; upgrade keeps the uid | Accepted |
| 007 | Server-side per-user daily quotas + global AI budget, refund on upstream failure, cache hits free | Protects the credit; limits tunable in Remote Config. Now one Postgres upsert (021) | Accepted |
| 008 | Official Gemini SDK directly, no Genkit | Reliable `groundingMetadata`, less framework | Accepted |
| 009 | Hono for a portable TypeScript API | One codebase on Vercel / Cloud Functions | Superseded by 021 |
| 010 | Grounded research call + separate structuring call | Search tool and JSON schema didn't combine reliably; +1 cheap call | Accepted |
| 011 | Never store or send article text | Privacy; the graph is built from extracted facts and sources | Accepted |
| 012 | On-demand extraction with `activeTab` + `scripting`, no content script on every page | No `<all_urls>`; no automatic checks with the panel closed | Accepted |
| 013 | `gemini-embedding-2` at 768 dims | Fits vector indexes; truncated + re-normalized | Accepted |
| 014 | Website on Firebase Hosting; extension with WXT | Free judge URL; MV3 + React + zip packaging | Accepted |
| 015 | Story match = `0.7·cos + 0.3·overlap` (overlap = shared / smaller entity set), not Jaccard | Jaccard made matching unreachable | Accepted |
| 016 | Ordered batch writes in ingest, idempotency marker written last | A failed ingest retries in full. Now one Postgres transaction (021) | Accepted |
| 017 | Blaze on the $300 Google Cloud trial credit, budget alert required | Google Search grounding has no free quota | Accepted |
| 018 | API on Cloud Functions 2nd gen + Cloud Scheduler | No service-account key | Superseded by 021 |
| 019 | Cosine alone ≥ `story_match_cosine` (0.88) is a match; `/v1/check` lets ingest decide the story | Stopped duplicate stories | Accepted |
| 020 | Follow-up articles join the story when they share a main name and cosine ≥ `story_related_cosine` (0.80) | One timeline per thread | Accepted |
| 021 | **Python API (FastAPI) on a Compute Engine e2-micro behind Caddy; graph in Cloud SQL PostgreSQL + pgvector with the schema owned by Firebase SQL Connect; clients read via Data Connect (read-only); jobs as systemd timers; Gemini via Vertex AI** | Same API contract, cut over 2026-11-29 via Remote Config `api_base_url`. Firestore keeps only check history. One VM = single point of failure | Accepted |
| 022 | **The story page shows the reader's article status** (`articleStatus()`; claims superseded → moved on, disputed → disputed, else current), matching articles by `canonicalUrl()` | The extension said "still current" while the page said "moved on" (sticky story-wide status + exact-URL matching). A link without `?u=` still shows the story-wide status | Accepted |
