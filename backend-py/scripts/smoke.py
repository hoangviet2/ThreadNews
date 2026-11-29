"""End-to-end check of a deployed API (docs/Update.md Phase 6).

  API_URL=https://… SMOKE_APPCHECK_DEBUG_TOKEN=… uv run python -m scripts.smoke
  add OLD_API_URL=https://… to also compare response shapes with the TypeScript API.

The member is a custom-token sign-in (provider "custom"), signed by the API's service account.
"""

import json
import os
import sys
import time

import firebase_admin
import httpx
from firebase_admin import auth

PROJECT = os.getenv("PROJECT_ID", "threadnews-4c8bd")
API = os.environ["API_URL"].rstrip("/")
OLD = os.getenv("OLD_API_URL", "").rstrip("/")
API_KEY = os.getenv("FIREBASE_API_KEY", "AIzaSyAgWKxe2Yz-vYMa0Gz_IfB-k0N2OOhetGo")  # public web config
APP_ID = "1:854758859427:web:3c3dfb3741c2655d765516"
HEADERS = {"Referer": f"https://{PROJECT}.web.app/"}
failures: list[str] = []
http = httpx.Client(timeout=90)


def check(name: str, ok: bool, detail="") -> None:
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {str(detail)[:300]}"))
    if not ok:
        failures.append(name)


def identity(method: str, body: dict) -> dict:
    r = http.post(f"https://identitytoolkit.googleapis.com/v1/accounts:{method}?key={API_KEY}", json=body, headers=HEADERS)
    r.raise_for_status()
    return r.json()


def app_check_token() -> str:
    r = http.post(
        f"https://firebaseappcheck.googleapis.com/v1/projects/{PROJECT}/apps/{APP_ID}:exchangeDebugToken?key={API_KEY}",
        json={"debugToken": os.environ["SMOKE_APPCHECK_DEBUG_TOKEN"]}, headers=HEADERS,
    )
    r.raise_for_status()
    return r.json()["token"]


def shape(v):
    """Keys and types only, so two APIs can be compared without comparing content."""
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [shape(v[0])] if v else []
    return "number" if isinstance(v, (int, float)) and not isinstance(v, bool) else type(v).__name__


def main() -> None:
    firebase_admin.initialize_app(options={"projectId": PROJECT, "serviceAccountId": f"threadnews-api@{PROJECT}.iam.gserviceaccount.com"})
    ac = app_check_token()
    guest = identity("signUp", {"returnSecureToken": True})["idToken"]
    custom = auth.create_custom_token("smoke-member").decode()
    member = identity("signInWithCustomToken", {"token": custom, "returnSecureToken": True})["idToken"]

    def call(base: str, path: str, token: str | None, body=None, app_check=ac, method=None):
        headers = {**({"Authorization": f"Bearer {token}"} if token else {}), **({"X-Firebase-AppCheck": app_check} if app_check else {})}
        r = http.request(method or ("POST" if body is not None else "GET"), base + path, json=body, headers=headers)
        return r.status_code, r.json()

    health = http.get(f"{API}/healthz").json()
    check("healthz", health.get("ok") is True and health.get("db") == "ok", health)
    s, j = call(API, "/v1/me", guest, app_check=None)
    check("missing App Check → 401", s == 401 and j["error"]["code"] == "app_check_failed", (s, j))
    s, j = call(API, "/v1/me", None)
    check("missing ID token → 401", s == 401 and j["error"]["code"] == "unauthenticated", (s, j))
    s, me = call(API, "/v1/me", guest)
    check("guest /v1/me", s == 200 and me["tier"] == "guest", (s, me))
    s, m = call(API, "/v1/me", member)
    check("member /v1/me", s == 200 and m["tier"] == "member", (s, m))

    stamp = int(time.time())
    article = {
        "articleUrl": f"https://example.com/smoke-{stamp}", "headline": "Artemis II astronauts return from flight around the Moon",
        "claims": [{"subject": "Artemis II", "predicate": "status", "value": "scheduled to launch"}], "entities": ["NASA", "Artemis II"],
    }
    s, first = call(API, "/v1/check", guest, article)
    check("guest check", s == 200 and first.get("storyId") and first.get("status"), (s, first))
    # The client passes the story id it got from retrieve; without one, matching relies on the weaker request text.
    s, second = call(API, "/v1/check", member, {**article, "storyId": first.get("storyId")})
    check("member check (fresh story is cached and free)", s == 200 and second.get("cached") is True and "usage" not in second, (s, second))

    retrieve = {"mode": "local", "headline": article["headline"], "claims": article["claims"], "entities": article["entities"], "question": None, "storyId": None, "budget": "device"}
    s, fresh = call(API, "/v1/graph/retrieve", guest, retrieve)
    check("retrieve fresh story", s == 200 and fresh.get("fresh") is True and "CLAIM" in fresh.get("context", ""), (s, fresh))
    s, unknown = call(API, "/v1/graph/retrieve", guest, {**retrieve, "headline": "Village bakery wins regional pie contest", "claims": [], "entities": []})
    check("retrieve unknown story → null (client then checks)", s == 200 and unknown.get("storyId") is None, (s, unknown))
    s, g = call(API, "/v1/graph/retrieve", guest, {**retrieve, "mode": "global"})
    check("global retrieve needs a member", s == 403, (s, g))
    s, found = call(API, "/v1/graph/search", guest, {"query": "Artemis Moon"})
    check("search", s == 200 and found["items"], (s, found))

    sid = first.get("storyId") or "missing"
    s, made = call(API, "/v1/explainer", member, {"storyId": sid})
    check("generate explainer", s == 200 and made.get("sections"), (s, made))
    s, read = call(API, f"/v1/explainer/{sid}", guest)
    check("read explainer", s == 200 and read.get("sections"), (s, read))
    s, answer = call(API, "/v1/ask", member, {"storyId": sid, "question": "What happened to Artemis II?", "mode": "local"})
    check("local ask", s == 200 and answer.get("answer"), (s, answer))
    s, followed = call(API, "/v1/follows", member, {"storyId": sid, "articleUrl": article["articleUrl"]})
    check("follow", s in (201, 409), (s, followed))
    s, items = call(API, "/v1/follows", member)
    check("list follows", s == 200 and any(i["storyId"] == sid for i in items["items"]), (s, items))
    s, _ = call(API, f"/v1/follows/{sid}", member, method="DELETE")
    check("unfollow", s == 200, s)

    # A new guest has 3 checks a day; distinct stale stories each cost one.
    other = identity("signUp", {"returnSecureToken": True})["idToken"]
    codes = []
    for n, topic in enumerate(["Lisbon tram line extension opens", "Kenya central bank cuts interest rate", "Iceland volcano erupts near Grindavik", "Japan prime minister reshuffles cabinet"]):
        s, j = call(API, "/v1/check", other, {"articleUrl": f"https://example.com/q{n}-{stamp}", "headline": topic, "claims": [], "entities": []})
        codes.append((s, j.get("cached"), j.get("error", {}).get("code")))
    check("quota exhausted → 429", any(c == (429, None, "quota_exceeded") for c in codes) or all(c[1] for c in codes[:3]), codes)

    if OLD:
        for name, path, body in [("me", "/v1/me", None), ("retrieve", "/v1/graph/retrieve", {**retrieve, "headline": "Village bakery wins", "claims": [], "entities": []})]:
            (s1, a), (s2, b) = call(OLD, path, guest, body), call(API, path, guest, body)
            check(f"contract {name}", s1 == s2 and shape(a) == shape(b), json.dumps([s1, shape(a), s2, shape(b)]))

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
