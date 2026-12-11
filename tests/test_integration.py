"""Integration: Epic fixture -> scanner insert -> active offers query.

Uses the TEST FIXTURE only; no live network (fetch is monkeypatched)."""
import json
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.database import repositories as repo
from telegram_free_games_bot.services import scanner as scanner_svc
from telegram_free_games_bot.services.itad import ITADClient

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "epic_sample.json")


@pytest.fixture
async def session_factory():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()
    os.unlink(path)


async def test_epic_scan_inserts_only_verified_free(session_factory, monkeypatch):
    with open(FIXTURE, encoding="utf-8") as fh:
        data = json.load(fh)

    async def fake_fetch(country="EG", client=None):
        from telegram_free_games_bot.services.epic import parse_epic_free_games
        return parse_epic_free_games(data, country=country)

    monkeypatch.setattr(scanner_svc.epic_src, "fetch_epic_candidates", fake_fetch)
    async with session_factory() as session:
        new = await scanner_svc.scan_epic(session, ITADClient(""), region="EG")
        assert len(new) == 1
        assert new[0]["title"] == "Test Free Game"
        offers = await repo.active_offers(session)
        assert len(offers) == 1
        # Second scan: dedup — nothing new
        new2 = await scanner_svc.scan_epic(session, ITADClient(""), region="EG")
        assert new2 == []
