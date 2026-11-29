"""Per-user daily quotas + the global AI budget, counted atomically in Postgres."""

from datetime import datetime, timedelta, timezone

from app import config, db
from app.deps import User
from app.errors import ApiError

GLOBAL = "_global"

# The SELECT ... WHERE guards the first insert; the ON CONFLICT ... WHERE guards every later one. No row back = over the limit.
_ADD = """
INSERT INTO usage (uid, day, feature, count, updated_at)
SELECT $1, $2, $3, $4::int, now() WHERE $4::int <= $5::int
ON CONFLICT (uid, day, feature)
DO UPDATE SET count = usage.count + $4::int, updated_at = now() WHERE usage.count + $4::int <= $5::int
RETURNING count
"""


def utc_day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def reset_at() -> str:
    tomorrow = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return db.iso(tomorrow)


def limits_for(cfg: dict, tier: str) -> dict:
    return cfg["limits_member" if tier == "member" else "limits_guest"]


async def charge(user: User, feature: str, calls: int = 0):
    """Call after the cache check (cache hits are free). Returns the usage echo and a refund for upstream failures."""
    cfg = await config.rc()
    limit = limits_for(cfg, user.tier)[feature]
    day = utc_day()
    async with (await db.pool()).acquire() as conn, conn.transaction():
        used = await conn.fetchval(_ADD, user.uid, day, feature, 1, limit)
        if used is None:
            have = await conn.fetchval("SELECT count FROM usage WHERE uid=$1 AND day=$2 AND feature=$3", user.uid, day, feature) or 0
            raise ApiError("quota_exceeded", {"limit": limit, "used": have, "resetAt": reset_at(), "upgrade": user.tier == "guest"})
        # Raising rolls the user's count back with it.
        if calls and await conn.fetchval(_ADD, GLOBAL, day, "aiCalls", calls, cfg["global_daily_ai_budget"]) is None:
            raise ApiError("budget_exhausted")

    async def refund() -> None:
        sql = "UPDATE usage SET count = greatest(count - $4::int, 0) WHERE uid=$1 AND day=$2 AND feature=$3"
        p = await db.pool()
        await p.execute(sql, user.uid, day, feature, 1)
        if calls:
            await p.execute(sql, GLOBAL, day, "aiCalls", calls)

    return {"feature": feature, "used": used, "limit": limit, "resetAt": reset_at()}, refund


async def charge_global(calls: int) -> bool:
    """Global budget only (jobs have no user). False when today's budget is spent."""
    cfg = await config.rc()
    p = await db.pool()
    return await p.fetchval(_ADD, GLOBAL, utc_day(), "aiCalls", calls, cfg["global_daily_ai_budget"]) is not None
