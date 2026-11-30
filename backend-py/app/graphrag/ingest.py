"""Indexing (docs/GRAPHRAG.md §3). Idempotent per check id. One embedding batch, one transaction."""

from app import db
from app.ai.schemas import GraphExtraction
from app.graphrag.claims import fact_key, norm_name, norm_value
from app.graphrag.text import canonical_url, cosine, overlap, url_hash

_INGEST_LOCK = 0x7468  # one ingest at a time: no duplicate stories or entities from concurrent checks.


def version_claim(known: list[dict], value: str, as_of: str | None, disputed: bool) -> tuple[str, str | None]:
    """Claim versioning for one claim key (docs/GRAPHRAG.md §3.2.5). Pure. Returns (action, other claim id)."""
    if same := next((k for k in known if norm_value(k["value"]) == norm_value(value)), None):
        return "same", same["id"]
    live = sorted((k for k in known if k["status"] != "superseded"), key=lambda k: k["as_of"] or "", reverse=True)
    if not live:
        return "new", None
    cur = live[0]
    if disputed:
        return "dispute", cur["id"]
    if as_of and cur["as_of"] and as_of < cur["as_of"]:
        return "older", cur["id"]
    return "supersede", cur["id"]


def story_match_score(cos: float, query_entities: list[str], story_entities: list[str], cfg: dict) -> tuple[float, bool]:
    """0.7·cosine + 0.3·entity overlap ≥ threshold, or cosine alone ≥ story_match_cosine. Pure (ADR-019)."""
    score = 0.7 * cos + 0.3 * overlap(query_entities, story_entities) if query_entities else cos
    high = cos >= cfg["story_match_cosine"]
    return max(score, cos if high else 0), score >= cfg["story_match_threshold"] or high


def same_thread(cos: float, query_entities: list[str], story_entities: list[str], cfg: dict) -> bool:
    """Looser second pass: a later article in the same thread. One of the article's first 3 names is among the
    story's first 5 (its main subjects, kept first in entity_norms) and cosine ≥ story_related_cosine. Pure."""
    return cos >= cfg["story_related_cosine"] and bool(set(query_entities[:3]) & set(story_entities[:5]))


async def match_story(conn, query_vec, entity_norms: list[str], cfg: dict) -> tuple[str, float] | None:
    rows = await conn.fetch(
        "SELECT id, entity_norms, 1 - (embedding <=> $1) AS cos FROM story WHERE embedding IS NOT NULL ORDER BY embedding <=> $1 LIMIT 5",
        query_vec,
    )
    best = None
    for r in rows:
        score, ok = story_match_score(r["cos"], entity_norms, r["entity_norms"], cfg)
        if ok and (not best or score > best[1]):
            best = (r["id"], score)
    if best:
        return best
    # No near-duplicate: join the closest story about the same main subject, so the thread stays one story.
    related = next((r for r in rows if same_thread(r["cos"], entity_norms, r["entity_norms"], cfg)), None)
    return (related["id"], related["cos"]) if related else None


async def _resolve_entity(conn, type_: str, n: str, vec, threshold: float):
    """Exact name, then alias, then similarity ≥ threshold."""
    row = await conn.fetchrow("SELECT id, community_id FROM entity WHERE norm_name=$1 AND type=$2 LIMIT 1", n, type_)
    row = row or await conn.fetchrow("SELECT id, community_id FROM entity WHERE $1 = ANY(aliases) AND type=$2 LIMIT 1", n, type_)
    if row:
        return row
    near = await conn.fetch(
        "SELECT id, community_id, type, 1 - (embedding <=> $1) AS cos FROM entity WHERE embedding IS NOT NULL ORDER BY embedding <=> $1 LIMIT 3", vec
    )
    return next((r for r in near if r["type"] == type_ and r["cos"] >= threshold), None)


def _union(a: list, b: list) -> list:
    return list(dict.fromkeys([*a, *b]))


def attach_target(events: list[dict], day: str) -> str | None:
    """The event an article joins: the latest one on or before its day. None → it predates them all (new event). Pure."""
    on_or_before = [e for e in events if e["date"][:10] <= day]
    return max(on_or_before, key=lambda e: e["date"])["id"] if on_or_before else None


async def attach_article(story_id: str, src: dict) -> None:
    """A check matched a known story without a cloud check (fresh graph, still current): add the article as a source
    and put it on the timeline, so earlier events lead up to it. No AI call. Idempotent."""
    sid = url_hash(src["url"])
    p = await db.pool()
    async with p.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock($1)", _INGEST_LOCK)
        events = [dict(r) for r in await conn.fetch("SELECT id, date, source_ids FROM event WHERE story_id=$1 LIMIT 50", story_id)]
        if any(sid in e["source_ids"] for e in events):
            return
        now = db.now()
        await conn.execute(
            "INSERT INTO source (id, url, publisher, title, published_at, story_id, first_seen_at) VALUES ($1,$2,$3,$4,$5,$6,$7)"
            " ON CONFLICT (id) DO UPDATE SET published_at=coalesce(source.published_at, $5), story_id=$6",
            sid, canonical_url(src["url"]), src["publisher"], src["title"], src.get("publishedAt"), story_id, now,
        )
        day = (src.get("publishedAt") or db.iso(now))[:10]
        if target := attach_target(events, day):
            await conn.execute("UPDATE event SET source_ids = array_append(source_ids, $2) WHERE id=$1", target, sid)
        else:
            await conn.execute(
                "INSERT INTO event (id, story_id, date, headline, source_ids, created_at) VALUES ($1,$2,$3,$4,$5,$6)",
                db.new_id(), story_id, day, src["title"] or src["publisher"], [sid], now,
            )


async def ingest(embed, x: GraphExtraction, cfg: dict, check_id: str, story_id: str | None = None, grounding: dict | None = None) -> dict:
    p = await db.pool()
    if prev := await p.fetchrow("SELECT story_id, status, created FROM ingest_marker WHERE check_id=$1", check_id):
        return dict(prev)

    vecs = await embed(
        [
            f"{x.story.title}\n{x.story.summary}",
            *[f"{e.headline}\n{e.description}" for e in x.events],
            *[f"{c.subject} {c.predicate} {c.value}" for c in x.claims],
            *[f"{e.name}\n{e.description}" for e in x.entities],
        ]
    )
    it = iter(vecs)
    story_vec = next(it)
    event_vecs = [next(it) for _ in x.events]
    claim_vecs = [next(it) for _ in x.claims]
    entity_vecs = [next(it) for _ in x.entities]

    async with p.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock($1)", _INGEST_LOCK)
        if prev := await conn.fetchrow("SELECT story_id, status, created FROM ingest_marker WHERE check_id=$1", check_id):
            return dict(prev)
        return await _write(conn, x, cfg, check_id, story_id, grounding, story_vec, event_vecs, claim_vecs, entity_vecs)


async def _write(conn, x, cfg, check_id, story_id, grounding, story_vec, event_vecs, claim_vecs, entity_vecs) -> dict:
    now = db.now()

    # Entities first, so story matching can use entity overlap.
    resolved = [await _resolve_entity(conn, e.type, norm_name(e.name), v, cfg["entity_merge_threshold"]) for e, v in zip(x.entities, entity_vecs)]
    entity_id: dict[str, str] = {}
    entity_norms: list[str] = []
    dirty: set[str] = set()
    for e, vec, hit in zip(x.entities, entity_vecs, resolved):
        n = norm_name(e.name)
        aliases = [a for a in dict.fromkeys([n, *map(norm_name, e.aliases)]) if a]
        entity_norms.append(n)
        if hit:
            entity_id[e.tempId] = hit["id"]
            dirty.add(hit["community_id"] or "new")
            await conn.execute(
                "UPDATE entity SET aliases = (SELECT array_agg(DISTINCT a) FROM unnest(aliases || $2::text[]) a) WHERE id=$1", hit["id"], aliases
            )
        else:
            entity_id[e.tempId] = eid = db.new_id()
            dirty.add("new")
            await conn.execute(
                "INSERT INTO entity (id, name, norm_name, type, aliases, description, description_updated_at, degree, created_at, embedding)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,0,$7,$8)",
                eid, e.name, n, e.type, aliases, e.description, now, vec,
            )

    if not story_id:
        match = await match_story(conn, story_vec, entity_norms, cfg)
        story_id = match[0] if match else db.new_id()
    story = await conn.fetchrow("SELECT * FROM story WHERE id=$1", story_id)
    created = story is None

    for s in x.sources:
        await conn.execute(
            "INSERT INTO source (id, url, publisher, title, published_at, story_id, first_seen_at) VALUES ($1,$2,$3,$4,$5,$6,$7)"
            " ON CONFLICT (id) DO UPDATE SET url=$2, publisher=$3, title=$4, published_at=coalesce($5, source.published_at), story_id=$6",
            url_hash(s.url), canonical_url(s.url), s.publisher, s.title, s.publishedAt, story_id, now,
        )

    # Events: merge into one with the same date and a near-identical headline.
    known_events = [] if created else await conn.fetch("SELECT id, date, source_ids, embedding FROM event WHERE story_id=$1 LIMIT 50", story_id)
    event_id: dict[str, str] = {}
    for e, vec in zip(x.events, event_vecs):
        src = [url_hash(u) for u in e.sourceUrls]
        hit = next((k for k in known_events if k["date"] == e.date and cosine(k["embedding"], vec) >= 0.9), None)
        if hit:
            eid = hit["id"]
            await conn.execute("UPDATE event SET source_ids=$2 WHERE id=$1", eid, _union(hit["source_ids"], src))
        else:
            eid = db.new_id()
            await conn.execute(
                "INSERT INTO event (id, story_id, date, headline, description, source_ids, created_at, embedding) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
                eid, story_id, e.date, e.headline, e.description, src, now, vec,
            )
        event_id[e.tempId] = eid
    first_event = next(iter(event_id.values()), "")

    # Claims: oldest first, replacements last, so supersede chains build in order.
    known = [] if created else [dict(r) for r in await conn.fetch("SELECT id, claim_key, value, as_of, status, source_ids FROM claim WHERE story_id=$1 LIMIT 200", story_id)]
    claim_id: dict[str, str] = {}
    moved_on = False

    async def create(c, key, vec, src, status, superseded_by=None, reason=None) -> str:
        cid = db.new_id()
        await conn.execute(
            "INSERT INTO claim (id, story_id, event_id, claim_key, subject, predicate, value, as_of, status, superseded_by, reason, source_ids, created_at, embedding)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)",
            cid, story_id, event_id.get(c.eventTempId, first_event), key, c.subject, c.predicate, c.value, c.asOf, status, superseded_by, reason, src, now, vec,
        )
        known.append({"id": cid, "claim_key": key, "value": c.value, "as_of": c.asOf, "status": status, "source_ids": src})
        return cid

    async def set_status(cid: str, status: str, superseded_by=None, reason=None) -> None:
        await conn.execute(
            "UPDATE claim SET status=$2, superseded_by=coalesce($3, superseded_by), reason=coalesce($4, reason) WHERE id=$1", cid, status, superseded_by, reason
        )
        next(k for k in known if k["id"] == cid)["status"] = status

    for c, vec in sorted(zip(x.claims, claim_vecs), key=lambda cv: (bool(cv[0].replaces), cv[0].asOf or "")):
        key = fact_key(c.subject, c.predicate)
        src = [url_hash(u) for u in c.sourceUrls]
        disputed = bool(c.disputedBy)
        action, other = version_claim([k for k in known if k["claim_key"] == key], c.value, c.asOf, disputed)
        if action == "same":
            cid = other
            k = next(k for k in known if k["id"] == other)
            k["source_ids"] = _union(k["source_ids"], src)
            await conn.execute("UPDATE claim SET source_ids=$2 WHERE id=$1", cid, k["source_ids"])
        elif action == "new":
            cid = await create(c, key, vec, src, "disputed" if disputed else "current")
        elif action == "supersede":
            reason = c.replaces.reason if c.replaces else "revised"
            cid = await create(c, key, vec, src, "current")
            await set_status(other, "superseded", cid, reason)
            moved_on = True
        elif action == "dispute":
            cid = await create(c, key, vec, src, "disputed")
            await set_status(other, "disputed")
        else:  # older value: stored as history
            cid = await create(c, key, vec, src, "superseded", other, "revised")
            moved_on = True
        claim_id[c.tempId] = cid

    # Mentions + entity co-occurrence.
    mention_count: dict[str, int] = {}
    by_event: dict[str, set[str]] = {}
    claim_event = {c.tempId: c.eventTempId for c in x.claims}
    for m in x.mentions:
        ent = entity_id.get(m.entityTempId)
        if not ent:
            continue
        mention_count[ent] = mention_count.get(ent, 0) + 1
        if ev := m.eventTempId or (m.claimTempId and claim_event.get(m.claimTempId)):
            by_event.setdefault(ev, set()).add(ent)
    pairs: dict[tuple[str, str], str] = {}
    for r in x.relations:
        a, b = entity_id.get(r.a), entity_id.get(r.b)
        if a and b and a != b:
            pairs[tuple(sorted((a, b)))] = r.relation
    for ents in by_event.values():
        ordered = sorted(ents)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1 :]:
                pairs.setdefault((a, b), "co-mentioned")
    for (a, b), relation in pairs.items():
        await conn.execute(
            "INSERT INTO entity_edge (a, b, relation, weight) VALUES ($1,$2,$3,1) ON CONFLICT (a, b) DO UPDATE SET weight = entity_edge.weight + 1, relation=$3",
            a, b, relation,
        )
        await conn.execute("UPDATE entity SET degree = degree + 1 WHERE id = ANY($1::text[])", [a, b])

    # Story fields.
    old = story or {}
    top = [i for i, _ in sorted(mention_count.items(), key=lambda kv: -kv[1])]
    entity_ids = list(dict.fromkeys([*old.get("entity_ids", []), *top, *entity_id.values()]))[:20]
    norms = list(dict.fromkeys([*old.get("entity_norms", []), *entity_norms]))[:40]
    dates = [d for d in [old.get("last_updated_at"), *(db.parse_date(e.date) for e in x.events)] if d]
    latest = max(dates) if dates else now
    status = "moved_on" if moved_on or old.get("status") == "moved_on" else "current"
    await conn.execute(
        "INSERT INTO story (id, title, summary, status, last_updated_at, last_checked_at, created_at, follower_count, entity_ids, entity_norms, last_grounding, embedding)"
        " VALUES ($1,$2,$3,$4,$5,$6,$6,0,$7,$8,$9,$10)"
        " ON CONFLICT (id) DO UPDATE SET summary=$3, status=$4, last_updated_at=$5, last_checked_at=$6, entity_ids=$7, entity_norms=$8,"
        " last_grounding=coalesce($9, story.last_grounding), embedding=$10",
        story_id, x.story.title, x.story.summary, status, latest, now, entity_ids, norms, grounding, story_vec,
    )

    if dirty:
        old_dirty = await conn.fetchval("SELECT value FROM meta WHERE key='dirtyCommunityIds' FOR UPDATE") or []
        await conn.execute(
            "INSERT INTO meta (key, value) VALUES ('dirtyCommunityIds', $1) ON CONFLICT (key) DO UPDATE SET value=$1", _union(old_dirty, sorted(dirty))
        )
    await conn.execute(
        "INSERT INTO ingest_marker (check_id, story_id, status, created, at) VALUES ($1,$2,$3,$4,$5)", check_id, story_id, status, created, now
    )
    return {"story_id": story_id, "status": status, "created": created}
