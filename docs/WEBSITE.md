# WEBSITE.md — frontend/website

Vite + React + TypeScript SPA on **Firebase Hosting** (`https://threadnews-4c8bd.web.app`). Shares UI (`frontend/shared/src/ui`), schemas, prompts, the AI wrapper, the check flow and the story helpers (`frontend/shared`) with the extension. UI rules: `DESIGN.md`.

## Purpose

1. **Paste-a-link / paste-text checks** for people without the extension (and the easiest path for judges).
2. **Story / explainer** pages (the extension's "Open full story on ThreadNews" lands here, at `/app/story/:id?u=<article URL>`).
3. **Ask about this story**, **story graph view**, **followed stories**.

## Stack

| Concern | Choice |
|---|---|
| Build | Vite 8, TypeScript strict |
| Routing | React Router (data routers) |
| Server state | TanStack Query (API + Data Connect reads via hooks in `frontend/shared/src/react/hooks.ts`) |
| Graph reads | Firebase Data Connect generated SDK (`frontend/shared/src/dataconnect-sdk`), loaded on first use |
| UI | Tailwind + shadcn/ui + `frontend/shared/src/ui` |
| Graph view | Cytoscape.js (lazy-loaded chunk) |
| Forms | native + Zod |
| Firebase | `firebase/app`, `auth`, `app-check` (reCAPTCHA Enterprise), `remote-config`, `ai`, `data-connect`, `firestore` (check history only) |

## Routes

| Path | Page | Auth | Notes |
|---|---|---|---|
| `/` | Landing | any | Product pitch, install CTA (no sign-in here) |
| `/app` | Home | any | Input (URL or text), example chips, recent stories |
| `/check` | Check result | any | Runs the flow on pasted input; URL param `?u=` for a link |
| `/explore` | Explore | any | Keyword search over known stories (`/v1/graph/search`) |
| `/story/:storyId`, `/app/story/:storyId` | Story / explainer | any | Graph data from Data Connect; explainer from the API; Ask; story map. With `?u=` the status is the reader's article's |
| `/story/:storyId/graph` | Full-screen graph | any | Deep link from explainer |
| `/following` | Followed stories | member | Guest → UpgradePrompt |
| `/settings` | Settings | any | On-device AI toggle/status, reading level, theme, privacy note, sign out |
| `/about` | About / privacy | any | What data is sent, hybrid explanation |
| `*` | 404 | | |

## Paste-a-link flow

Browsers can't fetch arbitrary article HTML (CORS), and we don't proxy article bodies. So:
- **Text pasted** → full flow (gatekeeper + summary on-device, then retrieve/check).
- **Link pasted** → we use the URL + whatever the user pastes as the headline/lead (prompt them: "Paste the headline or first paragraph too for best results"). If only a URL is given, `/v1/check` runs with headline = URL slug-derived text and claims = [] → the server's grounded research finds the story by URL (Gemini + Search), and returns claims in its structured output.
- Recommend the extension for one-click checks.

## Module layout

```
frontend/website/src
  main.tsx, app.tsx        providers + routes (landing at /, app at /app)
  platform.ts              initializeApp, App Check (ReCaptchaEnterpriseProvider), auth, Remote Config, AI Logic engine,
                           API client (base URL: Remote Config api_base_url → VITE_API_BASE_URL), Data Connect story source,
                           Firestore check writer
  appcheck-bridge.ts       hidden page that mints App Check tokens for the extension
  routes/                  landing, home, check, explore, story, story-graph, following, settings, about, not-found
  components/              site-chrome, check-input, graph-key
frontend/shared/src
  flow/check-flow.ts       the check state machine (shared with the extension)
  react/hooks.ts           useAuth, useMe, useCheckFlow, useStory, useExplainer, useRecentStories, useOnDevice, …
  graph/story.ts           storyChanges, articleSource, articleStatus, articleEventId
  ui/                      StatusBadge, CheckResultView, ChangeCard, SourceList, Timeline, AskBox, FollowButton, …
```

## Check flow state machine (`frontend/shared/src/flow/check-flow.ts`)

```
idle → extracting → gatekeeping ─┬─ not_news → done
                                 └─ retrieving ─┬─ fresh story → graph_checking (on-device) → done
                                                └─ unknown/stale → cloud_checking (API) → done
any → error(kind)  where kind ∈ quota | budget | network | upstream | invalid
```
Summary streams in parallel from `gatekeeping` onward. Result object = `CheckViewModel` (status, summary, changes, sources, grounding, inference, storyId, cached).

## Story page (`routes/story.tsx`)

Data:
- `useStory(id)` → Data Connect `StoryBundle` (story, events, claims, sources) — read-only, no API quota.
- **Status badge:** with `?u=<article URL>` (how the extension and the check page link here) the page shows `articleStatus(bundle, u)`: one of that article's claims superseded → "story has moved on", disputed → disputed, else "still current". This matches the check the reader just saw. Without `?u=` it shows the story-wide status, which stays "moved on" once any article in the story was overtaken (ADR-022). The article is found among the sources with `canonicalUrl()` (no `www.`, tracking params or trailing slash), the same normalization ingest uses.
- "What changed" (superseded chains, `storyChanges()`) renders only when the status isn't "still current".
- `GET /v1/explainer/:id` → sections. If `404 not_generated`, the page calls `POST /v1/explainer` right away (any tier, quota `explainer`); guests past their quota get an UpgradePrompt and the graph-derived parts still render.
- Sections render with citation chips → `SourceList` (with Search suggestions). The timeline marks "You are here" (`articleEventId()`).

Layout ≥1024px: content column + sticky rail (Ask, story map). Order: What changed → Background → Bigger picture → Timeline → Known vs disputed → Glossary.

Share: `/story/:id` is the canonical shareable link (opens as guest for anyone).

Env, deploy and hosting config: [DEVELOPMENT.md](DEVELOPMENT.md). Auth: [ARCHITECTURE.md](ARCHITECTURE.md) → Auth & quotas.

## Performance budget

- `/` is the landing page (no sign-in there); the app starts at `/app`.
- Initial JS ≤ 250 KB gzip (Cytoscape and explainer serif font lazy-loaded).
- LCP ≤ 2.5 s on fast 3G-ish profile for `/`.
- No layout shift from skeleton → content.

## Done checklist

- Works with Nano and without; guest and member; offline banner when network drops (on-device summary still works on pasted text).
- Lighthouse a11y ≥ 95.
- Search suggestions rendered on every grounded result.
