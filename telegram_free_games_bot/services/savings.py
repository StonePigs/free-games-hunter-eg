"""Savings ('وفّرت كام') — sums the ORIGINAL prices of claimed offers.

Prices are stored per claim in the claim's currency (EGP for the default
Egypt scan). The total is a sum of recorded claims only — never estimated.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import UserClaim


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


async def user_savings(session: AsyncSession, user_id: int) -> tuple[float, int]:
    total = (await session.execute(
        select(func.coalesce(func.sum(UserClaim.original_price), 0.0))
        .where(UserClaim.user_id == user_id))).scalar_one()
    count = (await session.execute(
        select(func.count()).select_from(UserClaim).where(UserClaim.user_id == user_id))).scalar_one()
    return float(total or 0.0), int(count)
