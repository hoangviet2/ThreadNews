"""GET /v1/me and follows (members)."""

from fastapi import APIRouter, Depends

from app import config, db, quota
from app.ai.schemas import FollowRequest
from app.deps import User, current_user
from app.errors import ApiError

router = APIRouter()


@router.get("/v1/me")
async def me(user: User = Depends(current_user)):
    cfg = await config.rc()
    rows = await (await db.pool()).fetch("SELECT feature, count FROM usage WHERE uid=$1 AND day=$2", user.uid, quota.utc_day())
    used = {r["feature"]: r["count"] for r in rows}
    return {
        "uid": user.uid,
        "tier": user.tier,
        "limits": quota.limits_for(cfg, user.tier),
        "usage": {k: used.get(k, 0) for k in ("retrieve", "check", "explainer", "ask")},
        "resetAt": quota.reset_at(),
        "features": {"globalSearch": cfg["enable_global_search"], "graphView": cfg["enable_graph_view"]},
    }


@router.post("/v1/follows", status_code=201)
async def follow(body: FollowRequest, user: User = Depends(current_user)):
    user.require_member()
    limit = quota.limits_for(await config.rc(), user.tier)["follows"]
    async with (await db.pool()).acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", user.uid)  # the follow cap can't be raced
        if not await conn.fetchval("SELECT 1 FROM story WHERE id=$1 FOR UPDATE", body.storyId):
            raise ApiError("not_found")
        if await conn.fetchval("SELECT 1 FROM follow WHERE uid=$1 AND story_id=$2", user.uid, body.storyId):
            raise ApiError("conflict")
        used = await conn.fetchval("SELECT count(*) FROM follow WHERE uid=$1", user.uid)
        if used >= limit:
            raise ApiError("quota_exceeded", {"limit": limit, "used": used, "upgrade": False})
        await conn.execute(
            "INSERT INTO follow (uid, story_id, article_url, followed_at) VALUES ($1,$2,$3,$4)", user.uid, body.storyId, body.articleUrl, db.now()
        )
        await conn.execute("UPDATE story SET follower_count = follower_count + 1 WHERE id=$1", body.storyId)
    return {"following": True, "count": used + 1}


@router.delete("/v1/follows/{story_id}")
async def unfollow(story_id: str, user: User = Depends(current_user)):
    user.require_member()
    async with (await db.pool()).acquire() as conn, conn.transaction():
        if await conn.fetchval("DELETE FROM follow WHERE uid=$1 AND story_id=$2 RETURNING 1", user.uid, story_id):
            await conn.execute("UPDATE story SET follower_count = greatest(follower_count - 1, 0) WHERE id=$1", story_id)
    return {"following": False}


@router.get("/v1/follows")
async def follows(user: User = Depends(current_user)):
    user.require_member()
    rows = await (await db.pool()).fetch(
        "SELECT f.story_id, f.followed_at, f.last_notified_at, s.title, s.status, s.last_updated_at"
        " FROM follow f JOIN story s ON s.id = f.story_id WHERE f.uid=$1 LIMIT 50",
        user.uid,
    )
    return {
        "items": [
            {
                "storyId": r["story_id"],
                "title": r["title"],
                "status": r["status"],
                "lastUpdatedAt": db.iso(r["last_updated_at"]),
                "unread": r["last_updated_at"] > (r["last_notified_at"] or r["followed_at"]),
            }
            for r in rows
        ]
    }
