"""Savings ('وفّرت كام') — sums the ORIGINAL prices of claimed offers.

Prices are stored per claim in the claim's currency (EGP for the default
Egypt scan). The total is a sum of recorded claims only — never estimated.
"""
from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import Offer, UserClaim


async def claim_offer(session: AsyncSession, user_id: int, offer_id: int,
                      original_price: float, currency: str = "EGP") -> bool:
    """Returns True if this is a new claim, False if already claimed."""
    existing = await session.execute(
        select(UserClaim).where(UserClaim.user_id == user_id, UserClaim.offer_id == offer_id).limit(1))
    if existing.scalar_one_or_none() is not None:
        return False
    session.add(UserClaim(user_id=user_id, offer_id=offer_id,
                          original_price=float(original_price), currency=currency))
    await session.commit()
    return True


async def unclaim_offer(session: AsyncSession, user_id: int, offer_id: int) -> bool:
    row = (await session.execute(
        select(UserClaim).where(UserClaim.user_id == user_id, UserClaim.offer_id == offer_id).limit(1))).scalar_one_or_none()
    if row is None:
        return False
    await session.delete(row)
    await session.commit()
    return True


async def is_claimed(session: AsyncSession, user_id: int, offer_id: int) -> bool:
    row = (await session.execute(
        select(UserClaim).where(UserClaim.user_id == user_id, UserClaim.offer_id == offer_id).limit(1))).scalar_one_or_none()
    return row is not None


async def user_savings(session: AsyncSession, user_id: int) -> tuple[float, int, int]:
    """(total, claimed_count, unknown_price_count).

    A claim's value is its recorded price — but claims recorded at 0
    (Epic vault offers whose feed carries no price) fall back to the
    offer's CURRENT known price, so a price repaired later still counts.
    Claims whose price is unknown in both places are counted separately
    and shown honestly, never silently dropped and never invented.
    """
    # LEFT join: a claim must still count if its offer row is gone
    # (e.g. removed by the admin) — its recorded price is the fallback.
    value = case(
        (UserClaim.original_price > 0, UserClaim.original_price),
        else_=func.coalesce(Offer.original_price, 0.0))
    total = (await session.execute(
        select(func.coalesce(func.sum(value), 0.0))
        .select_from(UserClaim).outerjoin(Offer, Offer.id == UserClaim.offer_id)
        .where(UserClaim.user_id == user_id))).scalar_one()
    count = (await session.execute(
        select(func.count()).select_from(UserClaim).where(UserClaim.user_id == user_id))).scalar_one()
    unknown = (await session.execute(
        select(func.count()).select_from(UserClaim)
        .outerjoin(Offer, Offer.id == UserClaim.offer_id)
        .where(UserClaim.user_id == user_id,
               UserClaim.original_price <= 0,
               func.coalesce(Offer.original_price, 0.0) <= 0))).scalar_one()
    return float(total or 0.0), int(count), int(unknown)
