# Update.md: Python backend, reCAPTCHA App Check, landing page, smaller extension

Instructions for Claude Code. Written 2026-11-29.
**Submission deadline: Mon 2026-11-30, 2:00 PM PT.** Commits pushed after that are not judged.

## What this update does

1. **Extension:** keep only the news-update feature.
2. **Web:** protect Firebase AI Logic with App Check using reCAPTCHA Enterprise (Google Cloud Fraud Defense).
3. **Web:** add a landing page.
4. **Backend:** rewrite it in Python (FastAPI). Store the knowledge graph in Firebase SQL Connect (Cloud SQL for PostgreSQL). Deploy it to a Compute Engine VM with the `gcloud` CLI.

## Ground rules

- **Read first:** `CLAUDE.md`, `GRAPHRAG.md`, `GRAPHRAG-EXPLAINED.md`, `backend/server/src/routes`, `backend/graphRAG/src` and `frontend/shared/src`. The paths in this file come from the docs, so confirm them with `ls` before you edit anything.
- **Order of work:** do the phases in order. Each phase should leave the app working, so if time runs out the submission is still sound. Commit and push at the end of every phase.
- **Keep the old TypeScript backend deployed** until Phase 6 passes. Don't delete it.
- **No secrets in the repo:**
  - No API keys, debug tokens or service account files.
  - Put placeholders in `.env.example`.
  - Real values go in Secret Manager or local `.env` files listed in `.gitignore`.
- **Keep the API contract the same:** same paths, same JSON shapes, same error codes. The frontend shouldn't need changes beyond the base URL.
- **Ask the user** for any value in the table below that you can't find in the repo or with `gcloud` / `firebase` commands.

| Value | Example | Where it comes from |
|---|---|---|
| `PROJECT_ID` | `threadnews-prod` | `firebase use` / `gcloud config get project` |
| Hosting domains | `threadnews-prod.web.app`, `threadnews-prod.firebaseapp.com` | Firebase Hosting (plus any custom domain) |
| `RECAPTCHA_SITE_KEY` | `6Lc…` | Created in Phase 1 |
| `EXTENSION_ID` | 32 letters | Fixed with the `key` field in Phase 2 |
| `ZONE` | `us-west1-b` | Free-tier e2-micro regions: `us-west1`, `us-central1`, `us-east1` |
| `INSTANCE_CONNECTION_NAME` | `threadnews-prod:us-west1:threadnews-fdc` | The Cloud SQL instance SQL Connect created |
| `API_HOST` | `34-82-10-20.sslip.io` or a real domain | From the VM's static IP (Phase 5) |
| `GEMINI_API_KEY` | (secret) | Secret Manager |

---

## Phase 1: reCAPTCHA Enterprise App Check for AI Logic (web)

This is a hackathon requirement, so do it first.

### 1.1 Create the key (Google Cloud Fraud Defense)

reCAPTCHA Enterprise lives on the **Fraud Defense** page of the Google Cloud console. You can also create the key with gcloud:

```bash
gcloud config set project PROJECT_ID
gcloud services enable recaptchaenterprise.googleapis.com
gcloud recaptcha keys create \
  --display-name="threadnews-web" \
  --web \
  --domains="PROJECT_ID.web.app,PROJECT_ID.firebaseapp.com" \
  --integration-type=score
```

Rules for the domain list:
- **Bare domains only**: no `https://`, no paths. Listing a domain also covers its subdomains.
- **Add a custom domain** if the site is served on one.
- **Never add `localhost`.** Use the App Check debug token for local development instead (1.3).
- **Don't add** the VM API host or `chrome-extension://…`. reCAPTCHA runs on the web page's origin, not on the API.
- **Use a score-based key** (`--integration-type=score`, no checkbox challenge). App Check only works with score-based keys.

Print the returned key ID. That ID is `RECAPTCHA_SITE_KEY`.

### 1.2 Register the key and enforce it (Firebase console, done by the user)

Give the user this checklist:

1. **Register the key:** Firebase console → Security → App Check → **Apps** tab → the web app → **reCAPTCHA Enterprise** → paste `RECAPTCHA_SITE_KEY` → Save. The default token lifetime (1 h) is fine.
2. **Enforce it for AI Logic:** Security → App Check → **APIs** tab → **Firebase AI Logic** → set to **Enforced**. Firebase auto-enforced this on 2026-11-02 unless the project postponed it, so check the current status. Leave replay protection **off** for now.
3. **Register debug tokens:** Security → App Check → Apps → overflow menu → **Manage debug tokens**. Register the local dev token and, if Phase 2 uses the fallback, the extension token.

### 1.3 Code: `frontend/shared/src/firebase/appCheck.ts`

```ts
import { FirebaseApp } from 'firebase/app';
import {
  initializeAppCheck, ReCaptchaEnterpriseProvider, CustomProvider, AppCheck, getToken,
} from 'firebase/app-check';

let appCheck: AppCheck | undefined;

export function initAppCheck(app: FirebaseApp, opts: { extensionProvider?: CustomProvider } = {}) {
  if (import.meta.env.DEV) {
    // Prints a debug token in the console on first run; register it in the Firebase console.
    (self as any).FIREBASE_APPCHECK_DEBUG_TOKEN = import.meta.env.VITE_APPCHECK_DEBUG_TOKEN || true;
  }
  appCheck = initializeAppCheck(app, {
    provider: opts.extensionProvider
      ?? new ReCaptchaEnterpriseProvider(import.meta.env.VITE_RECAPTCHA_SITE_KEY),
    isTokenAutoRefreshEnabled: true,
  });
  return appCheck;
}

export async function appCheckHeader(): Promise<Record<string, string>> {
  if (!appCheck) throw new Error('App Check not initialized');
  const { token } = await getToken(appCheck, /* forceRefresh */ false);
  return { 'X-Firebase-AppCheck': token };
}
```

Wiring:
- **Call `initAppCheck(app)` right after `initializeApp()`**, before `getAI()`, `getAuth()` or any other service.
- **Keep the hybrid setup as it is:** `getAI(app, { backend: new GoogleAIBackend(), useLimitedUseAppCheckTokens: flag })` with `mode: InferenceMode.PREFER_ON_DEVICE`. Read `flag` from Remote Config key `ai_limited_use_tokens`, default `true`: AI Logic only counts limited-use tokens as verified (cached tokens show as "Reused token"). The extension's App Check bridge always returns limited-use tokens.
- **Send two headers with every backend API call:** `Authorization: Bearer <Firebase ID token>` plus the App Check header above. The Python API checks both (Phase 4).
- **Add env vars to `.env.example`:** `VITE_RECAPTCHA_SITE_KEY=`, `VITE_APPCHECK_DEBUG_TOKEN=`.
- **Content-Security-Policy:** if `firebase.json` sets one in its hosting headers, allow:
  - `https://www.google.com`, `https://www.gstatic.com` and `https://www.recaptcha.net` in `script-src` and `frame-src`;
  - `https://*.googleapis.com` in `connect-src`.

### 1.4 Verify

- Deploy with `firebase deploy --only hosting`, then open `https://PROJECT_ID.web.app` and check four things:
  - DevTools → Network shows the App Check token exchange returning 200.
  - An AI Logic request carries the `X-Firebase-AppCheck` header.
  - An AI Logic call works with Nano unavailable (forcing the cloud fallback).
  - Firebase console → App Check → APIs → Firebase AI Logic shows **verified** requests.
- Locally (`pnpm dev`), the debug token flow works and `localhost` is **not** in the key.

---

## Phase 2: Extension does news updates only

### 2.1 Scope

What the extension keeps (this is the whole feature):
1. On a page, the Nano gatekeeper decides whether it's news and extracts claims and entities.
2. It calls `POST /v1/graph/retrieve`.
   - If the story is **fresh**, it compares claims on the device and Nano writes the summary.
   - If it's **unknown or stale**, it calls `POST /v1/check`.
3. The side panel shows four things:
   - the status badge (current / moved on);
   - change cards (for example "death toll 12 → 30");
   - sources plus the **Google Search suggestions** (`searchEntryPoint.renderedContent`, which grounded results are required to display);
   - the quota meter.
4. Anonymous auth stays, and so does the optional Google sign-in for the member quota.
5. An **"Open full story on ThreadNews"** link goes to `https://PROJECT_ID.web.app/app/story/:id`.

What to remove from the extension (keep these features on the website):
- **Features:** explainer, Ask, brief agent, follows and the follow badge, explore/search, story graph.
- **Code:** delete their entry points, routes and imports from the extension. Leave shared components in `frontend/shared` for the website.
- **Permissions:** remove `alarms` once follow polling is gone. Keep `sidePanel`, `activeTab`, `scripting`, `storage` and `identity`, and add `offscreen` (2.2).

Check the bundle size drops, and that `pnpm build` for the extension has no imports of the removed features.

### 2.2 App Check inside the extension

Manifest V3 forbids remote code, and the reCAPTCHA script is remote, so `ReCaptchaEnterpriseProvider` can't run in extension pages. Get real reCAPTCHA tokens through a hosted bridge instead.

**Option A (build this first): offscreen bridge**
1. **Fix the extension ID** by adding a `key` to the manifest (WXT: `manifest.key`), so `chrome-extension://EXTENSION_ID` stays stable across installs. Add that origin to Firebase Auth → Settings → Authorized domains.
2. **Hosted page `frontend/web/public/appcheck-bridge.html`** (plus a small bundled script), served from `PROJECT_ID.web.app`:
   - It calls `initializeApp` and `initAppCheck` with the **same** Firebase web config and `ReCaptchaEnterpriseProvider`.
   - It listens for `message` events and **only accepts** `event.origin === 'chrome-extension://EXTENSION_ID'`.
   - It replies with `{ token, expireTimeMillis }`, read from `getToken(appCheck)`.
3. **Extension offscreen document** (`chrome.offscreen.createDocument`, reason `IFRAME_SCRIPTING`): it embeds the bridge in an iframe and passes requests and replies between the bridge and the service worker. Use the same pattern as Firebase's "Authenticate in a Chrome extension" offscreen sample.
4. **In the extension, use the bridge as the token provider:** `initAppCheck(app, { extensionProvider: new CustomProvider({ getToken: () => bridge.getToken() }) })`.
5. **Test** that AI Logic calls from the side panel succeed while enforcement is on.

**Option B (fallback if A isn't working after about 2 hours): debug provider**
- **How:** set `FIREBASE_APPCHECK_DEBUG_TOKEN` from `VITE_APPCHECK_DEBUG_TOKEN` at build time, register the token in the console, and never commit it.
- **README note:** say that the judges' extension build uses an App Check debug token, which the hackathon rules allow. Anyone holding the zip can use that token, so revoke it after judging (Dec 16).

---

## Phase 3: Landing page

- **Routes:** `/` becomes the landing page and the current home (paste a link / check) moves to `/app`.
  - Update internal links, the extension's "Open full story" link and any hardcoded `/` redirects.
  - Firebase Hosting SPA rewrites stay as they are.
- **No sign-in on the landing page.** Anonymous auth starts on `/app`. App Check can initialize on every page.
- **Use the existing design system** (`DESIGN.md`, Tailwind tokens, shadcn/ui components) and add no heavy dependencies.
- **Quality bar:** works on mobile, Lighthouse accessibility ≥ 90, all copy in English.

Sections, in order:
1. **Hero:** "ThreadNews", one line ("Is this article still true?"), a primary button **Try it** → `/app`, a secondary button **Get the Chrome extension** → GitHub Releases zip.
2. **How it works,** three steps: read the article → check the knowledge graph → see what changed. Reuse the real `ChangeCard` component with a "12 → 30" example.
3. **Hybrid AI:** Gemini Nano on the device first, cloud Gemini with Google Search only when needed. Privacy note: the article text never leaves the browser; only the headline, URL and claims are sent.
4. **What the graph remembers:** a static image or the story map component showing events, people and a timeline.
5. **For judges:** how to test, free access through 2026-12-16, a link to the demo video.
6. **Footer:** GitHub repo, Apache-2.0 license, privacy.

---

## Phase 4: Python backend

### 4.1 Stack

- **Language and tooling:** Python 3.12 with `uv` (`pyproject.toml` + `uv.lock`).
- **Web:** `fastapi` and `uvicorn[standard]`, with `pydantic` v2 in place of Zod. Keep the JSON shapes identical.
- **Gemini:** `google-genai` (Gemini Developer API with an API key) for research with Google Search grounding, structuring, summaries, and embeddings with `gemini-embedding-2` at 768 dims.
  - Keep the model names from Remote Config / env: `gemini-3.8-flash` and `gemini-3.5-flash-lite`.
- **Auth:** `firebase-admin`. `auth.verify_id_token()` checks the ID token and `app_check.verify_token()` checks the App Check token.
- **Database:** `cloud-sql-python-connector[asyncpg]`, `asyncpg` and `pgvector`, using IAM database auth for the VM's service account.
- **Other:** `networkx` (`networkx.community.louvain_communities`, fixed `seed`) in place of graphology, `google-cloud-secret-manager`, `httpx`, `tenacity`.
- **Tests:** `pytest` and `pytest-asyncio`.

### 4.2 Layout

```
backend-py/
  pyproject.toml  uv.lock  .env.example  README.md
  app/
    main.py              # FastAPI app, CORS, /healthz, /docs, /v1/openapi.json
    config.py            # env + thresholds (same defaults as the TS code)
    deps.py              # verify ID token + App Check, tier (guest/member)
    quota.py             # Postgres usage counters + refund
    db.py                # connector pool, pgvector registration
    ai/gemini.py         # research (Search grounding), structure (JSON), summarize, embed
    ai/prompts/          # copy prompts from the TS code unchanged
    ai/schemas.py        # pydantic models (ported from Zod)
    graphrag/ingest.py   # entity match, story match, sources, events, claim versioning, edges
    graphrag/claims.py   # claim keys + predicate synonyms (single source of truth)
    graphrag/search.py   # local / global / keyword retrieval, scoring, token packing
    graphrag/communities.py
    routes/graph.py  routes/check.py  routes/explainer.py  routes/ask.py  routes/internal.py
    jobs/communities.py  jobs/recheck.py  jobs/cleanup.py   # run as `python -m app.jobs.X`
  scripts/migrate_firestore_to_pg.py  scripts/seed.py  scripts/smoke.py
  tests/
deploy/
  startup.sh  Caddyfile  threadnews-api.service  threadnews-*.service  threadnews-*.timer  deploy.sh
dataconnect/
  dataconnect.yaml  schema/schema.gql  connector/queries.gql
```

### 4.3 Database: SQL Connect owns the schema

- **Spike first, before writing any other Phase 4 code (30 min max):**
  1. Run `firebase init dataconnect` if it isn't set up yet.
  2. Deploy a tiny schema with `firebase deploy --only dataconnect`.
  3. From the VM (or Cloud Shell), connect to the instance with the Cloud SQL Python Connector and run `select 1`.

  **If the project is on the Spark no-cost trial and the direct connection is refused, stop and tell the user.** The fix is the Blaze plan, which has a 3-month Cloud SQL trial.
- **Schema:** write it in `dataconnect/schema/schema.gql` with `@table` types:
  - **Graph:** `Story`, `Event`, `Claim`, `Entity`, `Source`, `Community`, `Explainer`.
  - **Joins:** `EventEntity`, `ClaimSource`, `EntityEdge` (co-occurrence weight), `CommunityMember`.
  - **Users:** `Check`, `Follow`, `Usage`, `IngestMarker`.
  - **Embeddings:** `Vector @col(size: 768)` on Story, Event, Claim, Entity and Community. Add `description` and `descriptionUpdatedAt` to Entity.
- **Python writes rows only.** Run no DDL from Python. After deploying, inspect the real table and column names with `\d`, then write the SQL against them. If vector indexes aren't created automatically, add `scripts/create_indexes.sql` (`CREATE INDEX … USING hnsw (embedding vector_cosine_ops)`) and run it once.
- **Embeddings:** Python creates all vectors with `gemini-embedding-2`. **Never use SQL Connect `_embed`**: it uses Vertex AI models, and vectors from different models can't be compared. All vector search happens in the Python API.
- **Client reads** (website story pages, the user's check history) go through `dataconnect/connector/queries.gql`:
  - Public graph reads use `@auth(level: USER)`.
  - User data is filtered by `auth.uid`.
  - Expose no client mutations.
  - Replace the website's Firestore reads of `kg_*` with the generated web SDK.

### 4.4 Port map (TS → Python)

| From | To | Notes |
|---|---|---|
| `routes/check.ts` | `routes/check.py` | Keep the fresh-story shortcut (no quota), then research → structure → ingest → save check |
| graph retrieve/search routes | `routes/graph.py` | Local packing budgets 1,500 / 8,000 tokens; never split a claim's versions |
| explainer routes | `routes/explainer.py` | Cache until a newer event |
| `/v1/ask` | `routes/ask.py` | Local or global map/reduce |
| `ingest.ts` | `graphrag/ingest.py` | Keep every threshold: entity ≥ 0.90; story `0.7·sim + 0.3·overlap ≥ 0.82` or sim ≥ 0.88; event merge same date + ≥ 0.9; batch writes in one transaction |
| `search.ts` | `graphrag/search.py` | Same scoring (recency, ×3 mentioned, ×2 disputed, ×2 latest 3 events) |
| `communities.ts` | `jobs/communities.py` | Build the graph from `EntityEdge` with SQL (no snapshot doc); level 0 + level 1; ignore groups < 3; keep the old ID at ≥ 50% overlap |
| Cloud Scheduler / GitHub Actions cron | systemd timers on the VM | communities hourly, recheck every 6 h (≤ 25 followed stories), cleanup daily |

Auth and quota (in `deps.py` and `quota.py`):
- **Check the ID token** from `Authorization: Bearer`. Missing or invalid → 401.
- **Check `X-Firebase-AppCheck`.** Missing or invalid → 401.
- **Work out the tier:** `firebase.sign_in_provider == "anonymous"` → guest, otherwise member.
- **Count usage atomically:** `INSERT … ON CONFLICT (uid, day, feature) DO UPDATE SET count = usage.count + 1 WHERE usage.count < :limit RETURNING count`. No row back → quota exhausted. Use the same status and body as the TS API.
- **Refund** the count if the Gemini call fails.
- **CORS:** allow `https://PROJECT_ID.web.app`, `https://PROJECT_ID.firebaseapp.com`, `chrome-extension://EXTENSION_ID` and any custom domain.

Fix the known gaps while porting:
1. **`/v1/graph/retrieve` with `mode: "global"`** must require a member.
2. **Global ask:** charge the real number of AI calls (communities mapped + 1), or cap the map at 6 communities so the 7-call charge is right.
3. **Synonyms:** expose the predicate synonym map from `graphrag/claims.py` as JSON (or copy it into `frontend/shared`), and apply it in `frontend/shared/src/graph/context.ts` so "deaths" matches "death toll".
4. **The 1 MB snapshot limit** goes away, because the entity graph is now SQL.

### 4.5 Tests (must pass before deploy)

- **Claim versioning:** all 5 rows of the table in `GRAPHRAG-EXPLAINED.md`, plus "once superseded, the story stays `moved_on`".
- **Story matching:** values just above and below 0.82 and 0.88.
- **URL cleanup and hashing:** tracking parameters are removed.
- **Packing:** stays within budget and never splits a claim's versions.
- **Quota:** two concurrent requests at limit − 1, and only one succeeds.
- **Contract tests:** run fixtures through the old TS API and the new Python API and compare the JSON (golden files).

---

## Phase 5: Deploy with the gcloud CLI (Compute Engine VM)

```bash
gcloud config set project PROJECT_ID
gcloud services enable compute.googleapis.com sqladmin.googleapis.com secretmanager.googleapis.com

# Service account for the VM
gcloud iam service-accounts create threadnews-api --display-name="ThreadNews API"
SA=threadnews-api@PROJECT_ID.iam.gserviceaccount.com
for ROLE in roles/cloudsql.client roles/cloudsql.instanceUser roles/secretmanager.secretAccessor roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding PROJECT_ID --member="serviceAccount:$SA" --role="$ROLE"
done

# Secrets (run by the user; never echo values into the repo or logs)
printf %s "$GEMINI_API_KEY" | gcloud secrets create GEMINI_API_KEY --data-file=-

# Static IP + firewall
gcloud compute addresses create threadnews-ip --region=us-west1
gcloud compute firewall-rules create threadnews-web --allow=tcp:80,tcp:443 --target-tags=threadnews-api

# VM (free-tier shape: e2-micro, standard disk ≤ 30 GB, us-west1/us-central1/us-east1)
gcloud compute instances create threadnews-api \
  --zone=us-west1-b --machine-type=e2-micro \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-size=30GB --boot-disk-type=pd-standard \
  --address=threadnews-ip --tags=threadnews-api \
  --service-account="$SA" --scopes=cloud-platform \
  --metadata-from-file=startup-script=deploy/startup.sh
```

`deploy/startup.sh` must be idempotent, because it runs on every boot. It should:
- add a 1 GB swap file (an e2-micro has 1 GB of RAM);
- install `git`, `caddy` and `uv`;
- clone the public repo to `/opt/threadnews` (or `git pull` if it's already there);
- run `uv sync --frozen` in `backend-py`;
- install the systemd units and timers from `deploy/` and enable them.

Other deploy files:
- **`deploy/threadnews-api.service`:** runs `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2`, `Restart=always`. Non-secret config goes in `/etc/threadnews.env` (`PROJECT_ID`, `INSTANCE_CONNECTION_NAME`, `DB_IAM_USER`, `ALLOWED_ORIGINS`). Secrets are read from Secret Manager at startup.
- **HTTPS, `deploy/Caddyfile`:** contains `API_HOST { reverse_proxy 127.0.0.1:8000 }`. Caddy gets the TLS certificate automatically. With no domain, use `<static-ip-with-dashes>.sslip.io` as `API_HOST`.
- **Timers:** `threadnews-communities.timer` (hourly), `threadnews-recheck.timer` (every 6 h), `threadnews-cleanup.timer` (daily). Each runs `python -m app.jobs.<name>`.
- **Redeploying, `deploy/deploy.sh`:**
  ```bash
  gcloud compute ssh threadnews-api --zone=us-west1-b --command \
    "cd /opt/threadnews && git pull && cd backend-py && uv sync --frozen && sudo systemctl restart threadnews-api"
  ```
- **The other pieces deploy with the Firebase CLI:** `firebase deploy --only dataconnect,hosting`.
- **Health check:** `GET https://API_HOST/healthz` returns `{ "ok": true, "db": "ok", "version": "<git sha>" }`.

---

## Phase 6: Cut-over

1. **Make the API base URL switchable without a rebuild:** read it from Remote Config `api_base_url`, falling back to `VITE_API_BASE_URL`. Use it in both the web app and the extension.
2. **Move the data:** run `scripts/migrate_firestore_to_pg.py` (`kg_*`, plus `users/*/checks`, `follows` and today's `usage`). If time is short, run `scripts/seed.py` to re-ingest the 10–20 demo stories instead.
3. **Run `scripts/smoke.py` against `https://API_HOST`.** It must cover:
   - a guest check and a member check;
   - retrieve for a fresh story and for a stale one;
   - reading an explainer;
   - a local Ask;
   - the quota-exhausted response;
   - a missing App Check token returning 401.
4. **Flip `api_base_url`** to the Python API. Keep the old backend running for 24 h, then turn it off.
5. **Update the docs:** `README.md` (Python run instructions, deploy steps, judge test access), `ARCHITECTURE.md`, `GRAPHRAG-EXPLAINED.md` (Firestore → Postgres, Cloud Functions → VM).

## Done when

- [ ] reCAPTCHA Enterprise key exists for the hosting domains only (no `localhost`), it's registered in App Check, and AI Logic is enforced with verified traffic
- [ ] Web app sends App Check + ID token on every API call; local dev uses a debug token
- [ ] Extension only does news updates; App Check works through the bridge (or a documented debug token)
- [ ] Landing page at `/`, app at `/app`, all links updated
- [ ] Python API passes the tests and the smoke script, runs on the VM over HTTPS, timers active
- [ ] SQL Connect schema deployed; website reads graph data through the generated SDK
- [ ] No secrets in git; `.env.example` files updated; README explains how to run and test
