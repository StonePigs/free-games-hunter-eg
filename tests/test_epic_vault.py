"""Epic vault items (Skull and Bones Deluxe Edition, Dec 2026).

Live proof 2026-12-11: the Epic feed carries the weekly free game with
originalPrice == 0 AND discountPrice == 0, while the store page shows
-100% / $29.99 Free until 2026-12-17. The v1.0.3 verifier dropped it
as "original_price_not_positive", so /free stayed empty even though a
real free game existed. v1.1.0 verifies 0/0 vault items against ITAD
(real Epic price) and falls back to the vault rule when ITAD has no
price — the feed's free-games vault + an active promo IS the offer.
"""
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.database import repositories as repo
from telegram_free_games_bot.services import scanner as scanner_svc
from telegram_free_games_bot.services.epic import parse_epic_free_games
from telegram_free_games_bot.services.itad import ITADClient

SNB_ID = "641526672f1141f68b0c0d2ae293e523"
ITAD_ID = "11111111-2222-3333-4444-555555555555"


def _snb_element(**overrides):
    el = {
        "title": "Skull and Bones Deluxe Edition",
        "id": SNB_ID,
        "namespace": "d5241c76f178492ea1540fce45616757",
        "description": "Skull and Bones Deluxe Edition",
        "offerType": "OTHERS",
        "productSlug": "skull-and-bones--deluxe-edition",
        "keyImages": [{"type": "OfferImageWide",
                       "url": "https://cdn1.epicgames.com/offer/x/wide.jpg"}],
        "categories": [{"path": "freegames/vaulted"}, {"path": "freegames"},
                       {"path": "games"}, {"path": "applications"}],
        "price": {"totalPrice": {"discountPrice": 0, "originalPrice": 0,
                                 "currencyCode": "USD"}},
        "promotions": {"promotionalOffers": [{"promotionalOffers": [{
            "startDate": "2026-12-10T16:00:00.000Z",
            "endDate": "2026-12-17T16:00:00.000Z",
            "discountSetting": {"discountType": "PERCENTAGE",
                                "discountPercentage": 0}}]}],
                       "upcomingPromotionalOffers": []},
    }
    el.update(overrides)
    return el


def _feed(*elements):
    return {"data": {"Catalog": {"searchStore": {"elements": list(elements)}}}}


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


def test_parse_marks_vault_zero_price():
    cands = parse_epic_free_games(_feed(_snb_element()))
    assert len(cands) == 1
    cand = cands[0]
    assert cand["is_vault"] is True
    assert cand["has_active_promo"] is True
    assert cand["free_to_keep"] is False  # feed alone cannot verify it
    assert cand["current_price"] == 0
    assert cand["original_price"] == 0


def test_parse_skips_mystery_placeholder():
    cands = parse_epic_free_games(_feed(_snb_element(
        title="Mystery Game 2 - Holiday Sale 2026")))
    assert cands == []


def _fake_itad(monkeypatch, itad):
    async def fake_search(title, limit=10):
        return [{"id": ITAD_ID, "title": "Skull and Bones Deluxe Edition"}]

    async def fake_shop_map():
        return {"epic games store": 99, "steam": 61}

    async def fake_prices(ids, country="EG", shops=None):
        assert shops == [99]
        return [{"id": ids[0], "deals": [
            {"shop": {"id": 99, "name": "Epic Games Store"},
             "price": {"amount": 0, "currency": "EGP"},
             "regular": {"amount": 29.99}, "cut": 100}]}]

    async def fake_history_low(ids, country="EG"):
        return [{"id": i, "low": {"regular": {"amount": 29.99}}} for i in ids]

    monkeypatch.setattr(itad, "search", fake_search)
    monkeypatch.setattr(itad, "shop_map", fake_shop_map)
    monkeypatch.setattr(itad, "prices", fake_prices)
    monkeypatch.setattr(itad, "history_low", fake_history_low)


async def _scan(session_factory, monkeypatch, itad):
    async def fake_candidates(country="EG"):
        return parse_epic_free_games(_feed(_snb_element()))

    monkeypatch.setattr(scanner_svc.epic_src, "fetch_epic_candidates",
                        fake_candidates)
    async with session_factory() as session:
        new = await scanner_svc.scan_epic(session, itad, region="EG")
        offers = await repo.active_offers(session)
        return new, offers


@pytest.mark.asyncio
async def test_scan_epic_verifies_zero_price_via_itad(session_factory, monkeypatch):
    itad = ITADClient("test-key")
    _fake_itad(monkeypatch, itad)
    new, offers = await _scan(session_factory, monkeypatch, itad)
    assert len(new) == 1
    assert new[0]["title"] == "Skull and Bones Deluxe Edition"
    assert new[0]["original_price"] == 29.99
    assert new[0]["currency"] == "EGP"
    assert new[0]["verify_reason"] == "ok_itad"
    assert len(offers) == 1


@pytest.mark.asyncio
async def test_scan_epic_vault_fallback_without_itad(session_factory, monkeypatch):
    itad = ITADClient("")  # disabled — no ITAD at all
    new, offers = await _scan(session_factory, monkeypatch, itad)
    assert len(new) == 1
    assert new[0]["verify_reason"] == "epic_vault"
    assert new[0]["original_price"] == 0.0  # unknown, shown as "—"
    assert len(offers) == 1


@pytest.mark.asyncio
async def test_scan_epic_rejects_non_vault_zero_price(session_factory, monkeypatch):
    itad = ITADClient("")
    el = _snb_element(categories=[{"path": "games"}],
                      promotions={"promotionalOffers": [],
                                  "upcomingPromotionalOffers": []})

    async def fake_candidates(country="EG"):
        return parse_epic_free_games(_feed(el))

    monkeypatch.setattr(scanner_svc.epic_src, "fetch_epic_candidates",
                        fake_candidates)
    async with session_factory() as session:
        new = await scanner_svc.scan_epic(session, itad, region="EG")
        assert new == []
