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

    asyncpg does NOT accept libpq-only query params: ``sslmode`` and
    ``channel_binding`` are passed straight to ``connect()`` and crash
    the app (seen live on Railway: ``TypeError: connect() got an
    unexpected keyword argument 'sslmode'``). Translate
    ``sslmode=require|verify-ca|verify-full`` to asyncpg's ``ssl=require``
    (TLS stays mandatory) and drop ``channel_binding``.
    """
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    parts = urlsplit(url)
    if parts.scheme == "postgresql+asyncpg":
        qs = dict(parse_qsl(parts.query, keep_blank_values=True))
        if "sslmode" in qs:
            mode = qs.pop("sslmode")
            if mode in ("require", "verify-ca", "verify-full"):
                qs.setdefault("ssl", "require")
        qs.pop("channel_binding", None)
        url = urlunsplit((parts.scheme, parts.netloc, parts.path,
                          urlencode(qs), parts.fragment))
    return url


def get_engine(url: str):
    global _engine
    if _engine is None:
        # pool_pre_ping: Neon suspends compute after ~5 min idle, so a
        # pooled connection can be dead when the next command arrives
        # (live 2026-12-11: "connection is closed" killed one /start).
        # Pre-ping recycles dead connections instead of failing the update.
        _engine = create_async_engine(normalize_url(url), echo=False, future=True,
                                      pool_pre_ping=True)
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


async def init_db(url: str):
    """Create all tables (and the data/ dir for the default SQLite file).

    Returns ``(engine, session_factory)`` — callers MUST use the returned
    factory. The module-level ``session_factory`` name is bound at import
    time (``None``) and is NOT updated by ``init_engine``'s rebinding in
    a way that reaches ``from .database import session_factory`` imports:
    that stale binding was the live Railway bug (every handler and every
    scan job crashed with ``TypeError: 'NoneType' object is not callable``).
    """
    if url.startswith("sqlite"):
        path = url.split("sqlite+aiosqlite:///")[-1]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
    eng, sf = init_engine(url)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return eng, sf
