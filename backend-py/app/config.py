"""Env + Remote Config (model names, limits, thresholds). Same defaults as the TypeScript backend's rc.ts."""

import asyncio
import functools
import json
import logging
import os
import time

import httpx

PROJECT_ID = os.getenv("PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT") or "demo-threadnews"
INSTANCE_CONNECTION_NAME = os.getenv("INSTANCE_CONNECTION_NAME", "")
DB_NAME = os.getenv("DB_NAME", "fdcdb")
DB_IAM_USER = os.getenv("DB_IAM_USER", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
APP_CHECK_ENFORCE = os.getenv("APP_CHECK_ENFORCE", "true") != "false"
# true: call the same models through Vertex AI as the VM's service account (no API key).
GEMINI_VERTEX = os.getenv("GEMINI_VERTEX", "false") == "true"

RC_DEFAULTS: dict = {
    "model_fallback": "gemini-3.5-flash-lite",
    "model_cloud": "gemini-3.8-flash",
    "model_embedding": "gemini-embedding-2",
    "embedding_dims": 768,
    "graph_freshness_hours": 6,
    "enable_global_search": True,
    "enable_graph_view": True,
    "maintenance_mode": False,
    "limits_guest": {"retrieve": 20, "check": 3, "explainer": 5, "ask": 0, "follows": 0},
    "limits_member": {"retrieve": 200, "check": 50, "explainer": 20, "ask": 30, "follows": 50},
    "global_daily_ai_budget": 1000,
    "context_tokens_device": 1500,
    "context_tokens_cloud": 8000,
    "story_match_threshold": 0.82,
    "story_match_cosine": 0.88,
    "story_related_cosine": 0.80,
    "entity_merge_threshold": 0.9,
}


@functools.cache
def secret(name: str) -> str:
    """Env var if set (local), else Secret Manager (the VM)."""
    if value := os.getenv(name):
        return value
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    path = f"projects/{PROJECT_ID}/secrets/{name}/versions/latest"
    return client.access_secret_version(name=path).payload.data.decode().strip()


def _parse(default, raw: str):
    if isinstance(default, bool):
        return raw == "true"
    if isinstance(default, (int, float)):
        return type(default)(float(raw))
    if isinstance(default, dict):
        return {**default, **json.loads(raw)}
    return raw


def _fetch_template() -> dict:
    import google.auth
    from google.auth.transport.requests import Request

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(Request())
    r = httpx.get(
        f"https://firebaseremoteconfig.googleapis.com/v1/projects/{PROJECT_ID}/remoteConfig",
        headers={"Authorization": f"Bearer {creds.token}", "x-goog-user-project": PROJECT_ID},
        timeout=5,
    )
    r.raise_for_status()
    return r.json().get("parameters", {})


_cache: tuple[float, dict] | None = None


async def rc() -> dict:
    """The published template's default values, cached 5 min, code defaults as fallback."""
    global _cache
    if _cache and time.monotonic() - _cache[0] < 300:
        return _cache[1]
    values = dict(RC_DEFAULTS)
    if INSTANCE_CONNECTION_NAME:  # only on real infrastructure, not in tests
        try:
            params = await asyncio.to_thread(_fetch_template)
            for key, default in RC_DEFAULTS.items():
                raw = params.get(key, {}).get("defaultValue", {}).get("value")
                if raw is not None:
                    values[key] = _parse(default, raw)
        except Exception as e:  # noqa: BLE001 - never fail a request over config
            logging.warning("remote config unavailable, using defaults: %s", e)
    _cache = (time.monotonic(), values)
    return values
