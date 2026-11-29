"""Daily: drop usage rows older than 14 days and keep each user's last 100 checks."""

from app import db
from app.jobs import main


async def run() -> dict:
    p = await db.pool()
    usage = await p.execute("DELETE FROM usage WHERE updated_at < now() - interval '14 days'")
    checks = await p.execute(
        "DELETE FROM check_record WHERE id IN (SELECT id FROM (SELECT id, row_number() OVER (PARTITION BY uid ORDER BY created_at DESC) AS n"
        " FROM check_record) ranked WHERE n > 100)"
    )
    return {"processed": int(usage.split()[-1]) + int(checks.split()[-1]), "skipped": 0}


if __name__ == "__main__":
    main(run)
