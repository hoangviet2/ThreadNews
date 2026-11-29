"""Request guards: maintenance → App Check → Firebase ID token → burst limit. Tier comes from the verified token."""

import asyncio
import time
from dataclasses import dataclass

import firebase_admin
from fastapi import Header, Request
from firebase_admin import app_check, auth

from app import config
from app.errors import ApiError


def firebase_app():
    try:
        return firebase_admin.get_app()
    except ValueError:
        return firebase_admin.initialize_app(options={"projectId": config.PROJECT_ID})


def verify_id_token(token: str) -> dict:
    return auth.verify_id_token(token, app=firebase_app())


def verify_app_check(token: str) -> dict:
    return app_check.verify_token(token, app=firebase_app())


@dataclass
class User:
    uid: str
    tier: str

    def require_member(self) -> None:
        if self.tier != "member":
            raise ApiError("tier_required", {"upgrade": True})


# ponytail: in memory, per worker; a shared store if more instances appear.
_hits: dict[str, list[float]] = {}


def rate_limit(keys: list[str]) -> None:
    now = time.monotonic()
    if len(_hits) > 10_000:
        _hits.clear()
    for key in keys:
        h = _hits.get(key)
        if not h or now - h[0] > 60:
            _hits[key] = [now, 1]
        else:
            h[1] += 1
            if h[1] > 30:
                raise ApiError("rate_limited")


async def current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    x_firebase_appcheck: str | None = Header(default=None),
) -> User:
    if (await config.rc())["maintenance_mode"]:
        raise ApiError("maintenance")

    if x_firebase_appcheck:
        try:
            await asyncio.to_thread(verify_app_check, x_firebase_appcheck)
        except Exception:
            raise ApiError("app_check_failed") from None
    elif config.APP_CHECK_ENFORCE:
        raise ApiError("app_check_failed")

    token = (authorization or "").removeprefix("Bearer ") if (authorization or "").startswith("Bearer ") else ""
    if not token:
        raise ApiError("unauthenticated")
    try:
        decoded = await asyncio.to_thread(verify_id_token, token)
    except Exception:
        raise ApiError("unauthenticated") from None
    user = User(decoded["uid"], "guest" if decoded["firebase"]["sign_in_provider"] == "anonymous" else "member")
    request.state.uid = user.uid

    # Caddy appends the real client address, so the last entry is the one that can be trusted.
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip()
    rate_limit([f"u:{user.uid}", *([f"ip:{ip}"] if ip else [])])
    return user
