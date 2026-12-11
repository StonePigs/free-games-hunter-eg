"""/search <name> — status/price/history + cross-platform comparison.

Primary: ITAD search + prices (plain id links stores). Fallback: local DB
offers matching the title. Never invents a price — missing = '—'.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from sqlalchemy import select

from ...database.models import Offer
from ...services.itad import ITADClient
from ...services.normalizer import normalize_title
from ...services.price_compare import build_comparison, comparison_text
from ..i18n import t
from .common import user_lang

router = Router()
# user ids waiting to type a game name after tapping 🔍 بحث
PENDING_SEARCH: set[int] = set()


@router.message(Command("search"))
async def cmd_search(message: Message, cache, session_factory, settings):
    lang = await user_lang(session_factory, message.from_user.id,
                           (message.from_user.language_code or "ar")[:2])
    query = message.text.partition(" ")[2].strip() if message.text else ""
    if not query:
        await message.answer(t("search_prompt", lang))
        return
    await _run_search(message, query, lang, cache, session_factory, settings)


@router.message(lambda m: m.from_user and m.from_user.id in PENDING_SEARCH
               and m.text and not m.text.startswith("/"))
async def on_search_text(message: Message, cache, session_factory, settings):
    """The 🔍 button asked for a name; this message IS the name."""
    from .wishlist import _PENDING as _WISH_PENDING
    if message.from_user.id in _WISH_PENDING:
        return  # wishlist-add flow owns this message
    PENDING_SEARCH.discard(message.from_user.id)
    lang = await user_lang(session_factory, message.from_user.id,
                           (message.from_user.language_code or "ar")[:2])
    await _run_search(message, (message.text or "").strip(), lang,
                      cache, session_factory, settings)


async def _run_search(message: Message, query: str, lang: str, cache,
                      session_factory, settings):
    cache_key = f"search:{lang}:{normalize_title(query)}"
    cached = cache.get(cache_key)
    if cached:
        await message.answer(cached)
        return
    settings = settings
    itad = ITADClient(settings.ITAD_API_KEY)
    rows: list[dict] = []
    title = query
    if itad.enabled:
        results = await itad.search(query, limit=5)
        if results:
            itad_id = results[0].get("id")
            title = results[0].get("title") or query
            # POST /games/prices/v3 (body = [uuid]); currency follows country,
            # there is no ``currency`` param in the ITAD spec.
            prices = await itad.prices([itad_id], country="EG") if itad_id else []
            for entry in prices:
                for deal in entry.get("deals") or []:
                    shop = deal.get("shop", {})
                    rows.append({"platform": shop.get("name", "?").lower(),
                                 "original_price": deal.get("regular", {}).get("amount"),
                                 "current_price": deal.get("price", {}).get("amount"),
                                 "currency": deal.get("price", {}).get("currency") or "EGP",
                                 "discount_pct": deal.get("cut") or 0,
                                 "store_url": deal.get("url") or ""})
    if not rows:
        # Fallback: what do we already know locally?
        async with session_factory() as session:
            db_rows = list((await session.execute(
                select(Offer).where(Offer.title.ilike(f"%{query}%")).limit(10)
            )).scalars().all())
        for offer in db_rows:
            title = offer.title
            rows.append({"platform": offer.platform, "original_price": offer.original_price,
                         "current_price": offer.current_price, "currency": offer.currency,
                         "discount_pct": offer.discount_pct, "store_url": offer.store_url})
    if not rows:
        await message.answer(t("search_no_result", lang))
        return
    text = comparison_text(build_comparison(title, rows), lang)
    cache.set(cache_key, text, ttl=900)
    await message.answer(text)
