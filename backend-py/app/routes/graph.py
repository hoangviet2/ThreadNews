"""POST /v1/graph/retrieve (local subgraph or global communities) and /v1/graph/search (keywords)."""

import time

from fastapi import APIRouter, Depends

from app import config, db, quota
from app.ai import gemini
from app.ai.schemas import RetrieveRequest, SearchRequest
from app.deps import User, current_user
from app.graphrag import search
from app.routes.check import join_story
from app.graphrag.text import tokens

router = APIRouter()

# ponytail: per-worker memory cache, 10 min, keyed as docs/API.md says (storyId, mode, budget).
_cache: dict[tuple, tuple[float, dict]] = {}


@router.post("/v1/graph/retrieve")
async def retrieve(body: RetrieveRequest, user: User = Depends(current_user)):
    req = body.model_dump()
    cfg = await config.rc()
    if req["mode"] == "global":
        user.require_member()
    key = (req["storyId"], req["mode"], req["budget"]) if req["storyId"] and not req["question"] else None
    if key and (hit := _cache.get(key)) and time.monotonic() - hit[0] < 600:
        return hit[1]

    await quota.charge(user, "retrieve")
    async with (await db.pool()).acquire() as conn:
        if req["mode"] == "global" and cfg["enable_global_search"]:
            [qv] = await gemini.embed([search.query_text(req["headline"], req["claims"], req["question"])])
            hits = await search.select_communities(conn, qv)
            ctx = search.community_context(hits)
            res = {"storyId": req["storyId"], "context": ctx, "nodeIds": [h["id"] for h in hits], "tokenEstimate": tokens(ctx)}
        else:
            r = await search.local_search(conn, gemini.embed, req, cfg)
            keys = ("storyId", "matchScore", "fresh", "lastUpdatedAt", "context", "nodeIds", "tokenEstimate")
            res = {"storyId": None} if r["storyId"] is None else {k: r[k] for k in keys}
    # A check that will run on-device against this fresh story: the article joins the story's timeline.
    if req["mode"] == "local" and req.get("articleUrl") and res.get("storyId") and res.get("fresh"):
        await join_story(res["storyId"], req)
    if key and res["storyId"]:
        if len(_cache) > 1000:
            _cache.clear()
        _cache[key] = (time.monotonic(), res)
    return res


@router.post("/v1/graph/search")
async def search_route(body: SearchRequest, user: User = Depends(current_user)):
    await quota.charge(user, "retrieve")
    [qv] = await gemini.embed([body.query])
    async with (await db.pool()).acquire() as conn:
        return {"items": await search.search_stories(conn, qv, body.query)}
