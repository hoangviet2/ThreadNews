# Architecture

![ThreadNews architecture](architecture.svg)

The numbered steps are explained under the diagram. Why things are the way they are: [DECISIONS.md](DECISIONS.md).

## 1. What runs where

All in Firebase / Google Cloud project `threadnews-4c8bd` (Blaze, paid from the $300 trial credit).

| Piece | Tech | Runs on |
|---|---|---|
| Website | Vite + React + TS | Firebase Hosting → `https://threadnews-4c8bd.web.app` (landing at `/`, app at `/app`) |
| Extension | WXT + React + TS, MV3 side panel | GitHub Releases zip |
| On-device AI | Firebase AI Logic, `PREFER_ON_DEVICE` (Gemini Nano, cloud fallback `gemini-3.5-flash-lite`) | The reader's Chrome |
| API + GraphRAG | Python 3.12, FastAPI (`backend-py/`) | Compute Engine `threadnews-api` (e2-micro, us-west1-b) behind Caddy → `https://threadnewsapi.136-67-251-179.sslip.io` |
| Scheduled jobs | `python -m app.jobs.{communities,recheck,cleanup}` | systemd timers on the same VM: hourly, every 6 h, daily |
| Database | Cloud SQL for PostgreSQL 18 + pgvector, schema owned by Firebase SQL Connect (`dataconnect/`) | `threadnews-fdc`, db-f1-micro, us-west1 |
| Client graph reads | Firebase Data Connect, read-only queries | Firebase |
| Check history | Firestore `users/{uid}/checks` (on-device results only) | Firebase |
| Identity | Firebase Auth (anonymous guests + Google members), App Check (reCAPTCHA Enterprise) | Firebase |
| Config | Remote Config (models, limits, thresholds, `api_base_url`) | Firebase |
| Server AI | Gemini on Vertex AI as the VM's service account, Google Search grounding, `gemini-embedding-2` (768) | Google Cloud |
| Secrets | Secret Manager: `GEMINI_API_KEY`, `CRON_SECRET` | Google Cloud |

The previous backend (Hono on Cloud Functions + Firestore graph, `backend/server`, `backend/graphRAG`) is unused since 2026-11-29 and should be turned off.

## 2. The core loop

```
read article → gatekeeper (on-device) → worth checking?
   no  → summary only
   yes → API /v1/graph/retrieve → known & fresh (< 6 h)?
           yes → on-device graph check (no cloud)
           no  → API /v1/check (quota) → Gemini + Google Search → ingest into the graph
        → still current | story has moved on | disputed → full story page / follow
```

Article text never leaves the device. Only headline, publisher, date, URL, extracted claims and entities do.

**Status is about the reader's article.** The story page, opened with `?u=<article URL>` (how the extension and the check page link to it), computes the status from that article's own claims (`articleStatus()` in `frontend/shared/src/graph/story.ts`), so it matches the check. The story-wide status stays "moved on" once any article in the story was overtaken.

## 3. Data model

`dataconnect/schema/schema.gql` is authoritative. Only the API writes; clients read through `dataconnect/connector/queries.gql` (no mutations). Ids are strings; "many" links are id arrays.

| Table | Key columns |
|---|---|
| `story` | title, summary, status (`current`/`moved_on`), last_updated_at, last_checked_at, follower_count, entity_ids, embedding |
| `event` | story_id, date, headline, source_ids, embedding |
| `claim` | story_id, event_id, claim_key, subject, predicate, value, as_of, status (`current`/`superseded`/`disputed`), superseded_by, reason, source_ids, embedding |
| `entity` | name, norm_name, type, aliases, description, degree, community_id, embedding |
| `source` | id = urlHash(canonical URL), url, publisher, title, published_at, story_id |
| `community` | level, parent_id, title, summary, member_ids, story_ids, embedding |
| `explainer` | story_id, sections, grounding, based_on_event_id |
| `entity_edge` | a, b, weight (co-occurrence, clustered by the communities job) |
| `check_record`, `follow`, `usage` | cloud checks (last 100/user), follows (max 50), daily quotas (`_global` = AI budget) |
| `ingest_marker`, `meta` | ingest idempotency, dirty community ids |

- `claim_key` = `slug(subject)::slug(canonical predicate)`; same key, new value ⇒ the old claim is `superseded`. Synonyms: `frontend/shared/src/graph/predicates.json` (server and client).
- `canonicalUrl()` drops hash, `www.`, tracking params and trailing slash; it lives in `frontend/shared/src/graph/context.ts` and ingest uses the same rule.
- Vector indexes (HNSW, cosine) on story, entity, community: `backend-py/scripts/create_indexes.sql`, run once.
- Cleanup job: `usage` rows > 14 days and checks beyond 100 per user.

## 4. Auth & quotas

- Everyone is signed in: anonymous = **guest**, Google = **member** (`linkWithPopup` / `linkWithCredential` keeps the uid). Tier comes from the verified token's `sign_in_provider`, never from the database.
- Every `/v1/*` call carries `Authorization: Bearer <ID token>` + `X-Firebase-AppCheck` (enforced).
- App Check: reCAPTCHA Enterprise on the website; the extension gets tokens from the website's hidden bridge page (`frontend/website/src/appcheck-bridge.ts`), because MV3 forbids remote scripts. AI Logic uses limited-use tokens.

Request chain in `backend-py/app/deps.py` + `quota.py`:
```
CORS allowlist → maintenance? → App Check (401) → ID token (401) → tier → 30 req/min per user + IP (429)
→ feature allowed for tier? (403 tier_required) → fresh cache hit? (free)
→ quota: one upsert, count + 1 <= limit (429 quota_exceeded) → global AI budget (503) → handler → refund on failure
```

| Per UTC day (Remote Config) | Guest | Member |
|---|---|---|
| Graph retrieve / search | 20 | 200 |
| Cloud check (Google Search) | **3** | **50** |
| Generate explainer | 5 | 20 |
| Ask (cloud / global) | – | 30 |
| Follows | – | 50 |

Plus `global_daily_ai_budget` (1,000 cloud AI calls). On-device features are unlimited.

## 5. Security & privacy

| Data | Leaves the device? | Stored where |
|---|---|---|
| Full article text | No (only to Gemini via AI Logic when Nano is unavailable, disclosed in the UI) | Never |
| URL, headline, publisher, date, claims, entities | Yes → API | Postgres (`source`, `claim`, `check_record`), Firestore `users/{uid}/checks` |
| Questions (Ask) | Cloud path only | Not stored or logged |
| Google name/email | Firebase Auth | Auth only |

| Threat | Mitigation |
|---|---|
| Scripted API / AI Logic abuse | App Check enforced + ID token + per-tier quotas + global budget |
| Anonymous-account farming | App Check, 30 req/min per user and IP, tiny guest limits |
| Graph poisoning | Clients can't write: Data Connect is read-only, only the API writes after Gemini + Search, pydantic-validated |
| Prompt injection in articles | Article text as delimited data; schema-validated outputs; on-device output never written to the shared graph |
| XSS via model output / Search suggestions | Model text rendered as text; suggestions in a sandboxed iframe without scripts |
| Leaked secrets | No service-account key: the VM runs as `threadnews-api@…`; secrets in Secret Manager; `.env*` gitignored |
| Internal routes | `/internal/*` needs `X-Cron-Secret` (constant-time compare), not in the public OpenAPI |

API hardening: HTTPS via Caddy (uvicorn on localhost), CORS limited to the Hosting domains + the extension ID, 32 KB body limit, Gemini timeout 20 s, no stack traces in errors, logs carry request id + uid hash only. Firestore rules (`backend/database/firestore.rules`) let a user create only their own validated check documents.

## 6. Cost

| Item | Cost |
|---|---|
| Hosting, Auth, App Check, Remote Config, Firestore, Secret Manager, Logging | free tiers |
| Compute Engine e2-micro (us-west1) | free-tier shape |
| Cloud SQL db-f1-micro | ≈ $10/month from the credit |
| Gemini + Google Search grounding, AI Logic cloud fallback | per use, capped by quotas and the global budget |

When a limit is hit the app degrades, not dies: on-device summary, gatekeeper and graph checks keep working.
