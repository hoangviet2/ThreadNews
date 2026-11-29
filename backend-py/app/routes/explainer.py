"""GET/POST /v1/explainer: one cached explainer per story, rebuilt only when a newer event exists."""

from fastapi import APIRouter, Depends

from app import config, db, quota
from app.ai import gemini, prompts
from app.ai.schemas import ExplainerOutput, ExplainerRequest
from app.deps import User, current_user
from app.errors import ApiError
from app.graphrag import search

router = APIRouter()


async def _latest_event(p, story_id: str) -> str | None:
    return await p.fetchval("SELECT id FROM event WHERE story_id=$1 ORDER BY date DESC LIMIT 1", story_id)


def _view(row, latest: str | None) -> dict:
    return {
        "storyId": row["story_id"],
        "generatedAt": db.iso(row["generated_at"]),
        "basedOnEventId": row["based_on_event_id"],
        "stale": bool(latest) and latest != row["based_on_event_id"],
        "sections": row["sections"],
        "grounding": row["grounding"],
    }


@router.get("/v1/explainer/{story_id}")
async def get_explainer(story_id: str, user: User = Depends(current_user)):
    p = await db.pool()
    row = await p.fetchrow("SELECT * FROM explainer WHERE story_id=$1", story_id)
    if not row:
        raise ApiError("not_generated", {"canGenerate": True})
    return _view(row, await _latest_event(p, story_id))


# Any tier: clients generate the explainer as soon as a story page opens. Quota only on a fresh one.
@router.post("/v1/explainer")
async def make_explainer(body: ExplainerRequest, user: User = Depends(current_user)):
    sid = body.storyId
    p = await db.pool()
    story = await p.fetchrow("SELECT embedding FROM story WHERE id=$1", sid)
    if not story:
        raise ApiError("not_found")
    latest = await _latest_event(p, sid)
    if (row := await p.fetchrow("SELECT * FROM explainer WHERE story_id=$1", sid)) and not _view(row, latest)["stale"]:
        return _view(row, latest)  # cached: free

    usage, refund = await quota.charge(user, "explainer", 2)
    try:
        cfg = await config.rc()
        qv = story["embedding"] if story["embedding"] is not None else []
        async with p.acquire() as conn:
            ctx = await search.story_context(conn, sid, qv, [], cfg["context_tokens_cloud"])
            bigger = search.community_context(await search.select_communities(conn, qv)) if cfg["enable_global_search"] and len(qv) else ""
        research = await gemini.grounded(
            cfg["model_cloud"], prompts.render(prompts.EXPLAINER_V2, context=(ctx or {}).get("context", ""), bigger=bigger), 0.4
        )
        out = await gemini.json_out(
            ExplainerOutput,
            cfg["model_fallback"],
            prompts.render(prompts.STRUCTURE_EXPLAINER_V1, notes=research["text"], sources=prompts.source_list(research["found"])),
            0.3,
        )
        sections = [s.model_dump(exclude_none=True) for s in out.sections]
        generated_at, based_on = db.now(), (ctx or {}).get("latestEventId") or ""
        await p.execute(
            "INSERT INTO explainer (story_id, sections, grounding, generated_at, model, based_on_event_id) VALUES ($1,$2,$3,$4,$5,$6)"
            " ON CONFLICT (story_id) DO UPDATE SET sections=$2, grounding=$3, generated_at=$4, model=$5, based_on_event_id=$6",
            sid, sections, research["grounding"], generated_at, cfg["model_cloud"], based_on,
        )
    except BaseException:
        await refund()
        raise
    return {
        "storyId": sid,
        "generatedAt": db.iso(generated_at),
        "basedOnEventId": based_on,
        "stale": False,
        "sections": sections,
        "grounding": research["grounding"],
        "usage": usage,
    }
