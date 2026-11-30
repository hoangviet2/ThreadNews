# Development: run, test, deploy

## Run locally

```bash
pnpm i
cp frontend/website/.env.example frontend/website/.env.local            # public Firebase config, see below
cp frontend/chromeExtension/.env.example frontend/chromeExtension/.env.local
pnpm dev          # website on :5173
pnpm dev:ext      # extension (WXT, loads unpacked)
```
Leave the Firebase / API variables empty for demo mode (in-browser demo API, sample stories). Against production you need an App Check debug token (`VITE_APPCHECK_DEBUG_TOKEN`, registered in the Firebase console).

API (Python 3.12, `uv`):
```bash
cd backend-py
uv sync
cp .env.example .env                                # DATABASE_URL = a local pgvector Postgres
uv run --env-file .env uvicorn app.main:app --reload     # :8000
```
Point the website at it with `VITE_API_BASE_URL=http://localhost:8000` and add your origin to `ALLOWED_ORIGINS`.

### Env

Firebase web config (public by design): project `threadnews-4c8bd`, auth domain `threadnews-4c8bd.firebaseapp.com`.

| Website (`VITE_*`) | Extension (`WXT_*`) | Value |
|---|---|---|
| `FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_APP_ID` | same | Firebase console → web app |
| `RECAPTCHA_SITE_KEY` | – | reCAPTCHA Enterprise score key |
| `API_BASE_URL` | `API_BASE_URL` | `https://threadnewsapi.136-67-251-179.sslip.io` (no `/api`; Remote Config `api_base_url` overrides it) |
| `APPCHECK_DEBUG_TOKEN` | `APPCHECK_DEBUG_TOKEN` | local / fallback only, never commit |
| – | `WEBSITE_URL` | `https://threadnews-4c8bd.web.app` ("Open full story" + App Check bridge) |
| – | `OAUTH_CLIENT_ID`, `EXTENSION_KEY` | Chrome-extension OAuth client, public key → ID `jkemlohoabppeblpfaimplefhifngjjo` |

API: see `backend-py/.env.example` (`INSTANCE_CONNECTION_NAME`, `DB_IAM_USER`, `ALLOWED_ORIGINS`, `APP_CHECK_ENFORCE`, `GEMINI_VERTEX`; secrets from Secret Manager when empty).

## Test

| What | Run |
|---|---|
| Shared TS (schemas, token budget, context diff, story helpers incl. `articleStatus`, check flow, no-eval) | `pnpm test` |
| Types | `pnpm typecheck` |
| API pure logic (claim keys, URL cleanup, versioning, match thresholds, packing, communities, prompts) | `cd backend-py && uv run pytest` |
| API database + routes (ingest, quota race, guards, refunds) | `TEST_DATABASE_URL=postgresql://postgres:pg@localhost:55432/postgres uv run pytest` after `docker run -d --rm -e POSTGRES_PASSWORD=pg -p 55432:5432 pgvector/pgvector:pg18` |
| Firestore rules (check history) | `pnpm test:rules` |
| Production smoke (guest + member check, retrieve, explainer, ask, quota, missing App Check → 401) | `API_URL=… SMOKE_APPCHECK_DEBUG_TOKEN=… uv run python -m scripts.smoke` |

Extension by hand before a release: loads, ⚡ with Nano / ☁️ without, not-news page, a "moved on" and a "still current" story (the website's story page must show the same status), 4th guest check → limit UI, Google sign-in, no remote script requests.

## Deploy

| Piece | Command |
|---|---|
| Website | `pnpm --filter @threadnews/website build && npx -y firebase-tools@latest deploy --only hosting --project threadnews-4c8bd` |
| API | push to `main`, then the command below |
| Schema + client queries | `firebase deploy --only dataconnect`; regenerate `frontend/shared/src/dataconnect-sdk`; `backend-py/scripts/create_indexes.sql` once |
| Remote Config | `firebase deploy --only remoteconfig` (careful: removes `api_base_url` if it was set only in the console) |
| Firestore rules | `firebase deploy --only firestore:rules` |
| Extension | `pnpm --filter @threadnews/extension zip` → attach to a GitHub Release |
| Seed stories | `API_BASE_URL=… CRON_SECRET=… pnpm seed <stories.json>` (array of `CheckRequest`; none committed) |

API redeploy:
```bash
gcloud compute ssh threadnews-api --zone=us-west1-b --command \
  "cd /opt/threadnews && git pull && cd backend-py && uv sync --frozen && sudo systemctl restart threadnews-api"
curl -s https://threadnewsapi.136-67-251-179.sslip.io/healthz     # {"ok":true,"db":"ok","version":"<sha>"}
```

The VM runs as service account `threadnews-api` (roles: `cloudsql.client`, `cloudsql.instanceUser`, `aiplatform.user`, `cloudconfig.viewer`, `logging.logWriter`; secret access per secret). Its startup script pulls `main`, runs `uv sync`, installs the systemd units and timers, and starts Caddy (TLS). Those files are in `deploy/`. Manual job run: `POST /internal/cron/{communities,recheck,cleanup}` with `X-Cron-Secret`.

### Remote Config

| Key | Default |
|---|---|
| `model_fallback` / `model_cloud` / `model_embedding` | `gemini-3.5-flash-lite` / `gemini-3.8-flash` / `gemini-embedding-2` |
| `embedding_dims` | `768` |
| `limits_guest` / `limits_member` | `{"retrieve":20,"check":3,"explainer":5,"ask":0,"follows":0}` / `{"retrieve":200,"check":50,"explainer":20,"ask":30,"follows":50}` |
| `global_daily_ai_budget` | `1000` |
| `graph_freshness_hours` | `6` |
| `context_tokens_device` / `context_tokens_cloud` | `1500` / `8000` |
| `story_match_threshold` / `story_match_cosine` / `story_related_cosine` / `entity_merge_threshold` | `0.82` / `0.88` / `0.80` / `0.90` |
| `ai_limited_use_tokens`, `enable_global_search`, `enable_graph_view` | `true` |
| `maintenance_mode` | `false` |
| `api_base_url` | `""` (clients; overrides the build-time API URL) |

Clients cache for 1 h; the API reads the published defaults over REST, cached 5 min, with code defaults in `backend-py/app/config.py`.

### Still to do

- Turn off the old backend (its Cloud Scheduler jobs still run and `cronRecheck` spends Gemini + Search):
  `npx -y firebase-tools@latest functions:delete api cronCommunities cronRecheck cronCleanup --region us-central1 --project threadnews-4c8bd`
- After judging (Dec 16): revoke App Check debug tokens, rotate `CRON_SECRET`.

## Contributor setup (Claude Code)

1. Clone, run `claude`, trust the folder.
2. `./scripts/setup-claude.sh` once (installs the `firebase`, `frontend-design`, `chrome-devtools-mcp` and `ponytail` plugins).
3. `npx -y firebase-tools@latest login` once for the Firebase MCP.
4. Check: `/plugin` shows the 4 plugins, `/skills` lists the repo skills, `claude mcp list` shows `firebase` and `chrome-devtools`.

Which skill wins on conflicts: `CLAUDE.md` → *Skills & tooling*.
