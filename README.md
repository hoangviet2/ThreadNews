# ThreadNews — is this article still true?

> Not another news app — a layer on any article that tells you if the story has moved on.

Built for **#BuildHybridAI 2026** with **Firebase AI Logic hybrid inference**: Gemini Nano runs on your computer first; the cloud (Gemini + Google Search) is used only when needed. A **knowledge graph with GraphRAG** remembers every story, so known stories are checked entirely on-device.

- **Website:** https://threadnews-4c8bd.web.app · **API docs:** https://threadnewsapi.136-67-251-179.sslip.io/docs
- **Extension:** download the latest `threadnews-extension.zip` from [Releases](../../releases) → see *Install the extension* below.
- **Demo video:** `<YouTube link>`

## What it does

Open any news article and ThreadNews answers:

- ✅ **Still current** — nothing material has changed. You get a short brief, the sources covering it, and can follow the story.
- 🕘 **Story has moved on** — a fact was revised, contradicted or overtaken by events (e.g. *death toll ~~12~~ → 30*). You get "what changed since this article" and a full explainer with timeline, background and the bigger picture.

## How hybrid inference is used

| Step | Runs | Why |
|---|---|---|
| Gatekeeper: is this news? any checkable claims? | **On-device** (Nano), cloud fallback | Private, instant, free — the article never leaves the browser |
| Summary, "explain simpler" | **On-device**, cloud fallback | Same |
| Check a story the graph already knows | **On-device** with GraphRAG context | No cloud call at all |
| Check a new story | **Cloud** (Gemini + Google Search) via our API | Needs fresh world knowledge |
| Explainer, cloud Q&A | **Cloud** with GraphRAG context | Long context + search |

Only extracted claims, entities and the headline ever leave the device.

## Tech

Firebase **AI Logic** (hybrid, `PREFER_ON_DEVICE`) · **Auth** (anonymous guests + Google) · **App Check** with reCAPTCHA Enterprise · **SQL Connect** (Cloud SQL for PostgreSQL + pgvector: the knowledge graph) · **Remote Config** · **Hosting**. API in Python (FastAPI) on a Compute Engine e2-micro behind Caddy, Gemini through Vertex AI with Google Search, scheduled jobs as systemd timers. React + Vite website, WXT + React Chrome extension.

See [ARCHITECTURE.md](ARCHITECTURE.md).

## Install the extension (judges)

1. Use **Chrome 148+ on desktop** (Windows, macOS, Linux). For on-device AI your machine needs ~22 GB free disk and a GPU with >4 GB VRAM or 16 GB RAM + 4 cores. Without it, everything still works via the cloud.
2. Download and unzip `threadnews-extension.zip` from Releases.
3. Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, pick the unzipped folder.
4. Open any news article, click the ThreadNews icon → side panel opens → **Enable on-device AI** (first time only; the model download can take a few minutes).
5. Guests get 3 cloud checks a day with no account.

On the website, open **Try it**, sign in with Google (free) and paste a link or headline. Access is free through December 16, 2026.

Check model status at `chrome://on-device-internals`.

## Run locally

```bash
pnpm i
cp frontend/website/.env.example frontend/website/.env.local          # fill in the public Firebase config
cp frontend/chromeExtension/.env.example frontend/chromeExtension/.env.local
pnpm dev         # website on :5173
pnpm dev:ext     # extension
pnpm test && pnpm typecheck
```

API (Python 3.12, `uv`): see [backend-py/README.md](backend-py/README.md) for tests, local runs and deployment. `backend/server` and `backend/graphRAG` are the previous TypeScript backend.

Local website development needs an App Check debug token (`VITE_APPCHECK_DEBUG_TOKEN`, registered in the Firebase console).

## Contributor setup (Claude Code)

Everyone gets the same plugins, skills and MCP servers from `.claude/settings.json` and `.claude/skills/` (MCP servers come with the plugins).

1. Clone the repo and `cd` into it.
2. Run `claude` and **trust the folder** when prompted (this also approves the project MCP servers).
3. Run `./scripts/setup-claude.sh` once. It installs the 4 project plugins; project settings alone don't always prompt for them.
4. Run `npx -y firebase-tools@latest login` once so the Firebase MCP can reach your projects (the emulators work without it).
5. Check: `/plugin` shows `firebase`, `frontend-design`, `chrome-devtools-mcp` and `ponytail` enabled; `/skills` lists the repo skills (`firebase-hybrid-inference`, `firebase-app-check`, `chrome-extension-mv3`, `grounded-results`) + the vendored ones; `claude mcp list` shows `firebase` and `chrome-devtools` connected.

Rules for which skill wins when they conflict: `CLAUDE.md` → *Skills & tooling*.

## Docs

[Architecture](ARCHITECTURE.md) · [API](docs/API.md) · [GraphRAG](docs/GRAPHRAG.md) · [Website](docs/WEBSITE.md) · [Extension](docs/EXTENSION.md) · [Prompts](docs/PROMPTS.md) · [Design](DESIGN.md) · [Deployment](docs/DEPLOYMENT.md) · [Testing](docs/TESTING.md)

## License

[MIT](LICENSE)
