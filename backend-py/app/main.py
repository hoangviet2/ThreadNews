"""ThreadNews API: same paths, JSON shapes and error codes as the TypeScript API it replaces."""

import hashlib
import json
import logging
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app import config, db
from app.errors import ApiError
from app.routes import ask, check, explainer, graph, internal, user

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


VERSION = _git_sha()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if config.INSTANCE_CONNECTION_NAME:  # connect now: the first connection takes ~10 s on an e2-micro
        try:
            await db.pool()
        except Exception:
            logging.exception("database not reachable at startup, will retry on first request")
    yield
    await db.close()


app = FastAPI(
    title="ThreadNews API",
    version="1.0.0",
    description="Is this article still current, or has the story moved on? Errors: `{ error: { code, message, details? } }`.",
    openapi_url="/v1/openapi.json",
    docs_url="/docs",
    redoc_url=None,
    redirect_slashes=False,
    lifespan=lifespan,
)
for r in (user, graph, check, explainer, ask, internal):
    app.include_router(r.router)


def error_response(e: ApiError) -> JSONResponse:
    return JSONResponse(e.body(), status_code=e.status)


@app.exception_handler(ApiError)
async def on_api_error(_request: Request, e: ApiError):
    return error_response(e)


@app.exception_handler(RequestValidationError)
async def on_invalid(_request: Request, e: RequestValidationError):
    issues = [{"path": ".".join(str(p) for p in x["loc"][1:]), "message": x["msg"]} for x in e.errors()[:5]]
    return error_response(ApiError("invalid_argument", {"issues": issues}))


@app.exception_handler(HTTPException)
async def on_http(_request: Request, e: HTTPException):
    return error_response(ApiError("not_found")) if e.status_code in (404, 405) else JSONResponse({"error": {"code": "invalid_argument", "message": str(e.detail)}}, e.status_code)


@app.middleware("http")
async def log_and_guard(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    started = time.monotonic()
    if int(request.headers.get("content-length") or 0) > 32 * 1024:  # Caddy enforces it too
        response = JSONResponse({"error": {"code": "invalid_argument", "message": "Request body too large."}}, 413)
    else:
        try:
            response = await call_next(request)
        except Exception:  # never echo stacks or upstream messages
            logging.exception("unhandled error, request %s", request_id)
            response = JSONResponse({"error": {"code": "internal", "message": "Something on our side failed. Try again."}}, 500)
    response.headers["X-Request-Id"] = request_id
    route = request.scope.get("route")
    uid = getattr(request.state, "uid", None)
    # No bodies, claims or questions in logs.
    logging.info(
        json.dumps(
            {
                "id": request_id,
                "uid": uid and hashlib.sha256(uid.encode()).hexdigest()[:12],
                "method": request.method,
                "route": getattr(route, "path", None),
                "status": response.status_code,
                "ms": int((time.monotonic() - started) * 1000),
            }
        )
    )
    return response


# Added last = outermost, so error responses carry CORS headers too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_headers=["Authorization", "X-Firebase-AppCheck", "Content-Type", "X-Request-Id"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    expose_headers=["X-Request-Id"],
    max_age=600,
)


@app.get("/v1/health")
async def health():
    return {"ok": True, "version": "1.0.0", "time": db.iso(db.now())}


@app.get("/healthz", include_in_schema=False)
async def healthz():
    try:
        await (await db.pool()).fetchval("SELECT 1")
    except Exception:
        logging.exception("database health check failed")
        return JSONResponse({"ok": False, "db": "error", "version": VERSION}, 503)
    return {"ok": True, "db": "ok", "version": VERSION}
