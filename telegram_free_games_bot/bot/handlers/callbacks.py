"""Shared callbacks: claim toggle, offer details, main-menu navigation.

The main menu (menu:*) renders the real views — it is the bot's UI,
not a pointer to commands. Every submenu returns to it via menu:main,
and every view edits the SAME message in place (back/forward/settings
all live in one message). Commands still send new messages.

Menu callbacks MUST pass the tapping user's id + saved language into
the views: callback.message.from_user is the BOT, and views that read
the user off the message render the bot's language, the bot's empty
settings and the bot's zero savings (live v1.2.0 bug).
"""
from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery

from sqlalchemy import select

from ...database.models import Offer
from ...services.itad import ITADClient
from ...services.normalizer import normalize_title
from ...services.price_compare import build_comparison, comparison_text
from ...services.price_resolve import resolve_offer_price
from ...services.savings import claim_offer, is_claimed, unclaim_offer
from ...utils.formatting import offer_card_text
from ...utils.store_links import infer_base_game, platform_search_url
from ..i18n import t
from ..keyboards.common import (back_keyboard, details_keyboard,
                                main_menu_keyboard, offer_keyboard)
from .common import show, user_lang
from .deals import cmd_deals
from .offers import _offer_dict, cmd_free, cmd_hurry
from .search import PENDING_SEARCH
from .settings import cmd_language, cmd_region, cmd_savings, cmd_settings
from .wishlist import cmd_wishlist

router = Router()


async def _offer_text(session, offer: Offer, lang: str) -> str:
    return offer_card_text(_offer_dict(offer), lang)


@router.callback_query(lambda c: c.data and c.data.startswith("claim:"))
async def cb_claim(callback: CallbackQuery, session_factory, settings):
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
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
            # A vault offer has no feed price (0.0) — resolve the real
            # price from ITAD first, or the claim is recorded worth 0
            # and /mysavings never counts it (live bug, Dec 2026).
            price, currency = offer.original_price, offer.currency
            if (offer.original_price or 0) <= 0:
                itad = ITADClient(settings.ITAD_API_KEY)
                resolved = await resolve_offer_price(itad, offer.title,
                                                     offer.platform, "EG")
                if resolved:
                    price, currency = resolved
                    offer.original_price, offer.currency = price, currency
                    await session.commit()
            await claim_offer(session, callback.from_user.id, offer_id,
                              price, currency)
            claimed, msg = True, t("claimed", lang)
        text = await _offer_text(session, offer, lang)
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


async def _details_view(session_factory, offer: Offer, lang: str,
                        user_id: int) -> tuple[str, object]:
    """Details text + keyboard for one offer.

    DLC vs full game is spelled out, never left to guess:
    - DLC: names the base game it needs. If our DB already has a free
      offer for that base game, its (known) store link is the button —
      both free, both one tap away. Otherwise the button is the
      platform's own search page for the base game (a real search URL,
      never an invented game page).
    - Full game: a button to compare the same game on other stores.
    """
    text = offer_card_text(_offer_dict(offer), lang)
    base_name = infer_base_game(offer.title) if offer.kind == "dlc" else None
    base_url: str | None = None
    if offer.kind == "dlc":
        if base_name:
            text += "\n" + t("details_dlc_note", lang, base=base_name)
            async with session_factory() as session:
                rows = list((await session.execute(
                    select(Offer).where(Offer.status == "active"))).scalars().all())
            base_norm = normalize_title(base_name)
            for row in rows:
                if row.id != offer.id and normalize_title(row.title) == base_norm:
                    base_url = row.store_url
                    text += "\n" + t("details_base_free", lang, base=base_name)
                    break
            if base_url is None:
                base_url = platform_search_url(offer.platform, base_name)
        else:
            text += "\n" + t("details_dlc_no_base", lang)
    elif offer.kind == "bundle":
        text += "\n" + t("details_bundle_note", lang)
    else:
        text += "\n" + t("details_game_note", lang)
    async with session_factory() as session:
        claimed = await is_claimed(session, user_id, offer.id)
    kb = details_keyboard(offer.id, offer.store_url, offer.kind,
                          claimed=claimed, base_url=base_url,
                          base_name=base_name, lang=lang)
    return text, kb


async def _show_details(callback: CallbackQuery, session_factory, offer: Offer,
                       lang: str):
    text, kb = await _details_view(session_factory, offer, lang,
                                   callback.from_user.id)
    # details drill in on the SAME message (it may be a photo card)
    try:
        await callback.message.edit_caption(caption=text, reply_markup=kb)
    except Exception:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except Exception:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("details:"))
async def cb_details(callback: CallbackQuery, session_factory, settings):
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    parts = callback.data.split(":")
    action = parts[1]
    offer_id = int(parts[-1])
    async with session_factory() as session:
        offer = await session.get(Offer, offer_id)
    if offer is None:
        await callback.answer("❌")
        return
    if action == "back":
        # back to the plain offer card, same message
        text = offer_card_text(_offer_dict(offer), lang)
        async with session_factory() as session:
            claimed = await is_claimed(session, callback.from_user.id, offer_id)
        kb = offer_keyboard(offer.id, offer.store_url, claimed=claimed, lang=lang)
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        except Exception:
            try:
                await callback.message.edit_text(text, reply_markup=kb)
            except Exception:
                pass
        await callback.answer()
        return
    if action == "stores":
        # same game on other stores: ITAD cross-platform comparison,
        # edited in place (never invents a price — missing = '—')
        itad = ITADClient(settings.ITAD_API_KEY)
        rows: list[dict] = []
        title = offer.title
        if itad.enabled:
            results = await itad.search(offer.title, limit=5)
            if results:
                itad_id = results[0].get("id")
                title = results[0].get("title") or offer.title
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
            rows.append({"platform": offer.platform,
                         "original_price": offer.original_price,
                         "current_price": offer.current_price,
                         "currency": offer.currency,
                         "discount_pct": offer.discount_pct,
                         "store_url": offer.store_url})
        text = comparison_text(build_comparison(title, rows), lang)
        async with session_factory() as session:
            claimed = await is_claimed(session, callback.from_user.id, offer_id)
        kb = details_keyboard(offer.id, offer.store_url, offer.kind,
                              claimed=claimed, lang=lang)
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        except Exception:
            try:
                await callback.message.edit_text(text, reply_markup=kb)
            except Exception:
                await callback.message.answer(text, reply_markup=kb)
        await callback.answer()
        return
    await _show_details(callback, session_factory, offer, lang)


@router.callback_query(lambda c: c.data and c.data.startswith("menu:"))
async def cb_menu(callback: CallbackQuery, cache, session_factory, settings):
    """Main-menu navigation: every button renders its real view in the
    SAME message — buttons and commands can never drift apart. The
    tapping user's id + saved language are passed explicitly (see the
    module docstring — the message itself belongs to the bot)."""
    action = callback.data.split(":")[-1]
    uid = callback.from_user.id
    lang = await user_lang(session_factory, uid,
                           (callback.from_user.language_code or "ar")[:2])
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
        await cmd_free(msg, cache, session_factory, edit=True, user_id=uid, lang=lang)
    elif action == "hurry":
        await cmd_hurry(msg, session_factory, edit=True, user_id=uid, lang=lang)
    elif action == "search":
        PENDING_SEARCH.add(uid)
        await show(msg, t("search_ask", lang), reply_markup=back_keyboard(lang), edit=True)
    elif action == "deals":
        await cmd_deals(msg, session_factory, edit=True, user_id=uid, lang=lang)
    elif action == "wishlist":
        await cmd_wishlist(msg, session_factory, settings, edit=True, user_id=uid, lang=lang)
    elif action == "savings":
        await cmd_savings(msg, session_factory, edit=True, user_id=uid, lang=lang)
    elif action == "settings":
        await cmd_settings(msg, session_factory, edit=True, user_id=uid, lang=lang)
    elif action == "language":
        await cmd_language(msg, edit=True, user_id=uid, lang=lang)
    elif action == "region":
        await cmd_region(msg, edit=True, user_id=uid, lang=lang)
    elif action == "help":
        key = "help_admin" if uid in settings.admin_ids else "help"
        await show(msg, t(key, lang), reply_markup=back_keyboard(lang), edit=True)
    await callback.answer()
