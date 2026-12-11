"""Shared callbacks: claim toggle, offer details, main-menu shortcuts."""
from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery

from sqlalchemy import select

from ...database.models import Offer
from ...services.savings import claim_offer, is_claimed, unclaim_offer
from ...utils.formatting import offer_card_text
from ..i18n import t
from ..keyboards.common import offer_keyboard

router = Router()


@router.callback_query(lambda c: c.data and c.data.startswith("claim:"))
async def cb_claim(callback: CallbackQuery, data: dict):
    lang = (callback.from_user.language_code or "ar")[:2]
    offer_id = int(callback.data.split(":")[-1])
    async with data["session_factory"]() as session:
        offer = await session.get(Offer, offer_id)
        if offer is None:
            await callback.answer("❌")
            return
        if await is_claimed(session, callback.from_user.id, offer_id):
            await unclaim_offer(session, callback.from_user.id, offer_id)
            claimed, msg = False, t("unclaimed", lang)
        else:
            await claim_offer(session, callback.from_user.id, offer_id,
                              offer.original_price, offer.currency)
            claimed, msg = True, t("claimed", lang)
        text = offer_card_text({"title": offer.title, "platform": offer.platform,
                                "original_price": offer.original_price, "currency": offer.currency,
                                "discount_pct": offer.discount_pct, "ends_at": offer.ends_at,
                                "description": offer.description,
                                "genres": [g for g in (offer.genres or "").split(",") if g],
                                "store_url": offer.store_url, "kind": offer.kind,
                                "free_to_keep": offer.free_to_keep}, lang)
        try:
            await callback.message.edit_caption(
                caption=text, reply_markup=offer_keyboard(offer.id, offer.store_url, claimed=claimed, lang=lang))
        except Exception:
            try:
                await callback.message.edit_text(
                    text, reply_markup=offer_keyboard(offer.id, offer.store_url, claimed=claimed, lang=lang))
            except Exception:
                pass
    await callback.answer(msg)


@router.callback_query(lambda c: c.data and c.data.startswith("details:"))
async def cb_details(callback: CallbackQuery, data: dict):
    lang = (callback.from_user.language_code or "ar")[:2]
    offer_id = int(callback.data.split(":")[-1])
    async with data["session_factory"]() as session:
        offer = await session.get(Offer, offer_id)
    if offer is None:
        await callback.answer("❌")
        return
    text = offer_card_text({"title": offer.title, "platform": offer.platform,
                            "original_price": offer.original_price, "currency": offer.currency,
                            "discount_pct": offer.discount_pct, "ends_at": offer.ends_at,
                            "description": offer.description,
                            "genres": [g for g in (offer.genres or "").split(",") if g],
                            "store_url": offer.store_url, "kind": offer.kind,
                            "free_to_keep": offer.free_to_keep}, lang)
    text += f"\n🔗 {offer.store_url}\n🆔 {offer.platform}:{offer.external_id}"
    await callback.message.answer(text)
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("menu:"))
async def cb_menu(callback: CallbackQuery, data: dict):
    action = callback.data.split(":")[-1]
    # Reuse the command handlers by faking a message is complex; instead
    # give a short pointer — the commands themselves are the canonical path.
    await callback.answer()
    lang = (callback.from_user.language_code or "ar")[:2]
    mapping = {"free": "/free", "hurry": "/hurry", "search": "/search",
               "deals": "/deals", "wishlist": "/wishlist", "savings": "/mysavings",
               "settings": "/settings", "language": "/language", "region": "/region"}
    cmd = mapping.get(action, "/help")
    await callback.message.answer(("استخدم الأمر: " if lang == "ar" else "Use the command: ") + cmd)
