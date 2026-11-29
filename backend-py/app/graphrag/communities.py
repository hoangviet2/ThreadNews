"""Community build, the GraphRAG global index (docs/GRAPHRAG.md §5): Louvain over the entity co-occurrence edges."""

import networkx as nx

from app import db
from app.graphrag.text import jaccard


def stable_ids(groups: list[list[str]], old: list[dict], new_id) -> list[dict]:
    """Reuse an old id when member Jaccard ≥ 0.5; `changed` when membership moved > 20%. Pure."""
    taken: set[str] = set()
    out = []
    for g in groups:
        best = None
        for o in old:
            j = jaccard(g, o["members"])
            if o["id"] not in taken and j >= 0.5 and (not best or j > best[1]):
                best = (o["id"], j)
        if best:
            taken.add(best[0])
            out.append({"id": best[0], "changed": best[1] < 0.8})
        else:
            out.append({"id": new_id(), "changed": True})
    return out


def clusters(nodes: list[str], edges: list[tuple[str, str, int]]) -> list[list[str]]:
    g = nx.Graph()
    g.add_nodes_from(nodes)
    for a, b, w in edges:
        if a != b and a in g and b in g:
            g.add_edge(a, b, weight=g.get_edge_data(a, b, {"weight": 0})["weight"] + w)
    if not g.number_of_edges():
        return [[n] for n in nodes]
    return [sorted(c) for c in nx.community.louvain_communities(g, weight="weight", resolution=1, seed=42)]


async def build_communities(embed, summarize) -> dict:
    p = await db.pool()
    dirty = await p.fetchval("SELECT value FROM meta WHERE key='dirtyCommunityIds'") or []
    if not dirty:
        return {"processed": 0, "skipped": 0}

    degree = {r["id"]: r["degree"] for r in await p.fetch("SELECT id, degree FROM entity ORDER BY id")}
    edges = [(r["a"], r["b"], r["weight"]) for r in await p.fetch("SELECT a, b, weight FROM entity_edge ORDER BY a, b")]

    # Level 0 over entities (skip noise < 3), level 1 over the collapsed level-0 graph.
    l0 = [g for g in clusters(list(degree), edges) if len(g) >= 3]
    comm_of = {e: str(i) for i, g in enumerate(l0) for e in g}
    collapsed = [(comm_of[a], comm_of[b], w) for a, b, w in edges if a in comm_of and b in comm_of and comm_of[a] != comm_of[b]]
    l1 = [[e for i in group for e in l0[int(i)]] for group in clusters([str(i) for i in range(len(l0))], collapsed)]

    old = [{"id": r["id"], "level": r["level"], "members": r["member_ids"]} for r in await p.fetch("SELECT id, level, member_ids FROM community")]
    ids0 = stable_ids(l0, [o for o in old if o["level"] == 0], db.new_id)
    ids1 = stable_ids(l1, [o for o in old if o["level"] == 1], db.new_id)
    parent_of = {i: ids1[j]["id"] for j, members in enumerate(l1) for i, g in enumerate(l0) if set(g) <= set(members)}
    every = [
        *[{"level": 0, "members": g, "parent": parent_of.get(i), **ids0[i]} for i, g in enumerate(l0)],
        *[{"level": 1, "members": g, "parent": None, **ids1[j]} for j, g in enumerate(l1)],
    ]
    old_ids = {o["id"] for o in old}
    todo = [c for c in every if c["changed"] or c["id"] in dirty or ("new" in dirty and c["id"] not in old_ids)]

    for c in todo:
        c["key_entities"] = sorted(c["members"], key=lambda e: -degree.get(e, 0))[:15]
        ents = await p.fetch("SELECT name, type, description FROM entity WHERE id = ANY($1::text[])", c["key_entities"])
        stories = await p.fetch("SELECT id, title, status, last_updated_at FROM story WHERE entity_ids && $1::text[] LIMIT 10", c["key_entities"][:10])
        c["story_ids"] = [s["id"] for s in stories]
        changes = await p.fetch("SELECT subject, predicate, value FROM claim WHERE story_id = ANY($1::text[]) AND status='superseded' LIMIT 10", c["story_ids"])
        c["summary"] = await summarize(
            {
                "entities": [{"name": e["name"], "type": e["type"], "description": e["description"] or ""} for e in ents],
                "stories": [{"title": s["title"], "status": s["status"], "lastUpdatedAt": db.iso(s["last_updated_at"])} for s in stories],
                "changes": [f"{r['subject']} — {r['predicate']}: was {r['value']}" for r in changes],
            }
        )

    vecs = await embed([f"{c['summary'].title}\n{c['summary'].summary}" for c in todo]) if todo else []
    async with p.acquire() as conn, conn.transaction():
        for c, vec in zip(todo, vecs):
            await conn.execute(
                "INSERT INTO community (id, level, parent_id, title, summary, key_entity_ids, story_ids, member_ids, size, updated_at, embedding)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)"
                " ON CONFLICT (id) DO UPDATE SET level=$2, parent_id=$3, title=$4, summary=$5, key_entity_ids=$6, story_ids=$7, member_ids=$8, size=$9, updated_at=$10, embedding=$11",
                c["id"], c["level"], c["parent"], c["summary"].title, c["summary"].summary, c["key_entities"], c["story_ids"], c["members"], len(c["members"]), db.now(), vec,
            )
            if c["level"] == 0:
                await conn.execute("UPDATE entity SET community_id=$1 WHERE id = ANY($2::text[])", c["id"], c["members"])
                await conn.execute("UPDATE story SET community_id=$1 WHERE id = ANY($2::text[])", c["id"], c["story_ids"])
        # Unchanged communities: keep membership + hierarchy current without a new summary.
        for c in every:
            if c not in todo:
                await conn.execute("UPDATE community SET parent_id=$2, member_ids=$3, size=$4 WHERE id=$1", c["id"], c["parent"], c["members"], len(c["members"]))
        await conn.execute("DELETE FROM community WHERE NOT (id = ANY($1::text[]))", [c["id"] for c in every])
        # Keep anything marked dirty while this run was summarizing.
        current = await conn.fetchval("SELECT value FROM meta WHERE key='dirtyCommunityIds' FOR UPDATE") or []
        await conn.execute("UPDATE meta SET value=$1 WHERE key='dirtyCommunityIds'", [d for d in current if d not in dirty])
    return {"processed": len(todo), "skipped": len(every) - len(todo)}
