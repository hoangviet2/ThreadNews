<p align="center">
  <img src="frontend/website/public/favicon.svg" alt="ThreadNews logo" width="120" height="120">
</p>

<h1 align="center">ThreadNews</h1>

<p align="center">
  <b>Is this article still true, or has the story moved on?<br>Not another news app: a layer on any article that tells you if the story has changed since it was written.</b>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/%23BuildHybridAI-2026-4285F4" alt="Built for #BuildHybridAI 2026">
  <img src="https://img.shields.io/badge/Firebase-AI%20Logic%20hybrid-FFCA28" alt="Firebase AI Logic hybrid inference">
  <img src="https://img.shields.io/badge/On--device-Gemini%20Nano-34A853" alt="On-device: Gemini Nano">
</p>

<p align="center">
  🎥 <b>Demo video:</b> <a href="https://youtu.be/IbgO2obi9Pc">YouTube</a> · 🌐 <b>Live website:</b> <a href="https://threadnews-4c8bd.web.app">threadnews-4c8bd.web.app</a> · 🧩 <b>Extension:</b> <a href="https://github.com/hoangviet2/ThreadNews/releases/latest">latest release</a> · 📝 <b>Devpost:</b> <a href="https://devpost.com/software/threadnews">threadnews</a>
</p>

<p align="center"><a href="#for-judges-try-it-in-2-minutes"><b>→ Judges: try it in 2 minutes</b></a></p>

---

## 💡 Inspiration: the problem

News articles don't update themselves. A link shared yesterday still says the death toll was 12 when it is now 30, that talks are planned when they already collapsed, that a bill is pending when it has passed. Readers land on old articles from search, social feeds and group chats every day, and nothing on the page tells them the story has moved on. Date warnings only say an article is old, not whether what it says is still right.

So we asked: *what if any article could tell you, right where you read it, whether its facts still hold?*

That's **ThreadNews**.

---

## 🚀 Innovation

- **Claim-level, not date-level.** A story is "moved on" only when a fact in the article was **revised, contradicted or overtaken**. More coverage alone is not a change.
- **On-device first.** Gemini Nano in Chrome reads the article; the article text never leaves the browser.
- **A knowledge graph that remembers every story.** Once one reader checks a story, the next reader's check runs **entirely on-device** against the graph (GraphRAG), with no cloud call.
- **No truth verdicts.** ThreadNews says "still current", "story has moved on" or "backed by N sources", never "true" or "fake".

### What's next

- Notifications when a followed story moves on
- More languages for the on-device gatekeeper and summary
- Chrome Web Store listing

---

## 🧭 User experience

Open any news article and ThreadNews answers:

- ✅ **Still current:** nothing material has changed. A short brief, the sources covering it, and Follow.
- 🕘 **Story has moved on:** a fact was revised, contradicted or overtaken (e.g. *death toll ~~12~~ → 30*). You get "what changed since this article" and a full explainer with timeline, background and the bigger picture.

Two clients, one backend:

- **Chrome extension (side panel):** click the icon on any article. A ⚡ badge shows the check ran on-device, ☁️ that it used the cloud.
- **Website:** paste a link or headline, open the full story page (timeline, what changed, sources, graph view), and ask questions about the story.

---

## 🤖 Use of AI (hybrid inference)

| Step | Runs | Why |
|---|---|---|
| Gatekeeper: is this news? any checkable claims? | **On-device** (Nano), cloud fallback | Private, instant, free: the article never leaves the browser |
| Summary, "explain simpler" | **On-device**, cloud fallback | Same |
| Check a story the graph already knows | **On-device** with GraphRAG context | No cloud call at all |
| Check a new story | **Cloud** (Gemini + Google Search grounding) via our API | Needs fresh world knowledge |
| Explainer, cloud Q&A | **Cloud** with GraphRAG context | Long context + search |

- Firebase **AI Logic** with `InferenceMode.PREFER_ON_DEVICE` in both clients ([`frontend/shared/src/ai`](frontend/shared/src/ai)); cloud fallback `gemini-3.5-flash-lite`.
- Every expensive cloud call (grounded check, explainer, embeddings) goes through our API, so per-user daily quotas can be enforced.
- Structured output everywhere: JSON schemas generated from Zod, validated on the way back. Grounded results always show Google Search suggestions and sources.
- Details: [PROMPTS.md](docs/PROMPTS.md), [GRAPHRAG.md](docs/GRAPHRAG.md).

### Claude is for coding, not in the product

The product's AI is **Gemini only** (Nano on-device, Gemini on Vertex AI in the cloud). We used **Claude Code** as our coding assistant; [`CLAUDE.md`](CLAUDE.md) and `.claude/skills/` are its project guide.

---

## 🛠️ Technical execution

### Architecture

![ThreadNews architecture](docs/architecture.svg)

| Piece | Tech | Runs on |
|---|---|---|
| Website | Vite + React + TS | Firebase Hosting |
| Extension | WXT + React + TS, MV3 side panel | GitHub Releases |
| On-device AI | Firebase AI Logic `PREFER_ON_DEVICE` (Gemini Nano) | The reader's Chrome |
| API + GraphRAG | Python 3.12, FastAPI | Compute Engine e2-micro behind Caddy |
| Knowledge graph | Cloud SQL PostgreSQL + pgvector, schema by Firebase SQL Connect | Cloud SQL |
| Client graph reads | Firebase Data Connect (read-only queries) | Firebase |
| Identity | Firebase Auth (anonymous guests + Google), App Check (reCAPTCHA Enterprise) | Firebase |
| Config | Remote Config (models, limits, thresholds) | Firebase |
| Server AI | Gemini on Vertex AI + Google Search grounding, `gemini-embedding-2` | Google Cloud |

Full write-up: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · decisions: [DECISIONS.md](docs/DECISIONS.md) · API contract: [API.md](docs/API.md) ([live docs](https://threadnewsapi.136-67-251-179.sslip.io/docs)).

### Security & privacy

- **Article text never leaves the device.** Only headline, publisher, date, URL, extracted claims and entities do.
- **Every API call is verified:** Firebase ID token + App Check token. Tier comes from the verified token, never from the database.
- **Quotas:** per-user daily limits (guests 3 cloud checks/day, members 50) plus a global AI budget, refunded on upstream failure.
- **Clients can't write the graph.** Data Connect is read-only; only the API writes, after Gemini + Search.
- **Extension bundles all code:** no remote scripts, no `eval`, no `<all_urls>` content script.

### Testing

```bash
pnpm test                         # shared TS: schemas, token budget, context diff, story helpers, check flow
pnpm typecheck
pnpm test:rules                   # Firestore rules (emulator)
cd backend-py && uv run pytest    # API logic (add TEST_DATABASE_URL for DB + route tests)
```

### Project structure

```
CLAUDE.md                 agent guide: rules, conventions, docs index
docs/                     all docs + architecture.svg
frontend/website          website (Vite + React) → Firebase Hosting
frontend/chromeExtension  Chrome extension (WXT, MV3 side panel)
frontend/shared           Zod schemas, on-device prompts, AI Logic wrapper, API client, story helpers, UI
backend-py                live API (FastAPI): routes, GraphRAG, jobs, server prompts, tests
dataconnect               SQL Connect schema (the graph tables) + read-only client queries
deploy                    VM startup script, systemd units/timers, Caddyfile
backend/database          Firestore rules, Remote Config template
backend/server, graphRAG  previous TypeScript backend (unused; seeding script)
```

### Getting started (local setup)

```bash
pnpm i
cp frontend/website/.env.example frontend/website/.env.local
cp frontend/chromeExtension/.env.example frontend/chromeExtension/.env.local
pnpm dev          # website on :5173 (leave Firebase vars empty for demo mode)
pnpm dev:ext      # extension (WXT, loads unpacked)
```

API, env variables, deploys and Remote Config: [DEVELOPMENT.md](docs/DEVELOPMENT.md).

---

## 🔥 Firebase & Google Cloud services we use

| Service | What we use it for |
|---|---|
| **Firebase AI Logic** (hybrid, `PREFER_ON_DEVICE`) | Gatekeeper, summary, on-device graph checks in both clients |
| **Firebase Auth** | Anonymous guests + Google members (upgrade keeps the uid) |
| **App Check** (reCAPTCHA Enterprise) | Protects the API and AI Logic; the extension gets tokens via the website's bridge page |
| **Firebase SQL Connect / Data Connect** | Owns the Postgres schema; read-only client queries for the story pages |
| **Remote Config** | Model names, quotas, thresholds, API URL |
| **Firebase Hosting** | The website |
| **Firestore** | Each user's on-device check history |
| **Vertex AI Gemini + Google Search grounding** | Checking new stories, explainers, embeddings |
| **Cloud SQL + pgvector, Compute Engine, Secret Manager** | Graph store, API host, secrets |

---

## Team

- **Viet (Ben) Hoang** · [@hoangviet2](https://github.com/hoangviet2)

Licensed under the [MIT License](LICENSE).

---

## For judges: try it in 2 minutes

**Website** (no install): open **[threadnews-4c8bd.web.app](https://threadnews-4c8bd.web.app)** → **Try it**, sign in with Google (free), paste a news link or headline. Open the full story page for the timeline and "what changed". Access is free through December 16, 2026.

**Extension:**

1. Use **Chrome 148+ on desktop** (Windows, macOS, Linux). For on-device AI the machine needs ~22 GB free disk and a GPU with >4 GB VRAM, or 16 GB RAM + 4 cores. Without it everything still works via the cloud.
2. Download `threadnews-extension.zip` from the **[latest release](https://github.com/hoangviet2/ThreadNews/releases/latest)** and unzip it.
3. Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, pick the unzipped folder.
4. Open any news article, click the ThreadNews icon → the side panel opens → **Enable on-device AI** (first time only; the model download can take a few minutes).
5. Guests get 3 cloud checks a day with no account; sign in with Google for more.

Model status: `chrome://on-device-internals`.
