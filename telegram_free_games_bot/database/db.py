"""Async engine / session factory. SQLite by default; set DATABASE_URL
to a PostgreSQL async URL (postgresql+asyncpg://...) to switch."""
from __future__ import annotations

import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .models import Base

_engine = None
_session_factory = None


def normalize_url(url: str) -> str:
    """Accept the URL forms hosts actually hand out.

    Neon (and most Postgres dashboards) give a plain
    ``postgresql://user:pass@host/db?sslmode=require`` string. The
    async engine needs the ``+asyncpg`` dialect, so rewrite it here
    instead of making the deploy step edit the string by hand.
    ``postgres://`` (old Heroku style) is accepted too.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


def get_engine(url: str):
    global _engine
    if _engine is None:
        _engine = create_async_engine(normalize_url(url), echo=False, future=True)
    return _engine


def get_session_factory(url: str):
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(url), class_=AsyncSession, expire_on_commit=False)
    return _session_factory


# Backwards-compatible names used by handlers/scheduler
engine = None
session_factory = None


def init_engine(url: str):
    global engine, session_factory
    engine = get_engine(url)
    session_factory = get_session_factory(url)
    return engine, session_factory


async def init_db(url: str) -> None:
    """Create all tables (and the data/ dir for the default SQLite file)."""
    if url.startswith("sqlite"):
        path = url.split("sqlite+aiosqlite:///")[-1]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
    eng, _ = init_engine(url)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
