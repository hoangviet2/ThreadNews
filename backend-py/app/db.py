"""asyncpg pool: Cloud SQL connector with IAM auth in production, DATABASE_URL locally. Rows only, never DDL."""

import json
import secrets
import string
from datetime import datetime, timezone

import asyncpg

from app import config

_pool: asyncpg.Pool | None = None
_connector = None


async def _init(conn: asyncpg.Connection) -> None:
    # pgvector's text form "[1,2,3]" is valid JSON, so vectors are plain lists on this side.
    await conn.set_type_codec("vector", encoder=json.dumps, decoder=json.loads, schema="public")
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def pool() -> asyncpg.Pool:
    global _pool, _connector
    if _pool:
        return _pool
    if config.DATABASE_URL:
        _pool = await asyncpg.create_pool(config.DATABASE_URL, init=_init, min_size=1, max_size=5)
        return _pool
    from google.cloud.sql.connector import Connector, create_async_connector

    _connector = _connector or await create_async_connector()

    async def connect(*_args, **_kwargs):
        return await _connector.connect_async(
            config.INSTANCE_CONNECTION_NAME, "asyncpg", user=config.DB_IAM_USER, db=config.DB_NAME, enable_iam_auth=True
        )

    # db-f1-micro allows ~25 connections; two uvicorn workers plus a job fit comfortably.
    _pool = await asyncpg.create_pool(connect=connect, init=_init, min_size=1, max_size=5)
    return _pool


async def close() -> None:
    global _pool, _connector
    if _pool:
        await _pool.close()
    if _connector:
        await _connector.close_async()
    _pool = _connector = None


ALPHABET = string.ascii_letters + string.digits


def new_id() -> str:
    """20 characters, like the Firestore ids that migrate across."""
    return "".join(secrets.choice(ALPHABET) for _ in range(20))


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | str | None) -> str | None:
    """Same format as JavaScript's toISOString()."""
    if value is None or isinstance(value, str):
        return value
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
