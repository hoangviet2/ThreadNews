"""Ingest, retrieval, quota and routes against a real Postgres + pgvector with the SQL Connect schema.

    docker run -d --rm --name tn-test-pg -e POSTGRES_PASSWORD=pg -p 55432:5432 pgvector/pgvector:pg18
    TEST_DATABASE_URL=postgresql://postgres:pg@localhost:55432/postgres uv run pytest

Skipped without TEST_DATABASE_URL. The test database is wiped.
"""

import asyncio
import hashlib
import os
from pathlib import Path

import asyncpg
import httpx
import pytest

from app import config, db, deps, quota
from app.ai import gemini
from app.graphrag.text import url_hash
from app.ai.schemas import CheckAndExtract, CommunitySummary, GraphExtraction
from app.deps import User
from app.errors import ApiError
from app.graphrag import search
from app.graphrag.communities import build_communities
from app.graphrag.ingest import ingest
from app.main import app

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
CFG = config.RC_DEFAULTS


async def embed(texts):
    """Deterministic: same text → same vector, different text → nearly orthogonal."""
    out = []
    for t in texts:
        seed = hashlib.sha256(t.encode()).digest()
        v = [0.0] * 768
        for i in range(0, 32, 2):
            v[int.from_bytes(seed[i : i + 2], "big") % 768] = 1.0
        n = sum(x * x for x in v) ** 0.5
        out.append([x / n for x in v])
    return out


@pytest.fixture(scope="session", autouse=True)
async def database():
    if not URL:
        yield
        return
    conn = await asyncpg.connect(URL)
    await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    await conn.execute((Path(__file__).parent / "schema.sql").read_text())
    await conn.close()
    config.DATABASE_URL = URL
    yield
    await db.close()


def extraction(value: str, as_of: str, disputed: bool = False, title: str = "Earthquake in X") -> GraphExtraction:
    return GraphExtraction.model_validate(
        {
            "story": {"title": title, "summary": "A strong quake struck X."},
            "events": [{"tempId": "e1", "date": as_of, "headline": f"Toll {value}", "description": "Update", "sourceUrls": [f"https://example.com/{value}"]}],
            "claims": [
                {
                    "tempId": "c1", "eventTempId": "e1", "subject": "Earthquake in X", "predicate": "death toll", "value": value, "asOf": as_of,
                    "sourceUrls": [f"https://example.com/{value}"], **({"disputedBy": ["https://example.org/other"]} if disputed else {}),
                }
            ],
            "entities": [
                {"tempId": "n1", "name": "Red Cross", "type": "org", "description": "Aid group", "aliases": []},
                {"tempId": "n2", "name": "City X", "type": "place", "description": "The city", "aliases": []},
                {"tempId": "n3", "name": "Mayor Lee", "type": "person", "description": "The mayor", "aliases": []},
            ],
            "mentions": [{"eventTempId": "e1", "entityTempId": t} for t in ("n1", "n2", "n3")],
            "relations": [],
            "sources": [{"url": f"https://example.com/{value}", "publisher": "Example", "title": f"Toll {value}", "publishedAt": as_of}],
        }
    )


async def test_ingest_versions_claims_and_stays_moved_on():
    p = await db.pool()
    first = await ingest(embed, extraction("12", "2026-11-22"), CFG, "check-1")
    assert first["created"] and first["status"] == "current"
    sid = first["story_id"]
    assert await ingest(embed, extraction("12", "2026-11-22"), CFG, "check-1") == first  # idempotent per check id

    second = await ingest(embed, extraction("30", "2026-11-23"), CFG, "check-2", story_id=sid)
    assert second["status"] == "moved_on"
    rows = {r["value"]: r for r in await p.fetch("SELECT * FROM claim WHERE story_id=$1", sid)}
    assert rows["12"]["status"] == "superseded" and rows["12"]["superseded_by"] == rows["30"]["id"]
    assert rows["30"]["status"] == "current"

    # A later run with nothing new: the story stays moved_on. Entities are merged, not duplicated.
    third = await ingest(embed, extraction("30", "2026-11-23"), CFG, "check-3", story_id=sid)
    assert third["status"] == "moved_on"
    assert await p.fetchval("SELECT count(*) FROM entity") == 3
    assert await p.fetchval("SELECT weight FROM entity_edge LIMIT 1") == 3
    assert await p.fetchval("SELECT count(*) FROM event WHERE story_id=$1", sid) == 2

    await ingest(embed, extraction("45", "2026-11-24", disputed=True), CFG, "check-4", story_id=sid)
    statuses = dict(await p.fetch("SELECT value, status FROM claim WHERE story_id=$1", sid))
    assert statuses == {"12": "superseded", "30": "disputed", "45": "disputed"}

    async with p.acquire() as conn:
        [qv] = await embed(["Earthquake in X"])
        ctx = await search.story_context(conn, sid, qv, [], 1500)
        assert ctx["context"].startswith(f'STORY {sid} "Earthquake in X" status=moved_on')
        assert f"[superseded→{rows['30']['id']}]" in ctx["context"]
        assert (await search.search_stories(conn, qv, "earthquake"))[0]["storyId"] == sid


async def test_communities():
    async def summarize(_):
        return CommunitySummary(title="Quake response", summary="Aid in City X.")

    assert (await build_communities(embed, summarize))["processed"] >= 1
    assert (await build_communities(embed, summarize)) == {"processed": 0, "skipped": 0}  # nothing dirty
    async with (await db.pool()).acquire() as conn:
        [qv] = await embed(["aid"])
        assert (await search.select_communities(conn, qv))[0]["title"] == "Quake response"


async def test_two_concurrent_requests_at_limit_minus_one():
    p = await db.pool()
    user = User("racer", "guest")
    await p.execute("INSERT INTO usage (uid, day, feature, count, updated_at) VALUES ($1,$2,'check',2,now())", user.uid, quota.utc_day())
    results = await asyncio.gather(quota.charge(user, "check"), quota.charge(user, "check"), return_exceptions=True)
    errors = [r for r in results if isinstance(r, ApiError)]
    assert len(errors) == 1 and errors[0].code == "quota_exceeded"
    assert errors[0].details == {"limit": 3, "used": 3, "resetAt": quota.reset_at(), "upgrade": True}


async def test_zero_limit_and_global_budget():
    with pytest.raises(ApiError) as e:
        await quota.charge(User("nobody", "guest"), "ask")  # guest limit 0: the very first one is refused
    assert e.value.code == "quota_exceeded"
    with pytest.raises(ApiError) as e:
        await quota.charge(User("greedy", "member"), "check", calls=10_000)
    assert e.value.code == "budget_exhausted"
    assert await (await db.pool()).fetchval("SELECT count(*) FROM usage WHERE uid='greedy'") == 0  # rolled back


# ---------- routes ----------


@pytest.fixture
def fake_auth(monkeypatch):
    def verify_id(token):
        kind, uid = token.split(":")
        return {"uid": uid, "firebase": {"sign_in_provider": {"guest": "anonymous", "member": "google.com"}[kind]}}

    def verify_app(token):
        if token != "ok":
            raise ValueError("bad")

    monkeypatch.setattr(deps, "verify_id_token", verify_id)
    monkeypatch.setattr(deps, "verify_app_check", verify_app)
    monkeypatch.setattr(gemini, "embed", embed)
    deps._hits.clear()


def call(path, token=None, body=None, app_check="ok", method=None):
    headers = {**({"Authorization": f"Bearer {token}"} if token else {}), **({"X-Firebase-AppCheck": app_check} if app_check else {})}

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            return await c.request(method or ("POST" if body is not None else "GET"), path, json=body, headers=headers)

    return go()


async def err(response):
    r = await response
    return r.status_code, r.json()["error"]["code"]


CHECK = {"articleUrl": "https://news.example.com/q", "headline": "Flood in Y", "claims": [{"subject": "Flood in Y", "predicate": "deaths", "value": "2"}], "entities": []}


async def test_guards(fake_auth):
    assert (await call("/v1/health", app_check=None)).status_code == 200
    assert await err(call("/v1/me", "guest:a", app_check=None)) == (401, "app_check_failed")
    assert await err(call("/v1/me", "guest:a", app_check="nope")) == (401, "app_check_failed")
    assert await err(call("/v1/me")) == (401, "unauthenticated")
    assert (await call("/v1/me", "guest:a")).json()["limits"]["check"] == 3
    assert (await call("/v1/me", "member:b")).json()["tier"] == "member"
    assert await err(call("/v1/ask", "guest:a", {"storyId": "s", "question": "why?", "mode": "auto"})) == (403, "tier_required")
    assert await err(call("/v1/check", "guest:a", {"headline": 1})) == (400, "invalid_argument")
    assert await err(call("/v1/nope", "guest:a")) == (404, "not_found")
    assert await err(call("/v1/explainer/none", "guest:a")) == (404, "not_generated")
    body = {"mode": "global", "headline": "h", "claims": [], "entities": [], "question": None, "storyId": None, "budget": "device"}
    assert await err(call("/v1/graph/retrieve", "guest:a", body)) == (403, "tier_required")
    cors = await httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test").options(
        "/v1/me", headers={"Origin": config.ALLOWED_ORIGINS[0], "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization,x-firebase-appcheck"}
    )
    assert cors.headers["access-control-allow-origin"] == config.ALLOWED_ORIGINS[0]


async def test_failed_check_is_refunded_then_check_is_ingested_and_cached(fake_auth, monkeypatch):
    async def down(*_a, **_k):
        raise ApiError("upstream_error")

    monkeypatch.setattr(gemini, "grounded", down)
    assert await err(call("/v1/check", "guest:f", CHECK)) == (502, "upstream_error")
    assert (await call("/v1/me", "guest:f")).json()["usage"]["check"] == 0

    async def grounded(*_a, **_k):
        return {"text": "notes", "grounding": {"chunks": [], "supports": []}, "found": []}

    async def json_out(_schema, *_a, **_k):
        x = extraction("5", "2026-11-25", title="Flood in Y").model_dump()
        x["claims"][0]["subject"] = "Flood in Y"
        change = {"fact": "Deaths", "oldValue": "2", "newValue": "5", "reason": "revised"}
        return CheckAndExtract.model_validate({"check": {"status": "moved_on", "summary": "The toll rose.", "changes": [change]}, "extraction": x})

    monkeypatch.setattr(gemini, "grounded", grounded)
    monkeypatch.setattr(gemini, "json_out", json_out)
    first = (await call("/v1/check", "guest:f", CHECK)).json()
    assert first["cached"] is False and first["usage"]["used"] == 1 and first["changes"][0] == {"fact": "Deaths", "oldValue": "2", "newValue": "5", "reason": "revised"}
    assert [s["url"] for s in first["sources"]][-1] == CHECK["articleUrl"]  # the reader's article is a source

    # Same story again while fresh: code-only diff, no quota. "deaths" matches the graph's "death toll".
    again = (await call("/v1/check", "guest:f", {**CHECK, "storyId": first["storyId"]})).json()
    assert again["cached"] is True and "usage" not in again and again["status"] == "moved_on"
    assert again["changes"][0]["newValue"] == "5" and again["grounding"] == {"chunks": [], "supports": []}

    # A still-current article from another outlet, checked while the story is fresh: it joins the timeline, once.
    other = {**CHECK, "articleUrl": "https://other.example/flood-update", "headline": "Flood in Y: no change", "storyId": first["storyId"]}
    for _ in range(2):
        assert (await call("/v1/check", "guest:f", other)).json()["cached"] is True
    on_events = await (await db.pool()).fetchval(
        "SELECT count(*) FROM event WHERE story_id=$1 AND $2 = ANY(source_ids)", first["storyId"], url_hash(other["articleUrl"])
    )
    assert on_events == 1

    retrieve = {"mode": "local", "headline": "", "claims": [], "entities": [], "question": "how many?", "storyId": first["storyId"], "budget": "device"}
    got = (await call("/v1/graph/retrieve", "guest:f", retrieve)).json()
    assert got["fresh"] is True and got["storyId"] == first["storyId"] and "CLAIM" in got["context"]

    sid = first["storyId"]
    follow = {"storyId": sid, "articleUrl": CHECK["articleUrl"]}
    assert (await call("/v1/follows", "member:m", follow)).json() == {"following": True, "count": 1}
    assert await err(call("/v1/follows", "member:m", follow)) == (409, "conflict")
    assert (await call("/v1/follows", "member:m")).json()["items"][0]["storyId"] == sid
    assert (await call(f"/v1/follows/{sid}", "member:m", method="DELETE")).json() == {"following": False}
    assert (await call("/v1/follows", "member:m")).json() == {"items": []}
