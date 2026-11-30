"""POST /v1/check: cloud check with Google Search + GraphRAG context, ingested into the graph before responding."""

import json
import logging
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends

from app import config, db, quota
from app.ai import gemini, prompts
from app.ai.schemas import CheckAndExtract, CheckRequest, SourceOut
from app.deps import User, current_user
from app.graphrag import context, search
from app.graphrag.claims import norm_name
from app.graphrag.ingest import attach_article, ingest, match_story
from app.graphrag.text import url_hash

router = APIRouter()
CHECK_CALLS = 2  # research (grounded) + structure


def article_source(req: dict) -> dict | None:
    """The article as a graph source, only when articleUrl is a real http(s) URL (pasted text sends "pasted-text")."""
    u = urlsplit(req["articleUrl"])
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    return {
        "url": req["articleUrl"],
        "publisher": req.get("publisher") or u.hostname.removeprefix("www."),
        "title": req["headline"],
        "publishedAt": req.get("publishedAt"),
    }


async def join_story(story_id: str, req: dict) -> None:
    """The reader's article joins the matched story's timeline (fresh-graph checks skip ingest). Never fails the check."""
    if not (own := article_source(req)):
        return
    try:
        await attach_article(story_id, own)
    except Exception:
        logging.exception("attach failed for story %s", story_id)


async def cloud_check(cfg: dict, req: dict, ctx: dict | None) -> tuple[CheckAndExtract, dict | None]:
    """Research → structure. Shared by /v1/check, the recheck job and seeding."""
    claims = json.dumps(req["claims"], separators=(",", ":"), ensure_ascii=False)
    last = ctx and ctx.get("lastUpdatedAt")
    dates = sorted(d for d in (req.get("publishedAt"), last) if d)
    research = await gemini.grounded(
        cfg["model_cloud"],
        prompts.render(
            prompts.CHECK_RESEARCH_V3,
            headline=req["headline"],
            publisher=req.get("publisher") or "unknown publisher",
            published_at=req.get("publishedAt") or "unknown",
            url=req["articleUrl"] or "n/a",
            claims=claims,
            last_updated=last or "never",
            context=(ctx or {}).get("context", ""),
            after=dates[-1] if dates else "the article's publication",
        ),
    )
    out = await gemini.json_out(
        CheckAndExtract,
        cfg["model_fallback"],
        prompts.render(prompts.STRUCTURE_CHECK_V2, notes=research["text"], claims=claims, sources=prompts.source_list(research["found"])),
    )
    # The reader's own article is a source of the story ("You are here" on the timeline).
    own = article_source(req)
    if own and all(url_hash(s.url) != url_hash(own["url"]) for s in out.extraction.sources):
        out.extraction.sources.append(SourceOut(**own))
    return out, research["grounding"]


@router.post("/v1/check")
async def check(body: CheckRequest, user: User = Depends(current_user)):
    req = body.model_dump()
    cfg = await config.rc()
    p = await db.pool()
    [qv] = await gemini.embed([search.query_text(req["headline"], req["claims"])])
    async with p.acquire() as conn:
        story_id = req["storyId"]
        if not story_id and (match := await match_story(conn, qv, [norm_name(e) for e in req["entities"]], cfg)):
            story_id = match[0]
        ctx = await search.story_context(conn, story_id, qv, req["claims"], cfg["context_tokens_cloud"]) if story_id else None

    # Cache: the graph was checked recently → deterministic diff against it, no quota.
    if ctx and search.is_fresh(ctx["lastCheckedAt"], cfg["graph_freshness_hours"]):
        await join_story(ctx["storyId"], req)
        parsed = context.parse_context(ctx["context"])
        changes, disputed = context.diff_claims(req["claims"], parsed)
        return {
            "storyId": ctx["storyId"],
            "status": "moved_on" if changes else "disputed" if disputed else "current",
            "summary": ctx["summary"],
            "changes": changes,
            "sources": context.context_sources(parsed),
            "grounding": ctx["lastGrounding"],
            "cached": True,
            "checkedAt": ctx["lastCheckedAt"],
        }

    usage, refund = await quota.charge(user, "check", CHECK_CALLS)
    try:
        out, grounding = await cloud_check(cfg, req, ctx)
    except BaseException:
        await refund()
        raise

    check_id = db.new_id()
    checked_at = db.now()
    # Pre-match missed? Ingest matches again on the structured result, a richer signal. A failed ingest never fails the check.
    sid = ctx and ctx["storyId"]
    try:
        sid = (await ingest(gemini.embed, out.extraction, cfg, check_id, story_id=sid, grounding=grounding))["story_id"]
    except Exception:
        logging.exception("ingest failed for check %s", check_id)
    sid = sid or db.new_id()

    result = out.check.model_dump(exclude_none=True)
    response = {
        "storyId": sid,
        **result,
        "sources": [s.model_dump(exclude_none=True) for s in out.extraction.sources],
        "grounding": grounding,
        "cached": False,
        "checkedAt": db.iso(checked_at),
        "checkId": check_id,
        "usage": usage,
    }
    try:
        await p.execute(
            "INSERT INTO check_record (id, uid, created_at, article_url, url_hash, headline, publisher, published_at, claims, entities, story_id, result, inference, source)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,'cloud','cloud_check')",
            check_id, user.uid, checked_at, req["articleUrl"], url_hash(req["articleUrl"]), req["headline"], req["publisher"], req["publishedAt"],
            req["claims"], req["entities"], sid, result,
        )
    except Exception:
        logging.exception("check history write failed for check %s", check_id)
    return response
