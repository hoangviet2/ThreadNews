"""/internal/*: seeding and manual job runs, X-Cron-Secret only, not in the public OpenAPI."""

import hmac
import time

from fastapi import APIRouter, Depends, Header

from app import config
from app.ai import gemini
from app.ai.schemas import SeedRequest
from app.errors import ApiError
from app.graphrag.ingest import ingest
from app.graphrag.text import sha
from app.jobs import cleanup, communities, recheck
from app.routes.check import cloud_check


def cron_secret(x_cron_secret: str = Header(default="")) -> None:
    want = config.secret("CRON_SECRET")
    if not want or not hmac.compare_digest(want.encode(), x_cron_secret.encode()):
        raise ApiError("unauthenticated")


router = APIRouter(prefix="/internal", dependencies=[Depends(cron_secret)], include_in_schema=False)


async def _job(run) -> dict:
    started = time.monotonic()
    return {"ok": True, **await run(), "ms": int((time.monotonic() - started) * 1000)}


@router.post("/cron/communities")
async def run_communities():
    return await _job(communities.run)


@router.post("/cron/recheck")
async def run_recheck():
    return await _job(recheck.run)


@router.post("/cron/cleanup")
async def run_cleanup():
    return await _job(cleanup.run)


@router.post("/admin/seed")
async def seed(body: SeedRequest):
    """One seed story per call (scripts/seed.py loops), then run the communities job once."""

    async def run():
        cfg = await config.rc()
        item = body.item.model_dump()
        out, grounding = await cloud_check(cfg, item, None)
        await ingest(gemini.embed, out.extraction, cfg, f"seed_{sha(item['articleUrl'])}", grounding=grounding)
        return {"processed": 1, "skipped": 0}

    return await _job(run)
