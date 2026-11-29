# ThreadNews API (Python)

FastAPI + GraphRAG on Cloud SQL for PostgreSQL (schema owned by Firebase SQL Connect) + Gemini. Same paths, JSON shapes and error codes as the TypeScript API in `backend/server`.

Live: `https://threadnewsapi.136-67-251-179.sslip.io` (`/healthz`, `/docs`).

## Develop and test

```bash
cd backend-py
uv sync
uv run pytest                      # pure logic

docker run -d --rm --name tn-test-pg -e POSTGRES_PASSWORD=pg -p 55432:5432 pgvector/pgvector:pg18
TEST_DATABASE_URL=postgresql://postgres:pg@localhost:55432/postgres uv run pytest   # + database and routes (wipes that DB)
```

Run locally with `uv run --env-file .env uvicorn app.main:app --reload` (copy `.env.example` to `.env`).

## Deploy

1. Schema and client queries: `firebase deploy --only dataconnect`, then run `scripts/create_indexes.sql` once. Python writes rows only, never DDL.
2. The VM (`threadnews-api`, `us-west1-b`, e2-micro) runs `deploy/startup.sh` on every boot: clone/pull `main`, `uv sync`, systemd units and timers, Caddy for TLS.
3. Redeploy after pushing to `main`: `deploy/deploy.sh`.
4. Check: `API_URL=https://… SMOKE_APPCHECK_DEBUG_TOKEN=… uv run python -m scripts.smoke`.

Gemini runs through Vertex AI as the VM's service account (`GEMINI_VERTEX=true`); set it to `false` to use the Developer API with the `GEMINI_API_KEY` secret. `CRON_SECRET` comes from Secret Manager. Jobs: `python -m app.jobs.{communities,recheck,cleanup}` (hourly, 6-hourly, daily).

Seeding still uses `backend/server/scripts/seed.mjs` (`API_BASE_URL=… CRON_SECRET=… pnpm seed <file>`).

## Differences from the TypeScript API

- `mode: "global"` retrieval needs a member.
- Global ask maps at most 6 communities, so the 7 AI calls it charges are right.
- Predicate synonyms (`frontend/shared/src/graph/predicates.json`) now apply on the client too.
- Only entity co-occurrence edges are stored as rows; other links are id arrays on the rows (the old `kg_edges` were written but never read).
