"""Copy the Firestore graph and user data into Postgres. Safe to re-run: existing rows are left alone.

uv run python -m scripts.migrate_firestore_to_pg     (needs ADC and the same DB env as the API)
"""

import asyncio
from datetime import datetime, timezone

from firebase_admin import firestore

from app import db, quota
from app.deps import firebase_app


def ts(v, default=None):
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc)
    return db.parse_date(v) if isinstance(v, str) else default


def vec(v):
    return [float(x) for x in v] if v is not None else None


async def insert(p, table: str, row: dict) -> int:
    cols = ", ".join(row)
    args = ", ".join(f"${i + 1}" for i in range(len(row)))
    status = await p.execute(f"INSERT INTO {table} ({cols}) VALUES ({args}) ON CONFLICT DO NOTHING", *row.values())
    return int(status.split()[-1])


async def main() -> None:
    fs = firestore.client(firebase_app())
    p = await db.pool()
    now = db.now()
    counts: dict[str, int] = {}

    async def copy(table: str, rows) -> None:
        for row in rows:
            counts[table] = counts.get(table, 0) + await insert(p, table, row)

    def docs(name):
        return ((d.id, d.to_dict()) for d in fs.collection(name).stream())

    await copy("story", (
        {"id": i, "title": d.get("title") or "", "summary": d.get("summary"), "status": d.get("status") or "current",
         "last_updated_at": ts(d.get("lastUpdatedAt"), now), "last_checked_at": ts(d.get("lastCheckedAt")), "created_at": ts(d.get("createdAt"), now),
         "follower_count": d.get("followerCount") or 0, "community_id": d.get("communityId"), "entity_ids": d.get("entityIds") or [],
         "entity_norms": d.get("entityNorms") or [], "last_grounding": d.get("lastGrounding"), "embedding": vec(d.get("embedding"))}
        for i, d in docs("kg_stories")
    ))
    await copy("event", (
        {"id": i, "story_id": d["storyId"], "date": d.get("date") or "", "headline": d.get("headline") or "", "description": d.get("description"),
         "source_ids": d.get("sourceIds") or [], "created_at": ts(d.get("createdAt"), now), "embedding": vec(d.get("embedding"))}
        for i, d in docs("kg_events")
    ))
    await copy("claim", (
        {"id": i, "story_id": d["storyId"], "event_id": d.get("eventId") or "", "claim_key": d.get("claimKey") or "", "subject": d.get("subject") or "",
         "predicate": d.get("predicate") or "", "value": d.get("value") or "", "as_of": d.get("asOf"), "status": d.get("status") or "current",
         "superseded_by": d.get("supersededBy"), "reason": d.get("reason"), "source_ids": d.get("sourceIds") or [], "created_at": ts(d.get("createdAt"), now),
         "embedding": vec(d.get("embedding"))}
        for i, d in docs("kg_claims")
    ))
    await copy("entity", (
        {"id": i, "name": d.get("name") or "", "norm_name": d.get("normName") or "", "type": d.get("type") or "thing", "aliases": d.get("aliases") or [],
         "description": d.get("description"), "description_updated_at": ts(d.get("createdAt"), now), "degree": d.get("degree") or 0,
         "community_id": d.get("communityId"), "created_at": ts(d.get("createdAt"), now), "embedding": vec(d.get("embedding"))}
        for i, d in docs("kg_entities")
    ))
    await copy("source", (
        {"id": i, "url": d.get("url") or "", "publisher": d.get("publisher") or "", "title": d.get("title"), "published_at": d.get("publishedAt"),
         "story_id": d.get("storyId"), "first_seen_at": ts(d.get("firstSeenAt"), now)}
        for i, d in docs("kg_sources")
    ))
    await copy("community", (
        {"id": i, "level": d.get("level") or 0, "parent_id": d.get("parentId"), "title": d.get("title") or "", "summary": d.get("summary") or "",
         "key_entity_ids": d.get("keyEntityIds") or [], "story_ids": d.get("storyIds") or [], "member_ids": d.get("memberIds") or [],
         "size": d.get("size") or 0, "updated_at": ts(d.get("updatedAt"), now), "embedding": vec(d.get("embedding"))}
        for i, d in docs("kg_communities")
    ))
    await copy("explainer", (
        {"story_id": i, "sections": d.get("sections") or [], "grounding": d.get("grounding"), "generated_at": ts(d.get("generatedAt"), now),
         "model": d.get("model") or "", "based_on_event_id": d.get("basedOnEventId") or ""}
        for i, d in docs("kg_explainers")
    ))

    graph = fs.document("kg_meta/entityGraph_0").get().to_dict() or {}
    await copy("entity_edge", (
        dict(zip(("a", "b"), key.split("|")), relation="co-mentioned", weight=int(weight)) for key, weight in (graph.get("edges") or {}).items()
    ))
    # The snapshot document was once wiped by a bad merge; the edge records still have every pair.
    await copy("entity_edge", (
        dict(zip(("a", "b"), sorted((d["from"], d["to"]))), relation=(d.get("props") or {}).get("relation") or "co-mentioned", weight=int(d.get("weight") or 1))
        for _, d in docs("kg_edges") if d.get("type") == "RELATED_TO" and d.get("fromType") == "entity"
    ))
    state = fs.document("kg_meta/state").get().to_dict() or {}
    if dirty := state.get("dirtyCommunityIds"):
        await copy("meta", [{"key": "dirtyCommunityIds", "value": dirty}])

    for user in fs.collection("users").list_documents():
        await copy("check_record", (
            {"id": c.id, "uid": user.id, "created_at": ts(d.get("createdAt"), now), "article_url": d.get("articleUrl") or "", "url_hash": d.get("urlHash") or "",
             "headline": d.get("headline") or "", "publisher": d.get("publisher"), "published_at": d.get("publishedAt"), "claims": d.get("claims") or [],
             "entities": d.get("entities") or [], "story_id": d.get("storyId"), "result": d.get("result") or {}, "inference": d.get("inference") or "cloud",
             "source": d.get("source") or "cloud_check"}
            for c in user.collection("checks").stream() for d in [c.to_dict()]
        ))
        await copy("follow", (
            {"uid": user.id, "story_id": f.id, "article_url": d.get("articleUrl") or "", "followed_at": ts(d.get("followedAt"), now),
             "last_seen_event_id": d.get("lastSeenEventId"), "last_notified_at": ts(d.get("lastNotifiedAt"))}
            for f in user.collection("follows").stream() for d in [f.to_dict()]
        ))

    day = quota.utc_day()
    for owner in fs.collection("usage").list_documents():
        d = owner.collection("days").document(day).get().to_dict() or {}
        await copy("usage", (
            {"uid": owner.id, "day": day, "feature": k, "count": int(v), "updated_at": now} for k, v in d.items() if isinstance(v, int)
        ))

    print(counts)
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
