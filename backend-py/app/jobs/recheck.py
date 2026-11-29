"""Every 6 h: re-check stale followed stories (≤ 25 per run, within the global AI budget)."""

import logging

from app import config, db, quota
from app.ai import gemini
from app.graphrag import search
from app.graphrag.ingest import ingest
from app.jobs import main
from app.routes import check


async def run() -> dict:
    cfg = await config.rc()
    p = await db.pool()
    followed = await p.fetch(
        "SELECT id, title, last_updated_at, embedding FROM story WHERE follower_count > 0"
        " AND (last_checked_at IS NULL OR last_checked_at < now() - make_interval(hours => $1))"
        " ORDER BY last_checked_at NULLS FIRST LIMIT 25",
        int(cfg["graph_freshness_hours"]),
    )
    processed = 0
    for s in followed:
        if not await quota.charge_global(check.CHECK_CALLS):
            break
        try:
            rows = await p.fetch("SELECT subject, predicate, value, as_of FROM claim WHERE story_id=$1 AND status='current' LIMIT 8", s["id"])
            claims = [{"subject": r["subject"], "predicate": r["predicate"], "value": r["value"], "asOf": r["as_of"]} for r in rows]
            vec = s["embedding"] if s["embedding"] is not None else []
            async with p.acquire() as conn:
                ctx = await search.story_context(conn, s["id"], vec, claims, cfg["context_tokens_cloud"])
            req = {"articleUrl": "", "headline": s["title"], "publishedAt": db.iso(s["last_updated_at"]), "claims": claims}
            out, grounding = await check.cloud_check(cfg, req, ctx)
            await ingest(gemini.embed, out.extraction, cfg, f"recheck_{s['id']}_{db.new_id()}", story_id=s["id"], grounding=grounding)
            processed += 1
        except Exception:
            logging.exception("recheck failed for story %s", s["id"])
    return {"processed": processed, "skipped": len(followed) - processed}


if __name__ == "__main__":
    main(run)
