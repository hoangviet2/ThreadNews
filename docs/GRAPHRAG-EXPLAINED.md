# How GraphRAG works in ThreadNews

> **2026-11-29:** the code now lives in `backend-py/app` (Python). Storage moved from Firestore to **PostgreSQL + pgvector** (tables `story`, `event`, `claim`, `entity`, `source`, `community`, `explainer`, `entity_edge`; schema in `dataconnect/schema/schema.gql`), the API from Cloud Functions to a **Compute Engine VM**, Cloud Scheduler to systemd timers, and Gemini is called through Vertex AI. The thresholds, prompts and claim-versioning rules below are unchanged. Of the known gaps in §6, all four are fixed.

A walkthrough of what the code does today. The design spec is [`GRAPHRAG.md`](GRAPHRAG.md).
Code: `backend/graphRAG/src` (logic), `backend/server/src/routes` (API), `frontend/shared/src` (client side).

## 1. The idea

**RAG** (retrieval-augmented generation) means: before asking a model, fetch relevant facts and put them in the prompt.
**GraphRAG** stores those facts as connected records instead of loose text chunks: a *story* has *events*, events assert *claims*, claims are about *entities*, and everything points to *sources*.

That lets ThreadNews:

- notice that a value changed (the old claim is kept and linked to the new one);
- answer from what it already knows, without a new web search;
- fit one story's facts into the small on-device model;
- answer wider questions from clusters of related entities ("communities").

## 2. The pipeline

```mermaid
flowchart TD
  A[Article in browser] --> B[Gemini Nano: extract claims + entities]
  B --> C["POST /v1/graph/retrieve"]
  C -->|known story, checked < 6 h ago| D[Diff in code + Nano summary]
  C -->|unknown or stale| E["POST /v1/check"]
  E --> F[Gemini + Google Search: research]
  F --> G[Gemini: turn notes into JSON]
  G --> H[Ingest into the graph]
  H --> I[(Firestore)]
  I --> C
  I --> J[Hourly: build communities]
  J --> I
```

Article text stays in the browser. Only headline, publisher, date, URL, claims and entities are sent.

### Step 1: Check from the browser (`flow/check-flow.ts`)

1. Nano decides whether the page is news and extracts claims (`subject / predicate / value`) and entities.
2. The client asks `/v1/graph/retrieve` for the matching story.
3. If the story is **fresh**, the check finishes on the device: code compares the claims, then Nano adds fuzzy matches and writes the summary.
4. Otherwise it calls `/v1/check`.

### Step 2: Cloud check (`routes/check.ts`)

1. Embed the request and look for a matching story.
2. If that story is fresh, return a code-only comparison (no quota, no generation).
3. Otherwise charge quota, then make two Gemini calls:
   - **research**: `gemini-3.8-flash` with Google Search;
   - **structure**: `gemini-3.5-flash-lite` turns the notes into JSON, validated with Zod.
4. Ingest the JSON into the graph, save the check to the user's history, and respond.

### Step 3: Ingest (`ingest.ts`)

| Order | What happens |
|---|---|
| 1 | Skip if this `checkId` was already ingested. |
| 2 | Embed story, events, claims and entities (`gemini-embedding-2`, 768 numbers each). |
| 3 | **Entities:** match by exact name, then alias, then similarity ≥ 0.90. Otherwise create. |
| 4 | **Story:** match if `0.7 × similarity + 0.3 × entity overlap ≥ 0.82`, or similarity alone ≥ 0.88. Otherwise create. |
| 5 | **Sources:** clean the URL (drop tracking parameters) and use its hash as the ID. |
| 6 | **Events:** merge if same date and headline similarity ≥ 0.9. |
| 7 | **Claims:** version them (below). |
| 8 | **Edges:** link everything, and count entities that appear together. |
| 9 | Update the story, mark communities as needing a rebuild, write in batches of 400. |

**Claim versioning** is the core of "has the story moved on?". Each claim has a key such as `earthquake-in-x::death-toll`. Common synonyms ("deaths", "fatalities") map to one predicate.

| Incoming claim | Result |
|---|---|
| No claim with this key | new, `current` |
| Same value | add the sources to the existing claim |
| Sources disagree | both `disputed` |
| Different value, not older | new one `current`, old one `superseded`, linked by `SUPERSEDES` |
| Different value, older date | stored as already `superseded` |

Once any claim is superseded, the story is `moved_on` and stays that way.

Example: yesterday the graph stored `death toll = 12`. Today's search reports 30. The graph now holds `12 [superseded → 30]` and `30 [current]`, so a reader of the old article sees "12 → 30".

### Step 4: Retrieval (`search.ts`)

**Local (one story)**

1. Load the story, its latest 12 events, up to 60 claims, 20 entities and 10 sources.
2. Score each item by similarity to the query, multiplied by recency (claims and events) and priority (claims the article mentions ×3, disputed ×2, latest 3 events ×2).
3. Pack the best ones into **1,500 tokens** (on-device) or **8,000** (cloud). A claim's versions are never split.

The model receives plain lines:

```
STORY s1 "Earthquake in X" status=moved_on updated=… checked=…
EVENT e1 2026-11-22 "M6.8 quake strikes X" src=a1
CLAIM c1 [superseded→c2] earthquake in X :: death toll = 12 (asOf 2026-11-22) src=a1 reason=revised
CLAIM c2 [current] earthquake in X :: death toll = 30 (asOf 2026-11-23) src=a2
SOURCE a2 Reuters 2026-11-23 "Death toll climbs to 30" url=https://…
```

**Global (wider questions)**

1. Find the 3 closest top-level communities and up to 2 children of each.
2. **Map:** ask `flash-lite` the question once per community summary.
3. **Reduce:** `gemini-3.8-flash` merges the useful answers with the story context.

**Keyword search** (Explore page): the 12 nearest stories, re-ranked as `0.7 × similarity + 0.3 × keyword match`.

### Step 5: Communities (`communities.ts`)

Runs hourly, and stops after one read if nothing changed.

1. Load the entity graph from `kg_meta/entityGraph_0`.
2. Run **Louvain clustering** (`graphology`) to group closely connected entities (level 0; groups under 3 are ignored).
3. Cluster those groups again (level 1).
4. Keep the old ID when membership overlaps by at least 50%.
5. Summarize new or changed communities with `flash-lite`, then embed the summary.

## 3. How data is stored

Everything is in **Firestore** (`(default)`, `nam5`). There is no separate graph or vector database.

| Collection | Holds | Main fields |
|---|---|---|
| `kg_stories` | one per story | title, summary, status, lastCheckedAt, entityIds, embedding |
| `kg_events` | dated developments | storyId, date, headline, sourceIds, embedding |
| `kg_claims` | versioned facts | storyId, claimKey, value, asOf, status, supersededBy, embedding |
| `kg_entities` | people, orgs, places, things | name, aliases, type, degree, communityId, embedding |
| `kg_sources` | articles cited | url, publisher, title, publishedAt |
| `kg_edges` | typed links | from, to, type, weight |
| `kg_communities` | entity clusters | level, parentId, summary, memberIds, embedding |
| `kg_explainers` | cached explainers | sections, grounding, basedOnEventId |
| `kg_meta` | bookkeeping | entity graph snapshot, rebuild flags, ingest markers |

- **Graph links in practice:** retrieval follows ID fields (`storyId`, `entityIds`, `sourceIds`, `supersededBy`). `kg_edges` is written but not currently read; clustering uses the snapshot in `kg_meta`.
- **Similarity search:** Firestore vector indexes with cosine distance (`backend/database/firestore.indexes.json`).
- **Access:** only the server writes `kg_*`. Signed-in clients can read them (the website does so for story pages), except `kg_meta`.
- **User data:** `users/{uid}/checks`, `users/{uid}/follows`, `usage/{uid}/days/{day}`.

## 4. Services used

| Service | Job |
|---|---|
| Chrome's Gemini Nano via **Firebase AI Logic** | on-device extraction, graph check, short answers (cloud fallback) |
| **Cloud Functions 2nd gen** | API (Hono) and scheduled jobs |
| **Firestore** | graph storage and vector search |
| **Gemini API** (`@google/genai`, API key) | research, structuring, summaries, embeddings |
| **Google Search grounding** | finds newer reporting |
| **Cloud Scheduler** | `communities` hourly, `recheck` every 6 h (followed stories, ≤ 25), `cleanup` daily |
| **Secret Manager** | `GEMINI_API_KEY`, `CRON_SECRET` |
| **Remote Config** | model names, limits, thresholds |
| **Firebase Auth + App Check** | verifies every API request |

## 5. API endpoints

| Endpoint | Uses the graph to | Who |
|---|---|---|
| `POST /v1/graph/retrieve` | return packed context | guest, member |
| `POST /v1/graph/search` | find stories by keyword | guest, member |
| `POST /v1/check` | search, compare, ingest | guest (3/day), member (50/day) |
| `GET /v1/explainer/:id` | read a cached explainer | guest, member |
| `POST /v1/explainer` | write one (cached until a newer event) | member |
| `POST /v1/ask` | answer a question, local or global | member |

## 6. Known gaps (code vs. intent)

- **Synonyms are only half applied.** The server keys claims with synonym mapping; the comparison in `frontend/shared/src/graph/context.ts` does not. "deaths" and "death toll" won't match there.
- **Global ask can exceed its budget.** Up to 9 communities are mapped plus 1 reduce, but the request is charged 7 AI calls.
- **Global retrieve isn't member-only.** `/v1/ask` requires a member; `/v1/graph/retrieve` with `mode: "global"` does not.
- **One snapshot document** holds the entity graph, so Firestore's 1 MB document limit caps its size.
