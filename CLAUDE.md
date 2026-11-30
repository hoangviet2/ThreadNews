# CLAUDE.md

Guidance for Claude Code working in this repository. Read this first, then the doc for the area you're touching.

## What we're building

**ThreadNews** — a Chrome extension + website that answers one question about any news article: **"Is this article still true, or has the story moved on?"**
Built for the #BuildHybridAI hackathon (Firebase AI Logic hybrid inference). **Deadline: Mon Nov 30 2026, 2:00 PM PT.** Commits after that are not judged.

- **Case A — still current:** brief, sources, Follow.
- **Case B — moved on:** a fact in the article was revised, contradicted or overtaken. Show "what changed" and a full explainer.
- **On-device first** (Gemini Nano via Firebase AI Logic `PREFER_ON_DEVICE`); cloud + Google Search only when needed; a **knowledge graph + GraphRAG** remembers every story.
- Architecture diagram with numbered flow: `docs/architecture.svg`. `README.md` (repo root) is the judge-facing overview; all other docs live in `docs/` (index below).

## Repo map

```
frontend/website          Website (Vite + React + TS) → Firebase Hosting
frontend/chromeExtension  Chrome extension (WXT + React + TS, MV3, side panel)
frontend/shared           Zod schemas, types, on-device prompts, AI client wrapper (firebase/ai), API client, config keys, story helpers, UI, Data Connect SDK
backend-py                LIVE API (FastAPI, Python 3.12, uv) on a Compute Engine VM: app/{main,deps,quota,config,db}.py, routes/, graphrag/, jobs/, ai/ (server prompts); scripts/ tests/
dataconnect               SQL Connect: schema/schema.gql (Postgres tables, the graph), connector/queries.gql (read-only client queries)
backend/database          firestore.rules (check history), remoteconfig.template.json, rules tests
backend/server            Previous API (Hono, Cloud Functions), unused since 2026-11-29; still holds scripts/seed.mjs (the seeding script)
backend/graphRAG          Previous GraphRAG library (TypeScript, Firestore), unused
docs/                     All other docs (see index below); README.md stays at the root
```

## Commands

```bash
pnpm i                      # install (pnpm workspaces)
pnpm dev                    # website
pnpm dev:ext                # extension (WXT dev, loads unpacked)
pnpm test                   # Vitest, all TS packages
pnpm test:rules             # Firestore rules tests (emulator)
pnpm typecheck
pnpm build                  # all apps
API_BASE_URL=… CRON_SECRET=… pnpm seed <file>   # seed the graph via /internal/admin/seed

cd backend-py && uv sync && uv run pytest        # API tests (add TEST_DATABASE_URL for DB + route tests)
uv run --env-file .env uvicorn app.main:app --reload   # API on :8000
firebase deploy --only dataconnect               # Postgres schema + client queries
firebase deploy --only hosting                   # website
```
API deploy: push to `main`, then pull + `uv sync --frozen` + restart on the VM (`docs/DEVELOPMENT.md` → Deploy).

## Hard rules (do not break)

1. **Spend only the $300 Google Cloud trial credit.** Firebase project `threadnews-4c8bd` is on **Blaze**, billed to the free-trial billing account (credit expires 90 days after activation; judging runs to Dec 16). Use free tiers first (see *Google Cloud* below); anything that could cost more than a few dollars a day needs the user's OK. A Cloud Billing budget alert must exist.
2. **Firebase AI Logic must be imported and called at runtime** in web and extension (hackathon requirement). All on-device-first jobs go through `frontend/shared/src/ai` with `InferenceMode.PREFER_ON_DEVICE`.
3. **Every expensive cloud AI call goes through the API (`backend-py`)** (Google Search grounding, explainer, cloud Q&A, embeddings, extraction). Never call these from the client — quotas can't be enforced there.
4. **Every API request is verified:** Firebase ID token (`Authorization: Bearer`) + App Check token (`X-Firebase-AppCheck`). Tier = `firebase.sign_in_provider == 'anonymous'` ? guest : member.
5. **Never store or send full article text.** Only headline, publisher, publish date, URL hash, extracted claims and entities leave the device.
6. **Grounded results must render Google Search suggestions** (`searchEntryPoint.renderedContent`) **and sources** (`groundingChunks`) via `<SourceList>`. No exceptions.
7. **Clients never write the graph or usage.** Only the API writes Postgres; Data Connect exposes read-only queries, no client mutations. Clients write only their own Firestore `users/{uid}/checks`.
8. **Extension bundles all code.** No remote scripts, no CDN, no `eval` (MV3 + Web Store policy).
9. **No secrets in the repo.** Firebase web config is public by design; Gemini API key and cron secret live in **Secret Manager**; production needs no service-account key (the VM runs as `threadnews-api@…`, Gemini via Vertex AI). Keys only for local dev (`.env` / `.env.local`, gitignored). See `.env.example` files.
10. **Keep the database cheap.** Cloud SQL is a db-f1-micro: no full-table scans in request paths, use the indexes, keep `LIMIT`s. Firestore (check history only) stays inside its free quota.
11. **No truth verdicts.** UI copy says "still current" / "story has moved on" / "backed by N sources" — never "true", "false", "fake", "certified".
12. English UI. Apache-2.0 license header not required per file.

## Google Cloud ($300 trial credit)

Same project as Firebase (`threadnews-4c8bd`). Live: API on Compute Engine `threadnews-api` (e2-micro, us-west1-b) → `https://threadnewsapi.136-67-251-179.sslip.io`; Cloud SQL `threadnews-fdc` (PostgreSQL + pgvector, db-f1-micro) via SQL Connect; jobs as systemd timers; Gemini via Vertex AI; secrets in Secret Manager; Firestore only for check history. What runs where and what it costs: `docs/ARCHITECTURE.md`. The old Cloud Functions API + Cloud Scheduler jobs are unused and should be deleted (`docs/DEVELOPMENT.md` → Still to do). Not needed: GKE, Pub/Sub, Memorystore.

## Conventions

- TypeScript strict everywhere. ESM. Node 22. API: Python 3.12, `uv`, type hints, pydantic v2.
- **Zod schemas in `frontend/shared/src/schemas` are the single source of truth** for API bodies, AI structured output and stored documents; `backend-py/app/ai/schemas.py` (pydantic) mirrors them, `dataconnect/schema/schema.gql` defines the tables. Infer types from them.
- AI structured output: pass the JSON schema generated from Zod; validate the response with Zod; on failure retry once, then return a typed error.
- Prompts live in `frontend/shared/src/prompts` (on-device) and `backend-py/app/ai/prompts` (server) as versioned constants (`GATEKEEPER_V1`). Changing a prompt = bump version + re-run the evals.
- Model names, limits and thresholds come from **Remote Config** (keys in `frontend/shared/src/config/keys.ts` + `backend-py/app/config.py`) with code defaults. Never hard-code a model name elsewhere.
- API errors: `{ error: { code, message, details? } }` with codes from `docs/API.md`.
- React: function components, TanStack Query for server state, no global state lib unless needed. Tailwind + shadcn/ui. Follow `docs/DESIGN.md`.
- File names: `kebab-case.ts`, components `PascalCase.tsx`.
- Commits: Conventional Commits (`feat(api): …`).

## Definition of done (any feature)

- Types + Zod schema updated; unit tests for logic; rules test if Firestore access changed.
- Works with **Nano available** and **Nano unavailable** (cloud fallback) — test both.
- Works as **guest** and **member**; limit-reached state handled.
- Loading, empty and error states per `docs/DESIGN.md`.
- No new secrets, no article text persisted, no remote code in extension.
- Docs updated if behavior or API changed.

## Docs index (all in `docs/`)

| Doc | Read when |
|---|---|
| `ARCHITECTURE.md` + `architecture.svg` | Understanding the system: what runs where, data model, auth & quotas, security, cost |
| `DEVELOPMENT.md` | Run locally, env, tests, deploys, Remote Config |
| `API.md` | Adding/changing endpoints, calling the API |
| `GRAPHRAG.md` | Graph ingest, retrieval, communities |
| `PROMPTS.md` | Hybrid AI split, any prompt or structured output |
| `WEBSITE.md` / `EXTENSION.md` | App-specific work |
| `DESIGN.md` | Any UI work |
| `DECISIONS.md` | Why things are the way they are; add a row for new decisions |
| `SUBMISSION.md` | Devpost checklist, video, judge access |

## Skills & tooling

Shared for all contributors via `.claude/settings.json` and `.claude/skills/`. First-time setup: `./scripts/setup-claude.sh` (see `docs/DEVELOPMENT.md` → Contributor setup).

**Precedence:** `docs/DESIGN.md` is the source of truth for colors (Chrome palette), font (Inter) and components. frontend-design and Apple HIG skills give principles only; if they conflict with DESIGN.md, DESIGN.md wins. Repo docs (docs/*) win over generic Firebase skills (e.g. the API is `backend-py` on a Compute Engine VM, not App Hosting).

**Plugins**
- `firebase@firebase` (firebase/agent-skills): Firebase CLI, Auth, Firestore, rules, Remote Config, Hosting, AI Logic basics. Use: `firebase-basics`, `firebase-ai-logic-basics`, `firebase-auth-basics`, `firebase-firestore`, `firestore-rules-creation`, `firebase-security-rules-auditor`, `firebase-remote-config-basics`, `firebase-hosting-basics`, `firebase-data-connect-basics` (SQL Connect schema/queries). Ignore: analytics, crashlytics, app-hosting, extension-to-functions, xcode.
- `frontend-design@claude-plugins-official`: visual polish and design principles for new UI. DESIGN.md wins.
- `chrome-devtools-mcp@chrome-devtools-plugins`: Chrome DevTools MCP + skills. Debug the website/extension (console, network, performance, a11y, LCP).
- `ponytail@ponytail` (DietrichGebert/ponytail): lazy-senior-dev mode, auto-on via SessionStart hook. Simplest working solution, YAGNI. `/ponytail lite|full|ultra`, `/ponytail-review`, `/ponytail-help`.

**MCP servers** (both come with their plugins, so there's no `.mcp.json`)
- `firebase`: Firebase CLI MCP (projects, rules, emulators, Remote Config). Needs `firebase login` once.
- `chrome-devtools`: Chrome DevTools MCP.

**Repo skills** (`.claude/skills/`, ours)
- `firebase-hybrid-inference`: any change touching AI Logic / on-device prompts / ⚡☁️ badge.
- `firebase-app-check`: App Check init on web/extension, API `X-Firebase-AppCheck` middleware.
- `chrome-extension-mv3`: anything in `frontend/chromeExtension` (permissions, auth, extraction, release).
- `grounded-results`: any UI or API response carrying grounding → `<SourceList>` obligations.

**Vendored skills** (`.claude/skills/`, sources + licenses in `.claude/skills/THIRD_PARTY.md`)
- `vercel-react-best-practices`: writing/reviewing React for performance.
- `web-design-guidelines`: UI/accessibility review of web code.
- `hig-foundations`, `hig-patterns`, `hig-components-{content,controls,dialogs,layout,menus,search,status}`: Apple HIG principles (hierarchy, feedback, controls, loading states). Principles only. DESIGN.md wins.
