"""Price repair — zero-price (Epic vault) offers get their real price
from ITAD, and claims recorded at 0 are backfilled so /mysavings
counts them. Never invents a price: no match -> nothing changes."""
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database import repositories as repo
from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.database.models import Game, Offer, UserClaim
from telegram_free_games_bot.services.price_resolve import repair_zero_prices
from telegram_free_games_bot.services.savings import claim_offer, user_savings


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


class FakeITAD:
    """Minimal ITAD stand-in: search finds the game, prices prove it
    was $29.99, history-low proves it was paid before."""
    enabled = True

    async def search(self, title, limit=5):
        return [{"id": "uuid-1", "title": "Skull and Bones"}]

    async def shop_map(self):
        return {"epic games store": 99}

    async def prices(self, ids, country="EG", shops=None):
        return [{"id": "uuid-1", "deals": [
            {"shop": {"id": 99}, "price": {"amount": 0.0, "currency": "EGP"},
             "regular": {"amount": 29.99}, "cut": 100}]}]

    async def history_low(self, ids, country="EG"):
        return [{"id": "uuid-1", "low": {"regular": {"amount": 29.99}}}]


@pytest.mark.asyncio
async def test_repair_zero_prices_backfills_offer_and_claim(session_factory):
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
        await claim_offer(session, 111, offer_id, 0.0, "EGP")
        totals, count, unknown = await user_savings(session, 111)
        assert (count, unknown) == (1, 1) and totals == {}
        result = await repair_zero_prices(session, FakeITAD(), "EG")
        assert result == {"total": 1, "fixed": 1}
        offer = await session.get(Offer, offer_id)
        assert offer.original_price == pytest.approx(29.99)
        claim = (await session.execute(
            __import__("sqlalchemy").select(UserClaim).where(
                UserClaim.user_id == 111))).scalars().first()
        assert claim.original_price == pytest.approx(29.99)
        totals, count, unknown = await user_savings(session, 111)
        assert unknown == 0 and totals["EGP"] == pytest.approx(29.99)


@pytest.mark.asyncio
async def test_repair_leaves_unprovable_offers_alone(session_factory):
    class EmptyITAD(FakeITAD):
        async def search(self, title, limit=5):
            return []  # no match at all

    async with session_factory() as session:
        game = await repo.get_or_create_game(session, "Mystery Vault Game",
                                             "mystery vault game")
        session.add(Offer(game_id=game.id, platform="epic", external_id="m1",
                          title="Mystery Vault Game", original_price=0.0,
                          current_price=0.0, currency="EGP", discount_pct=100,
                          store_url="https://example.com", status="active"))
        await session.commit()
        result = await repair_zero_prices(session, EmptyITAD(), "EG")
        assert result == {"total": 1, "fixed": 0}
