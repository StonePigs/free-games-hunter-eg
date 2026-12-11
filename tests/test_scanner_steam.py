"""Steam scan with the corrected ITAD shapes (docs fixtures, mocked HTTP).

Deals row -> history-low proof -> shop lookup -> Steam appdetails ->
insert. A deal whose history-low regular price is 0 (never paid) is
rejected, and a deal with no Steam appid is skipped for this round.
"""
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.database import repositories as repo
from telegram_free_games_bot.services import scanner as scanner_svc
from telegram_free_games_bot.services.itad import ITADClient
from tests.test_itad import DEAL_ROW, ITAD_ID

FAKE_APPDETAILS = {
    12345: {
        "platform": "steam", "external_id": "12345", "title": "Test Free Game",
        "normalized_title": "test free game", "kind": "game",
        "original_price": 299.99, "current_price": 0.0, "currency": "EGP",
        "discount_pct": 100, "is_free_flag": False,
        "description": "A test game", "genres": ["Action"],
        "image_url": "https://example.com/img.jpg",
        "store_url": "https://store.steampowered.com/app/12345/", "region": "EG",
    }
}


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


async def _run(session_factory, monkeypatch, *, hist_regular, appids):
    itad = ITADClient("test-key")

    async def fake_deals(**kwargs):
        assert kwargs.get("shops") == [61]
        assert kwargs.get("cut_min") == 100
        return [DEAL_ROW]

    async def fake_history_low(ids, country="EG"):
        return [{"id": i, "low": {"regular": {"amount": hist_regular}}} for i in ids]

    async def fake_lookup(shop_id, ids):
        assert shop_id == 61
        return {i: [f"app/{appids[i]}"] for i in ids if i in appids}

    async def fake_appdetails(appid_list, country="EG", client=None):
        return {a: FAKE_APPDETAILS[a] for a in appid_list if a in FAKE_APPDETAILS}

    async def fake_giveaways(limit=50, offset=0):
        return []

    monkeypatch.setattr(itad, "deals", fake_deals)
    monkeypatch.setattr(itad, "history_low", fake_history_low)
    monkeypatch.setattr(itad, "lookup_shop_ids", fake_lookup)
    monkeypatch.setattr(scanner_svc, "scan_itad_giveaways", lambda *a, **k: _empty())
    monkeypatch.setattr(scanner_svc.steam_src, "fetch_steam_appdetails", fake_appdetails)
    async with session_factory() as session:
        new = await scanner_svc.scan_steam(session, itad, region="EG")
        offers = await repo.active_offers(session)
        return new, offers


async def _empty():
    return []


@pytest.mark.asyncio
async def test_steam_scan_inserts_verified_deal(session_factory, monkeypatch):
    new, offers = await _run(session_factory, monkeypatch,
                             hist_regular=299.99, appids={ITAD_ID: 12345})
    assert len(new) == 1
    assert new[0]["title"] == "Test Free Game"
    assert new[0]["store_url"] == "https://store.steampowered.com/app/12345/"
    assert len(offers) == 1


@pytest.mark.asyncio
async def test_steam_scan_rejects_never_paid(session_factory, monkeypatch):
    new, offers = await _run(session_factory, monkeypatch,
                             hist_regular=0, appids={ITAD_ID: 12345})
    assert new == []
    assert offers == []


@pytest.mark.asyncio
async def test_steam_scan_skips_without_appid(session_factory, monkeypatch):
    new, offers = await _run(session_factory, monkeypatch,
                             hist_regular=299.99, appids={})
    assert new == []
    assert offers == []
