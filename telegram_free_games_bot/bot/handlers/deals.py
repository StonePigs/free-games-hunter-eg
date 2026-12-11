"""/deals — nested inline keyboards: discount threshold first, then genre.

Thresholds: 50 / 75 / 90 / 95 / 100% (+ custom via message).
Genres: All first, then the canonical list. Lists are built from live ITAD
deals (if a key is set) + verified DB offers, filtered honestly.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from sqlalchemy import select

from ...database.models import Offer
from ...services.itad import ITADClient
from ...services.normalizer import GENRES
from ..i18n import t

router = Router()
THRESHOLDS = (50, 75, 90, 95, 100)


@router.message(Command("deals"))
async def cmd_deals(message: Message, data: dict):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    kb = InlineKeyboardBuilder()
    for pct in THRESHOLDS:
        kb.button(text=f"{pct}%+", callback_data=f"deals:discount:{pct}")
    kb.button(text="✏️ " + ("نسبة مخصصة" if lang == "ar" else "Custom %"), callback_data="deals:discount:custom")
    kb.adjust(3)
    await message.answer(t("deals_pick_discount", lang), reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("deals:discount:"))
async def cb_discount(callback: CallbackQuery, data: dict):
    lang = (callback.from_user.language_code or "ar")[:2]
    pct = callback.data.split(":")[-1]
    if pct == "custom":
        await callback.message.edit_text("✏️ " + ("اكتب النسبة، مثال: 80" if lang == "ar" else "Send the %, e.g. 80"))
        data["pending_custom_discount"] = callback.from_user.id
        await callback.answer()
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="🌍 " + ("الكل" if lang == "ar" else "All"), callback_data=f"deals:genre:ALL:{pct}")
    for genre in GENRES:
        kb.button(text=genre, callback_data=f"deals:genre:{genre}:{pct}")
    kb.adjust(2)
    await callback.message.edit_text(t("deals_pick_genre", lang), reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("deals:genre:"))
async def cb_genre(callback: CallbackQuery, data: dict):
    lang = (callback.from_user.language_code or "ar")[:2]
    _, _, genre, pct_s = callback.data.split(":")
    pct = int(pct_s)
    lines = []
    settings = data["settings"]
    itad = ITADClient(settings.ITAD_API_KEY)
    if itad.enabled:
        # POST /deals/v2 returns {list: [{title, type, deal: {shop, price,
        # regular, cut, …}}]}; the server-side cut filter is used too.
        deals = await itad.deals(country="EG", limit=100, cut_min=pct)
        for deal in deals:
            inner = deal.get("deal") or {}
            cut = int(inner.get("cut") or 0)
            if cut < pct:
                continue
            price = inner.get("price") or {}
            regular = inner.get("regular") or {}
            lines.append(f"• {deal.get('title')} — {cut}% OFF, "
                         f"{price.get('amount')} {price.get('currency') or ''} "
                         f"(was {regular.get('amount')})")
    async with data["session_factory"]() as session:
        rows = list((await session.execute(
            select(Offer).where(Offer.status == "active", Offer.discount_pct >= pct).limit(20)
        )).scalars().all())
    for offer in rows:
        if genre != "ALL" and genre.lower() not in (offer.genres or "").lower():
            continue
        lines.append(f"• {offer.title} ({offer.platform.upper()}) — FREE 100% OFF")
    if not lines:
        await callback.message.edit_text("😔 " + ("مفيش عروض بالشروط دي دلوقتي." if lang == "ar" else "No deals match right now."))
    else:
        header = f"💸 <b>{pct}%+ {genre}</b>\n\n"
        await callback.message.edit_text(header + "\n".join(lines[:20]))
    await callback.answer()
