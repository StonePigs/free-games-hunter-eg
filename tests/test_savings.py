"""Savings + dedup integration tests on a real (temp-file) SQLite DB."""
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.database import repositories as repo
from telegram_free_games_bot.services.savings import claim_offer, is_claimed, unclaim_offer, user_savings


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


async def test_claim_adds_to_savings_once(session_factory):
    async with session_factory() as session:
        assert await claim_offer(session, 1, 10, 1500.0, "EGP") is True
        assert await claim_offer(session, 1, 10, 1500.0, "EGP") is False  # duplicate
        assert await claim_offer(session, 1, 11, 900.0, "EGP") is True
        totals, count, unknown = await user_savings(session, 1)
        assert totals == {"EGP": 2400.0} and count == 2 and unknown == 0
        assert await is_claimed(session, 1, 10) is True
        assert await unclaim_offer(session, 1, 10) is True
        totals, count, unknown = await user_savings(session, 1)
        assert totals == {"EGP": 900.0} and count == 1


async def test_offer_insert_dedup(session_factory):
    async with session_factory() as session:
        game = await repo.get_or_create_game(session, "Test Game", "test game")
        base = {"game_id": game.id, "platform": "epic", "external_id": "x1",
                "title": "Test Game", "kind": "game", "original_price": 30.0,
                "current_price": 0.0, "currency": "USD", "discount_pct": 100,
                "free_to_keep": True, "store_url": "https://example.com",
                "starts_at": None}
        first = await repo.insert_offer_if_new(session, base)
        await session.commit()
        assert first is not None
        second = await repo.insert_offer_if_new(session, base)
        assert second is None


async def test_zero_price_claim_counts_as_unknown(session_factory):
    """Live Dec 2026 bug: claiming a vault offer (feed price 0) showed
    'claimed it' but /mysavings stayed 0. The claim counts, its value
    is honestly 'unknown' until the price is repaired."""
    from telegram_free_games_bot.database.models import Game, Offer
    async with session_factory() as session:
        game = await repo.get_or_create_game(session, "Skull and Bones Deluxe Edition",
                                             "skull and bones deluxe edition")
        offer = Offer(game_id=game.id, platform="epic", external_id="skull",
                      title="Skull and Bones Deluxe Edition", original_price=0.0,
                      current_price=0.0, currency="EGP", discount_pct=100,
                      store_url="https://example.com", status="active")
        session.add(offer)
        await session.commit()
        offer_id = offer.id
        assert await claim_offer(session, 111, offer_id, 0.0, "EGP")
        totals, count, unknown = await user_savings(session, 111)
        assert count == 1 and unknown == 1 and totals == {}
        # the admin "fix prices" flow repairs the offer row later
        offer.original_price = 29.99
        await session.commit()
        totals, count, unknown = await user_savings(session, 111)
        assert count == 1 and unknown == 0 and totals["EGP"] == pytest.approx(29.99)


async def test_wishlist_limit_default_3_and_admin_unlimited(session_factory):
    async with session_factory() as session:
        assert await repo.get_wishlist_limit(session, is_admin=False) == 3
        assert await repo.get_wishlist_limit(session, is_admin=True) is None
        await repo.set_config(session, "wishlist_limit", "5")
        assert await repo.get_wishlist_limit(session, is_admin=False) == 5
        assert await repo.get_scan_minutes(session, "steam") == 15
        await repo.set_config(session, "steam_scan_minutes", "5")  # below minimum
        assert await repo.get_scan_minutes(session, "steam") == 10  # enforced minimum


async def test_savings_totals_are_per_currency(session_factory):
    """A USD claim and an EGP claim must NOT be added into one fake
    'EGP' number — the user caught a $24.29 Steam DLC being summed
    as if it were pounds."""
    async with session_factory() as session:
        assert await claim_offer(session, 7, 20, 24.29, "USD")
        assert await claim_offer(session, 7, 21, 150.0, "EGP")
        totals, count, unknown = await user_savings(session, 7)
        assert count == 2 and unknown == 0
        assert totals == {"USD": pytest.approx(24.29), "EGP": pytest.approx(150.0)}
