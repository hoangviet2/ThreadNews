"""Parse + diff the packed context (port of frontend/shared/src/graph/context.ts, used for fresh-story checks)."""

import re

from app.graphrag.claims import fact_key, norm_value

_CLAIM = re.compile(
    r"^CLAIM (\S+) \[(current|superseded|disputed)(?:→(\S+?))?\] (.+?) :: (.+?) = (.+?)(?: \(asOf ([^)]+)\))?(?: src=(\S+))?(?: reason=(revised|contradicted|overtaken))?$"
)
_SOURCE = re.compile(r'^SOURCE (\S+) (.+?)(?: (\d{4}-\d{2}-\d{2}))?(?: "([^"]*)")?(?: url=(\S+))?$')


def _ids(s: str | None) -> list[str]:
    return [x for x in re.split(r"[,|]", s or "") if x]


def parse_context(context: str) -> dict:
    claims, sources = [], []
    for raw in context.split("\n"):
        line = raw.strip()
        if m := _CLAIM.match(line):
            keys = ("id", "status", "supersededBy", "subject", "predicate", "value", "asOf", "src", "reason")
            c = dict(zip(keys, m.groups()))
            c["sourceIds"] = _ids(c.pop("src"))
            claims.append(c)
        elif m := _SOURCE.match(line):
            sources.append(dict(zip(("id", "publisher", "date", "title", "url"), m.groups())))
    return {"claims": claims, "sources": sources}


def _head(claims: list[dict], c: dict) -> dict:
    for _ in range(20):
        nxt = next((x for x in claims if x["id"] == c["supersededBy"]), None) if c["supersededBy"] else None
        if not nxt:
            break
        c = nxt
    return c


def diff_claims(article_claims: list[dict], ctx: dict) -> tuple[list[dict], list[dict]]:
    """Article claim → claim key → the graph's current value differs ⇒ change."""
    changes = []
    for ac in article_claims:
        key = fact_key(ac["subject"], ac["predicate"])
        matches = [c for c in ctx["claims"] if fact_key(c["subject"], c["predicate"]) == key]
        if not matches:
            continue
        cur = _head(ctx["claims"], next((c for c in matches if c["status"] != "superseded"), matches[0]))
        if cur["status"] == "disputed" or norm_value(cur["value"]) == norm_value(ac["value"]):
            continue
        old = next((c for c in matches if norm_value(c["value"]) == norm_value(ac["value"])), None)
        src = next((s for s in ctx["sources"] if s["id"] in cur["sourceIds"]), None)
        change = {
            "fact": ac["predicate"][:1].upper() + ac["predicate"][1:],
            "oldValue": ac["value"],
            "newValue": cur["value"],
            "reason": (old or {}).get("reason") or "revised",
            "sourceUrl": src and src["url"],
            "date": cur["asOf"] or (src and src["date"]),
            "citeIds": [cur["id"], *([old["id"]] if old else [])],
        }
        changes.append({k: v for k, v in change.items() if v is not None})
    return changes[:5], [c for c in ctx["claims"] if c["status"] == "disputed"]


def context_sources(ctx: dict) -> list[dict]:
    return [
        {k: v for k, v in {"url": s["url"] or "", "publisher": s["publisher"], "title": s["title"], "publishedAt": s["date"]}.items() if v is not None}
        for s in ctx["sources"]
    ]
