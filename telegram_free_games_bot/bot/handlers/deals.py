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
from ...utils.formatting import genre_label
from ..i18n import t
from .common import show, user_lang, view_user

router = Router()
THRESHOLDS = (50, 75, 90, 95, 100)
# user ids waiting to type a custom % after tapping ✏️ نسبة مخصصة
PENDING_CUSTOM_DISCOUNT: set[int] = set()


def _back_row(kb: InlineKeyboardBuilder, lang: str) -> None:
    kb.button(text="⬅️ " + t("menu_main", lang), callback_data="menu:main")


def _genre_keyboard(pct: int, lang: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="🌍 " + t("deals_all", lang), callback_data=f"deals:genre:ALL:{pct}")
    for genre in GENRES:
        kb.button(text=genre_label(genre, lang), callback_data=f"deals:genre:{genre}:{pct}")
    _back_row(kb, lang)
    kb.adjust(2)
    return kb.as_markup()


@router.message(Command("deals"))
async def cmd_deals(message: Message, session_factory=None, edit: bool = False,
                    user_id: int | None = None, lang: str | None = None):
    if lang is None and session_factory is not None:
        _uid, lang = await view_user(session_factory, message, user_id, lang)
    elif lang is None:
        lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    kb = InlineKeyboardBuilder()
    for pct in THRESHOLDS:
        kb.button(text=f"{pct}%+", callback_data=f"deals:discount:{pct}")
    kb.button(text="✏️ " + t("deals_custom", lang), callback_data="deals:discount:custom")
    _back_row(kb, lang)
    kb.adjust(3)
    await show(message, t("deals_pick_discount", lang),
               reply_markup=kb.as_markup(), edit=edit)


@router.callback_query(lambda c: c.data and c.data.startswith("deals:discount:"))
async def cb_discount(callback: CallbackQuery, session_factory):
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    pct = callback.data.split(":")[-1]
    if pct == "custom":
        PENDING_CUSTOM_DISCOUNT.add(callback.from_user.id)
        await callback.message.edit_text(t("deals_custom_ask", lang))
        await callback.answer()
        return
    await callback.message.edit_text(t("deals_pick_genre", lang),
                                     reply_markup=_genre_keyboard(int(pct), lang))
    await callback.answer()


@router.message(lambda m: m.from_user and m.from_user.id in PENDING_CUSTOM_DISCOUNT
               and m.text and not m.text.startswith("/"))
async def on_custom_discount(message: Message, session_factory):
    """The ✏️ button asked for a %; this message IS the %."""
    PENDING_CUSTOM_DISCOUNT.discard(message.from_user.id)
    lang = await user_lang(session_factory, message.from_user.id,
                           (message.from_user.language_code or "ar")[:2])
    try:
        pct = int((message.text or "").strip().rstrip("%"))
    except ValueError:
        pct = None
    if pct is None or not 1 <= pct <= 100:
        await message.answer(t("custom_pct_bad", lang))
        return
    await message.answer(t("deals_pick_genre", lang),
                         reply_markup=_genre_keyboard(pct, lang))


@router.callback_query(lambda c: c.data and c.data.startswith("deals:genre:"))
async def cb_genre(callback: CallbackQuery, settings, session_factory):
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    _, _, genre, pct_s = callback.data.split(":")
    pct = int(pct_s)
    lines = []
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
            lines.append(t("deals_line", lang, title=deal.get("title"),
                           cut=cut, price=price.get("amount"),
                           currency=price.get("currency") or "",
                           was=regular.get("amount")))
    async with session_factory() as session:
        rows = list((await session.execute(
            select(Offer).where(Offer.status == "active", Offer.discount_pct >= pct).limit(20)
        )).scalars().all())
    for offer in rows:
        if genre != "ALL" and genre.lower() not in (offer.genres or "").lower():
            continue
        lines.append(t("deals_line_free", lang, title=offer.title,
                       platform=offer.platform.upper()))
    from ..keyboards.common import back_keyboard
    if not lines:
        await callback.message.edit_text(t("deals_no_match", lang),
                                         reply_markup=back_keyboard(lang))
    else:
        genre_txt = t("deals_all", lang) if genre == "ALL" else genre_label(genre, lang)
        header = f"💸 <b>{pct}%+ {genre_txt}</b>\n\n"
        await callback.message.edit_text(header + "\n".join(lines[:20]),
                                         reply_markup=back_keyboard(lang))
    await callback.answer()
