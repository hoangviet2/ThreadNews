"""Hourly: rebuild and summarize changed communities."""

from app import config
from app.ai import gemini, prompts
from app.ai.schemas import CommunitySummary
from app.graphrag.communities import build_communities
from app.jobs import main


async def summarize(data: dict) -> CommunitySummary:
    cfg = await config.rc()
    prompt = prompts.render(
        prompts.COMMUNITY_SUMMARY_V1,
        entities="\n".join(f"{e['name']} ({e['type']}): {e['description']}" for e in data["entities"]),
        stories="\n".join(f"{s['title']} [{s['status']}] {s['lastUpdatedAt'] or ''}" for s in data["stories"]),
        changes="\n".join(data["changes"]),
    )
    return await gemini.json_out(CommunitySummary, cfg["model_fallback"], prompt, 0.3)


async def run() -> dict:
    return await build_communities(gemini.embed, summarize)


if __name__ == "__main__":
    main(run)
