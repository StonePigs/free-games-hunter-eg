"""Resolve a REAL original price for offers whose price is unknown (0.0).

Root cause of the live savings bug (Dec 2026): Epic vault items carry no
price in the feed, so the scanner inserts them with original_price 0.0.
Claiming such an offer then recorded a claim worth 0 — "claimed it"
showed, but /mysavings stayed at 0. The fix resolves the price from
ITAD at claim time (and via the admin "fix prices" button for offers
already in the DB), and backfills both the offer row and its claims.

Never invents a price: no ITAD match, or no was-paid proof, -> None.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import Offer, UserClaim
from .itad import ITADClient
from .scanner import _pick_itad_match
from .verifier import verify_free_offer

logger = logging.getLogger(__name__)


async def resolve_offer_price(itad: ITADClient, title: str, platform: str,
                             region: str = "EG") -> tuple[float, str] | None:
    """(original_price, currency) from ITAD, or None if unprovable."""
    if not itad.enabled:
        return None
    try:
        results = await itad.search(title, limit=5)
        itad_id = _pick_itad_match(results, title)
        if not itad_id:
            return None
        shop_map = await itad.shop_map()
        want = {"steam": "steam", "gog": "gog"}.get(platform, "epic")
        shop_id = next((sid for name, sid in shop_map.items() if want in name), None)
        if not shop_id:
            return None
        prices = await itad.prices([itad_id], country=region, shops=[shop_id])
        row = None
        if prices:
            for deal in (prices[0].get("deals") or []):
                if (deal.get("shop") or {}).get("id") == shop_id:
                    row = deal
                    break
        if not row:
            return None
        original = (row.get("regular") or {}).get("amount")
        current = (row.get("price") or {}).get("amount")
        lows = await itad.history_low([itad_id], country=region)
        hist_regular = None
        if lows:
            hist_regular = ((lows[0].get("low") or {}).get("regular") or {}).get("amount")
        check = verify_free_offer(
            title=title,
            original_price=float(original) if original is not None else None,
            current_price=float(current) if current is not None else None,
            discount_pct=row.get("cut"),
            history_max_price=float(hist_regular) if hist_regular else None)
        if not check.ok or original is None:
            return None
        return float(original), (row.get("price") or {}).get("currency") or "EGP"
    except Exception:  # noqa: BLE001 — unresolvable is a normal outcome
        logger.exception("Price resolution failed for %s", title)
        return None


async def repair_zero_prices(session: AsyncSession, itad: ITADClient,
                             region: str = "EG") -> dict:
    """Re-resolve every active offer with original_price 0 via ITAD.

    Updates the offer row AND any claims recorded at 0 for it (so
    /mysavings counts them). Returns {"total": N, "fixed": M}.
    """
    rows = list((await session.execute(
        select(Offer).where(Offer.status == "active", Offer.original_price <= 0)
    )).scalars().all())
    fixed = 0
    for offer in rows:
        resolved = await resolve_offer_price(itad, offer.title, offer.platform, region)
        if not resolved:
            continue
        price, currency = resolved
        offer.original_price = price
        offer.currency = currency
        claims = list((await session.execute(
            select(UserClaim).where(UserClaim.offer_id == offer.id,
                                   UserClaim.original_price <= 0)
        )).scalars().all())
        for claim in claims:
            claim.original_price = price
            claim.currency = currency
        fixed += 1
    if fixed:
        await session.commit()
    return {"total": len(rows), "fixed": fixed}
