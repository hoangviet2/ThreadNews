"""POST /v1/ask (members): answer from one story's subgraph, or map-reduce over communities."""

import asyncio

from fastapi import APIRouter, Depends

from app import config, db, quota
from app.ai import gemini, prompts
from app.ai.schemas import AskAnswer, AskRequest, MapAnswer
from app.deps import User, current_user
from app.errors import ApiError
from app.graphrag import search

router = APIRouter()
MAX_MAPPED = 6  # + 1 reduce = the 7 AI calls a global question is charged


@router.post("/v1/ask")
async def ask(body: AskRequest, user: User = Depends(current_user)):
    user.require_member()
    cfg = await config.rc()
    mode = "local" if body.mode == "local" or not cfg["enable_global_search"] else "global"
    usage, refund = await quota.charge(user, "ask", 1 if mode == "local" else MAX_MAPPED + 1)
    try:
        [qv] = await gemini.embed([body.question])
        async with (await db.pool()).acquire() as conn:
            budget = cfg["context_tokens_cloud" if mode == "local" else "context_tokens_device"]
            ctx = await search.story_context(conn, body.storyId, qv, [], budget)
            if not ctx:
                raise ApiError("not_found")
            hits = (await search.select_communities(conn, qv))[:MAX_MAPPED] if mode == "global" else []
        labels = {h["id"]: f"{h['title']} (community)" for h in hits}
        if mode == "local":
            answer = await gemini.json_out(
                AskAnswer, cfg["model_fallback"], prompts.render(prompts.ASK_LOCAL_V1, question=body.question, context=ctx["context"]), 0.2
            )
        else:
            maps = await asyncio.gather(
                *[
                    gemini.json_out(MapAnswer, cfg["model_fallback"], prompts.render(prompts.GLOBAL_MAP_V1, summary=h["summary"], question=body.question), 0.2)
                    for h in hits
                ]
            )
            partials = "\n".join(f"[{h['id']}] {m.answer}" for h, m in zip(hits, maps) if m.answer.strip().upper() != "NONE")
            answer = await gemini.json_out(
                AskAnswer, cfg["model_cloud"], prompts.render(prompts.GLOBAL_REDUCE_V1, partials=partials, context=ctx["context"], question=body.question), 0.3
            )
    except BaseException:
        await refund()
        raise
    citations = [
        {"sourceUrl": c} if c.startswith(("http://", "https://")) else {"nodeId": c, "label": labels.get(c, c)} for c in answer.citations
    ]
    return {"answer": answer.answer, "mode": mode, "citations": citations, "grounding": None, "usage": usage}
