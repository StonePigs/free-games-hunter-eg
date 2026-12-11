"""Shared callbacks: claim toggle, offer details, main-menu navigation.

The main menu (menu:*) renders the real views — it is the bot's UI,
not a pointer to commands. Every submenu returns to it via menu:main.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery

from sqlalchemy import select

from ...database.models import Offer
from ...services.savings import claim_offer, is_claimed, unclaim_offer
from ...utils.formatting import offer_card_text
from ..i18n import t
from ..keyboards.common import main_menu_keyboard, offer_keyboard
from .deals import cmd_deals
from .offers import cmd_free, cmd_hurry
from .search import PENDING_SEARCH
from .settings import cmd_language, cmd_region, cmd_savings, cmd_settings
from .wishlist import cmd_wishlist

router = Router()


@router.callback_query(lambda c: c.data and c.data.startswith("claim:"))
async def cb_claim(callback: CallbackQuery, session_factory):
    lang = (callback.from_user.language_code or "ar")[:2]
    offer_id = int(callback.data.split(":")[-1])
    async with session_factory() as session:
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
async def cb_details(callback: CallbackQuery, session_factory):
    lang = (callback.from_user.language_code or "ar")[:2]
    offer_id = int(callback.data.split(":")[-1])
    async with session_factory() as session:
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
async def cb_menu(callback: CallbackQuery, cache, session_factory, settings):
    """Main-menu navigation: every button renders its real view.

    Views are rendered by the same functions the commands use, addressed
    to the menu message — so buttons and commands can never drift apart.
    """
    action = callback.data.split(":")[-1]
    lang = (callback.from_user.language_code or "ar")[:2]
    msg = callback.message
    if msg is None:
        await callback.answer()
        return
    if action == "main":
        try:
            await msg.edit_text(t("start", lang), reply_markup=main_menu_keyboard(lang))
        except Exception:
            await msg.answer(t("start", lang), reply_markup=main_menu_keyboard(lang))
    elif action == "free":
        await cmd_free(msg, cache, session_factory)
    elif action == "hurry":
        await cmd_hurry(msg, session_factory)
    elif action == "search":
        PENDING_SEARCH.add(callback.from_user.id)
        await msg.answer(t("search_ask", lang))
    elif action == "deals":
        await cmd_deals(msg)
    elif action == "wishlist":
        await cmd_wishlist(msg, session_factory, settings)
    elif action == "savings":
        await cmd_savings(msg, session_factory)
    elif action == "settings":
        await cmd_settings(msg, session_factory)
    elif action == "language":
        await cmd_language(msg)
    elif action == "region":
        await cmd_region(msg)
    await callback.answer()
