"""Scheduled jobs, run by systemd timers as `python -m app.jobs.<name>`."""

import asyncio
import json
import logging

from app import db


def main(run) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    async def go():
        try:
            print(json.dumps({"ok": True, **await run()}))
        finally:
            await db.close()

    asyncio.run(go())
