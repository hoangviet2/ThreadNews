# GRAPHRAG.md — knowledge graph & retrieval

Code: `backend-py/app/graphrag` (Python, used by the API routes and the jobs). Storage: Cloud SQL for PostgreSQL + pgvector; schema in `dataconnect/schema/schema.gql`, summarized in [ARCHITECTURE.md](ARCHITECTURE.md) → Data model. Client-side helpers (context parsing, diff, story helpers) live in `frontend/shared/src/graph`. The previous TypeScript version (`backend/graphRAG`, Firestore) follows the same steps.

**In short:** a story has dated events; events assert claims (`subject / predicate / value`); claims are about entities and point to sources. When a value changes, the old claim stays and is marked `superseded`, which is how "what changed" is computed. One story's facts pack small enough for Nano; clusters of related entities (communities) answer wider questions.

## 1. Why

News stories are graphs: events in time, claims that get revised, people/orgs involved, sources that agree or disagree. Storing that structure lets us:
1. Compute **"what changed"** deterministically (claims versioned by `claimKey`, linked by `superseded_by`).
2. **Match** different articles to the same story.
3. Check known stories **on-device** — a packed subgraph fits Nano's context.
4. Only ask the cloud for news **after** the graph's last update.
5. Give the explainer a **bigger picture** (communities) and power **grounded Q&A**.

## 2. Pipeline at a glance

```
INDEXING  (API: /v1/check before responding, recheck job, /internal/admin/seed)
  GraphExtraction (from Gemini) → canonicalize → match story → resolve entities
  → upsert events → version claims → co-occurrence edges → embeddings → dirty community ids   (one transaction)

COMMUNITIES (systemd timer: python -m app.jobs.communities, hourly, only if dirty)
  entity_edge rows → networkx → Louvain L0 → Louvain L1 → stable ids → summaries → embeddings

RETRIEVAL  (API: /v1/graph/retrieve, /v1/ask, /v1/explainer)
  local:  query → embed → story match → 2-hop expand → rank → pack (token budget)
  global: query → embed → communities L1 → children L0 → map (per community) → reduce
```

## 3. Indexing

### 3.1 Input — `GraphExtraction` (from the structuring step, see `docs/PROMPTS.md#extract`)
```ts
{
  story:    { title: string; summary: string },
  events:   { tempId: string; date: string; headline: string; description: string; sourceUrls: string[] }[],
  claims:   { tempId: string; eventTempId: string; subject: string; predicate: string; value: string;
              asOf?: string; sourceUrls: string[]; disputedBy?: string[];          // urls that disagree
              replaces?: { value: string; reason: "revised"|"contradicted"|"overtaken" } }[],
  entities: { tempId: string; name: string; type: "person"|"org"|"place"|"thing"; description: string; aliases: string[] }[],
  mentions: { claimTempId?: string; eventTempId?: string; entityTempId: string }[],
  relations:{ a: string; b: string; relation: string }[],                        // entity tempIds
  sources:  { url: string; publisher: string; title: string; publishedAt?: string }[]
}
```
Caps (Zod): ≤ 10 events, ≤ 30 claims, ≤ 20 entities, ≤ 15 sources.

### 3.2 Steps (`backend-py/app/graphrag/ingest.py`, idempotent per `checkId` via `ingest_marker`)
1. **Canonicalize** source URLs (strip tracking params, lower host, drop `www.`, fragments and trailing slash) → `urlHash = sha256(url)[:32]`. The same `canonicalUrl` exists in `frontend/shared/src/graph/context.ts`, so the website can find the reader's article among a story's sources.
2. **Match story**
   - If `storyId` provided → use it.
   - Else embed `title + summary`; pgvector nearest 5 on `story.embedding`; score = `0.7·cos + 0.3·overlap(entityNames)` (ADR-015); accept best if ≥ `story_match_threshold` (0.82), or if cosine alone ≥ `story_match_cosine` (0.88); with no query entities the score is the cosine (ADR-019). Else, same thread: join the closest story whose first 5 names include one of the article's first 3 and whose cosine ≥ `story_related_cosine` (0.80, ADR-020). Else create a new story.
3. **Resolve entities** (`_resolve_entity`)
   - `normName` = lowercase, strip punctuation/diacritics, collapse spaces, drop honorifics ("president", "mr").
   - Exact `normName` or alias hit (same `type`) → existing entity; add new aliases.
   - Else embed `name + description`; pgvector nearest 3 on `entity.embedding`, same type, cos ≥ `entity_merge_threshold` (0.90) → merge.
   - Else create.
4. **Upsert events**: same story + same date + headline cos ≥ 0.9 → merge `sourceIds`; else create.
5. **Version claims** (`version_claim`, `graphrag/claims.py`)
   - `claimKey = slug(subject) + "::" + slug(canonicalPredicate(predicate))` — `canonicalPredicate` maps synonyms ("deaths", "fatalities", "killed" → "death toll"; "price", "cost" → "price"; …) from `frontend/shared/src/graph/predicates.json` (shared by server and client).
   - Find the current claim with the same `claimKey` in the story:
     - none → create `current`.
     - same normalized value → add sources (no new node).
     - different value and newer `asOf`/source date → create new `current`, mark old `superseded`, set `superseded_by` and `reason` (from `replaces.reason`, default `revised`).
     - sources disagree at the same time (`disputedBy` non-empty) → `disputed`.
6. **Links**: stored as id columns (`story_id`, `event_id`, `source_ids[]`, `entity_ids[]`). Only entity co-occurrence is a table, `entity_edge` (+1 weight per co-mention), because the communities job clusters it.
7. **Embeddings**: one batch call to `gemini-embedding-2` for all new nodes (768-d, re-normalized). Text per node: story `title + summary`; event `headline + description`; claim `subject + predicate + value`; entity `name + description`.
8. **Story fields**: `lastUpdatedAt = max(event.date)`, `lastCheckedAt = now`, `status = moved_on` if any claim became superseded in this ingest, `entityIds` = top 20 by mentions.
9. **Dirty**: add touched `community_id`s (or `"new"`) to the dirty list in `meta`.
10. All writes in one Postgres transaction; `ingest_marker` is written last, so a failed ingest is retried in full.

## 4. Local search (`graphrag/search.py`: `local_search`, `story_context`, `rank_and_pack`)

Input: `{ headline, claims[], entities[], question?, storyId?, budget }`.

1. **Query text** = question ?? `headline + " | " + claims.map(c => c.subject+" "+c.predicate+" "+c.value).join("; ")`.
2. **Story**: given `storyId`, or story match as in §3.2.2 (no create). None → return `{ storyId: null }`.
3. **Expand (≤ 2 hops, a few indexed queries):**
   - events: `WHERE story_id = s ORDER BY date DESC LIMIT 12`
   - claims: `WHERE story_id = s LIMIT 60` (current + superseded + disputed)
   - entities: `story.entity_ids` (≤ 20)
   - sources: ids referenced by the selected claims (≤ 10)
4. **Rank** each candidate node:
   `score = relevance × recency × priority`
   - relevance = cos(query embedding, node embedding)
   - recency = `exp(-ageDays / 7)` (events/claims), 1 for entities
   - priority: claim whose `claimKey` matches an article claim ×3 (and its whole supersede chain); latest 3 events ×2; disputed claims ×2; others ×1
5. **Pack** to budget (`device` 1,500 tokens, `cloud` 8,000; ~4 chars/token): story header first, then by score, keeping every chain intact.
6. **Fresh** = `now − story.lastCheckedAt < graph_freshness_hours` (6 h).

### Context format (what models see)
```
STORY s_01JD "Earthquake in X" status=moved_on updated=2026-11-24T02:10Z checked=2026-11-24T03:00Z
EVENT e1 2026-11-22 "M6.8 quake strikes X" src=s1,s2
EVENT e4 2026-11-23 "Toll revised as rescue teams reach villages" src=s2,s5
CLAIM c1 [superseded→c3] earthquake in X :: death toll = 12 (asOf 2026-11-22) src=s1
CLAIM c3 [current] earthquake in X :: death toll = 30 (asOf 2026-11-23) src=s2,s5
CLAIM c5 [disputed] earthquake in X :: magnitude = 6.8 | 7.1 src=s1|s6
ENTITY n2 org "Red Cross" — humanitarian organization coordinating relief in X
SOURCE s2 Reuters 2026-11-23 "Death toll in X quake climbs to 30"
```
Models are told to cite ids (`c3`, `s2`) — the UI maps them to chips.

### On-device graph check = code first, Nano second
1. **Deterministic diff** (`diffClaims` in `frontend/shared/src/graph/context.ts`; `diff_claims` on the server): map each article claim to a `claimKey`; if the graph's current value differs → candidate `Change` (old = article value, new = graph value, reason from the edge).
2. **Nano** only resolves fuzzy cases (claims that don't map cleanly) and writes the one-line summary, with the packed context. Output validated by `CheckResult`.
3. Status: any change → `moved_on`; disputed claims only → `disputed`; else `current`.

The website's story page applies the same idea to the reader's article (`articleStatus()`, ADR-022): one of the article's claims superseded → moved on, disputed → disputed, else still current. The story-wide status stays `moved_on` once anything in the story was overtaken.

## 5. Communities (global index) — `graphrag/communities.py`

Run by the hourly systemd timer (`python -m app.jobs.communities`; exits early if nothing is dirty).

1. Load `entity_edge` → `networkx` undirected weighted graph (entities as nodes, co-mention weights as edges).
2. `networkx.community.louvain_communities` (resolution 1.0, seed 42) → **level 0** communities.
3. Collapse level 0 into a community graph (edge weight = sum of cross edges) → Louvain again → **level 1**.
4. **Stable ids**: match each new community to an old one by Jaccard of members ≥ 0.5 → reuse id; else new id.
5. **Summarize** only communities that are new, dirty, or changed membership > 20%:
   input = top 15 entities by degree (name, type, description), top 10 stories (title, status, lastUpdatedAt), up to 10 recent superseded claims. Model `gemini-3.5-flash-lite` → `{ title, summary (≤ 120 words) }`. Embed summary.
6. Upsert `community`, set `community_id` on entities and stories (story's community = majority of its entities), clear dirty ids.
7. Skip communities with < 3 entities (noise).

## 6. Global search (`select_communities`, `routes/ask.py`) — members

1. Embed question (or story summary for the explainer's "bigger picture").
2. pgvector nearest 3 on `community.embedding` where `level = 1`; for each, its top-2 level-0 children by similarity.
3. **Map**: for each selected community (≤ 6), `gemini-3.5-flash-lite`: "Using only this summary, answer or reply NONE" → partial answers with community ids.
4. **Reduce**: `gemini-3.8-flash` merges non-NONE partials + the local context of the current story → final answer with citations (community ids + source ids).

## 7. Ask router (on-device)
Nano classifies the question: `local` (about this story's facts, people, numbers, timeline) vs `global` (causes, patterns, "why does this keep happening", comparisons to other events). Guests get `local` answers; `global` shows UpgradePrompt plus the best local answer.

## 8. Seeding (`backend/server/scripts/seed.mjs` → `/internal/admin/seed`)
- A JSON file of `CheckRequest` objects (none committed; pass its path to `pnpm seed`): 10–20 real recent stories with known developments. Pick **3 demo stories**: one clearly *still current*, one clearly *moved on* (a revised number), one *disputed*. Make 2–3 share entities so communities form.
- The script calls the same ingest path (admin mode, bypasses quota) and then runs the community build once.
- Re-run is safe (idempotent by `checkId = hash(seed url)`).

## 9. Evaluation (see [DEVELOPMENT.md](DEVELOPMENT.md) → Test)
Golden stories: article claims + expected status + expected changes. Pure logic (claim keys, versioning, story match thresholds, packing, URL canonicalization, quota race) is covered by `backend-py/tests`.
Metrics: status accuracy (target ≥ 85%), change precision (≥ 80%), false "moved on" rate (≤ 10%), entity merge spot check (20 pairs).

## 10. Costs per operation (approx.)

| Operation | Postgres | Gemini calls |
|---|---|---|
| Local retrieve | a few indexed queries (cached 10 min without a question) | 1 embedding |
| Cloud check + ingest (new story) | 1 transaction, ~40–110 rows | 1 grounded + 1 structure + 1 embedding batch |
| Community build (dirty) | full `entity_edge` read + upserts | 1 summary + 1 embedding per changed community |
| Global ask | ≤ 6 community rows | 1 embedding + ≤ 6 map + 1 reduce |

## Known limits

- The story-wide status is sticky (once anything was overtaken it stays `moved_on`), so the website shows the reader's article status when opened with `?u=` (DECISIONS 022).
- Rate limiting and the retrieve cache are in memory per worker: fine for one VM.
