"""Retrieval (docs/GRAPHRAG.md §4 local, §6 global). The context format must stay parseable by the clients."""

import math
from datetime import timedelta

from app import db
from app.graphrag.claims import fact_key, norm_name
from app.graphrag.ingest import match_story
from app.graphrag.text import cosine, tokens

_KIND_ORDER = {"event": 0, "claim": 1, "entity": 2, "source": 3}


def rank_and_pack(header: str, nodes: list[dict], budget: int) -> dict:
    """Pick nodes by score until the budget is full, never splitting a group (supersede chain). Pure."""
    groups: dict[str, list[dict]] = {}
    for n in nodes:
        groups.setdefault(n.get("group") or n["id"], []).append(n)
    used = tokens(header)
    chosen: list[dict] = []
    for g in sorted(groups.values(), key=lambda g: -max(n["score"] for n in g)):
        t = sum(tokens(n["line"]) + 1 for n in g)
        if used + t > budget:
            continue
        chosen += g
        used += t
    position = {id(n): i for i, n in enumerate(nodes)}
    chosen.sort(key=lambda n: (_KIND_ORDER[n["kind"]], position[id(n)]))
    return {"context": "\n".join([header, *[n["line"] for n in chosen]]), "nodeIds": [n["id"] for n in chosen], "tokenEstimate": used}


def _q(s) -> str:
    return " ".join(str(s or "").replace('"', " ").split("\n")).replace("\r", " ").strip()


def _minute(d) -> str:
    return db.iso(d)[:16] + "Z" if d else "undefined"


def _recency(date: str | None) -> float:
    d = db.parse_date(date)
    return math.exp(-max(0.0, (db.now() - d) / timedelta(days=1)) / 7) if d else 0.5


def is_fresh(last_checked_at, hours: float) -> bool:
    if not last_checked_at:
        return False
    d = db.parse_date(last_checked_at) if isinstance(last_checked_at, str) else last_checked_at
    return db.now() - d < timedelta(hours=hours)


def query_text(headline: str, claims: list[dict], question: str | None = None) -> str:
    return question if question is not None else f"{headline} | " + "; ".join(f"{c['subject']} {c['predicate']} {c['value']}" for c in claims)


async def story_context(conn, story_id: str, query_vec, article_claims: list[dict], budget: int) -> dict | None:
    """Load one story's subgraph and pack it for a model."""
    s = await conn.fetchrow("SELECT * FROM story WHERE id=$1", story_id)
    if not s:
        return None
    events = await conn.fetch("SELECT * FROM event WHERE story_id=$1 ORDER BY date DESC LIMIT 12", story_id)
    claims = await conn.fetch("SELECT * FROM claim WHERE story_id=$1 ORDER BY created_at, id LIMIT 60", story_id)
    entities = await conn.fetch("SELECT * FROM entity WHERE id = ANY($1::text[])", list(s["entity_ids"][:20]))

    freq: dict[str, int] = {}
    for row in [*claims, *events]:
        for sid in row["source_ids"]:
            freq[sid] = freq.get(sid, 0) + 1
    src_ids = [i for i, _ in sorted(freq.items(), key=lambda kv: -kv[1])][:10]
    sources = await conn.fetch("SELECT * FROM source WHERE id = ANY($1::text[])", src_ids)

    article_keys = {fact_key(c["subject"], c["predicate"]) for c in article_claims}
    nodes = []
    for i, e in enumerate(events):
        src = ",".join(e["source_ids"])
        line = f'EVENT {e["id"]} {e["date"]} "{_q(e["headline"])}"' + (f" src={src}" if src else "")
        nodes.append({"id": e["id"], "kind": "event", "line": line, "score": cosine(query_vec, e["embedding"]) * _recency(e["date"]) * (2 if i < 3 else 1)})
    for c in claims:
        src = ",".join(c["source_ids"])
        tag = f"superseded→{c['superseded_by']}" if c["status"] == "superseded" and c["superseded_by"] else c["status"]
        line = f"CLAIM {c['id']} [{tag}] {_q(c['subject'])} :: {_q(c['predicate'])} = {_q(c['value'])}"
        line += f" (asOf {c['as_of']})" if c["as_of"] else ""
        line += f" src={src}" if src else ""
        line += f" reason={c['reason']}" if c["status"] == "superseded" and c["reason"] else ""
        priority = (3 if c["claim_key"] in article_keys else 1) * (2 if c["status"] == "disputed" else 1)
        nodes.append({"id": c["id"], "kind": "claim", "group": c["claim_key"], "line": line, "score": cosine(query_vec, c["embedding"]) * _recency(c["as_of"]) * priority})
    for e in entities:
        line = f'ENTITY {e["id"]} {e["type"]} "{_q(e["name"])}" — {_q(e["description"])}'
        nodes.append({"id": e["id"], "kind": "entity", "line": line, "score": cosine(query_vec, e["embedding"]) * 0.8})
    for x in sources:
        day = (x["published_at"] or "")[:10]
        line = f'SOURCE {x["id"]} {_q(x["publisher"])}' + (f" {day}" if day else "") + f' "{_q(x["title"])}" url={x["url"]}'
        nodes.append({"id": x["id"], "kind": "source", "line": line, "score": 0.3})

    header = f'STORY {story_id} "{_q(s["title"])}" status={s["status"]} updated={_minute(s["last_updated_at"])} checked={_minute(s["last_checked_at"])}'
    return {
        "storyId": story_id,
        "title": s["title"],
        "summary": s["summary"] or "",
        "status": s["status"],
        "lastUpdatedAt": db.iso(s["last_updated_at"]),
        "lastCheckedAt": db.iso(s["last_checked_at"]),
        "lastGrounding": s["last_grounding"],
        "latestEventId": events[0]["id"] if events else None,
        **rank_and_pack(header, nodes, budget),
    }


async def local_search(conn, embed, req: dict, cfg: dict) -> dict:
    """POST /v1/graph/retrieve, mode=local."""
    [qv] = await embed([query_text(req["headline"], req["claims"], req["question"])])
    story_id, score = req["storyId"], 1.0
    if not story_id:
        match = await match_story(conn, qv, [norm_name(e) for e in req["entities"]], cfg)
        if not match:
            return {"storyId": None}
        story_id, score = match
    budget = cfg["context_tokens_device" if req["budget"] == "device" else "context_tokens_cloud"]
    ctx = await story_context(conn, story_id, qv, req["claims"], budget)
    if not ctx:
        return {"storyId": None}
    return {**ctx, "matchScore": score, "fresh": is_fresh(ctx["lastCheckedAt"], cfg["graph_freshness_hours"])}


def search_score(query: str, cos: float, text: str) -> tuple[float, float]:
    """Keyword relevance: 0.7·cosine + 0.3·share of query words found in the story text. Pure."""
    words = [w for w in norm_name(query).split(" ") if len(w) > 2]
    hay = norm_name(text)
    kw = sum(w in hay for w in words) / len(words) if words else 0.0
    return 0.7 * cos + 0.3 * kw, kw


async def search_stories(conn, query_vec, query: str, limit: int = 8) -> list[dict]:
    rows = await conn.fetch(
        "SELECT id, title, summary, status, last_updated_at, entity_norms, 1 - (embedding <=> $1) AS cos FROM story"
        " WHERE embedding IS NOT NULL ORDER BY embedding <=> $1 LIMIT 12",
        query_vec,
    )
    hits = []
    for r in rows:
        score, kw = search_score(query, r["cos"], f"{r['title']} {r['summary'] or ''} {' '.join(r['entity_norms'])}")
        # gemini-embedding-2 scores unrelated same-domain queries ~0.60–0.66, real matches ~0.69+.
        if kw > 0 or r["cos"] >= 0.68:
            hits.append({"storyId": r["id"], "title": r["title"], "summary": r["summary"] or "", "status": r["status"], "lastUpdatedAt": db.iso(r["last_updated_at"]), "score": score})
    return sorted(hits, key=lambda h: -h["score"])[:limit]


async def select_communities(conn, query_vec) -> list[dict]:
    """Global entry points: top-3 level-1 communities + their 2 nearest level-0 children (§6.2)."""
    sql = "SELECT id, level, title, summary FROM community WHERE level=$1 AND embedding IS NOT NULL ORDER BY embedding <=> $2 LIMIT $3"
    top = await conn.fetch(sql, 1, query_vec, 3)
    if not top:
        return [dict(r) for r in await conn.fetch(sql, 0, query_vec, 6)]
    children = []
    for t in top:
        children += await conn.fetch(
            "SELECT id, level, title, summary FROM community WHERE parent_id=$1 AND embedding IS NOT NULL ORDER BY embedding <=> $2 LIMIT 2", t["id"], query_vec
        )
    return [dict(r) for r in [*top, *children]]


def community_context(hits: list[dict]) -> str:
    return "\n".join(f'COMMUNITY {c["id"]} "{_q(c["title"])}" — {_q(c["summary"])}' for c in hits)
