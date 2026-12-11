"""/wishlist — add / list / remove.

Limit: 3 by default, admin unlimited, admin-configurable (DB admin_config).
Per-item threshold is chosen at add time (100/90/75/50/custom, default 100).
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ...database import repositories as repo
from ...database.models import WishlistItem
from ...services.normalizer import normalize_title
from ..i18n import t
from ..keyboards.common import back_keyboard
from .common import show, user_lang

router = Router()
# user_id -> title waiting for a threshold choice
_PENDING: dict[int, str] = {}


@router.message(Command("wishlist"))
async def cmd_wishlist(message: Message, session_factory, settings, edit: bool = False):
    lang = await user_lang(session_factory, message.from_user.id,
                           (message.from_user.language_code or "ar")[:2])
    text = (message.text or "").strip()
    # menu buttons address this handler with the menu message — its text
    # is not a command, so always show the list in that case
    if not text.startswith("/"):
        sub, parts = "list", []
    else:
        parts = text.split(maxsplit=2)
        sub = parts[1].lower() if len(parts) > 1 else "list"
    async with session_factory() as session:
        is_admin = message.from_user.id in settings.admin_ids
        if sub == "add" and len(parts) > 2:
            title = parts[2].strip()
            limit = await repo.get_wishlist_limit(session, is_admin)
            count = (await session.execute(
                select(WishlistItem).where(WishlistItem.user_id == message.from_user.id)
            )).scalars().all()
            if limit is not None and len(count) >= limit:
                await show(message, t("wishlist_limit", lang, limit=limit),
                           reply_markup=back_keyboard(lang), edit=edit)
                return
            _PENDING[message.from_user.id] = title
            kb = InlineKeyboardBuilder()
            for pct in (100, 90, 75, 50):
                kb.button(text=f"{pct}%", callback_data=f"wish:threshold:{pct}")
            kb.button(text="⬅️ " + t("menu_main", lang), callback_data="menu:main")
            kb.adjust(4)
            await show(message, t("wishlist_ask_threshold", lang),
                       reply_markup=kb.as_markup(), edit=edit)
            return
        if sub in ("remove", "del", "rm") and len(parts) > 2:
            title = parts[2].strip()
            row = (await session.execute(select(WishlistItem).where(
                WishlistItem.user_id == message.from_user.id,
                WishlistItem.normalized_title == normalize_title(title)))).scalar_one_or_none()
            if row:
                await session.delete(row)
                await session.commit()
                await show(message, t("wishlist_removed", lang),
                           reply_markup=back_keyboard(lang), edit=edit)
            else:
                await show(message, t("wishlist_not_found", lang),
                           reply_markup=back_keyboard(lang), edit=edit)
            return
        items = list((await session.execute(
            select(WishlistItem).where(WishlistItem.user_id == message.from_user.id))).scalars().all())
    if not items:
        await show(message, t("wishlist_empty", lang),
                   reply_markup=back_keyboard(lang), edit=edit)
        return
    lines = ["📝 <b>Wishlist</b>"]
    for item in items:
        lines.append(f"• {item.title} — ≥{item.min_discount_pct}%")
    await show(message, "\n".join(lines), reply_markup=back_keyboard(lang), edit=edit)


@router.callback_query(lambda c: c.data and c.data.startswith("wish:threshold:"))
async def cb_threshold(callback: CallbackQuery, session_factory):
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    title = _PENDING.pop(callback.from_user.id, None)
    if not title:
        await callback.answer()
        return
    pct = int(callback.data.split(":")[-1])
    normalized = normalize_title(title)
    async with session_factory() as session:
        # A duplicate add used to crash with UniqueViolationError on
        # uq_wishlist_user_title and answer nothing (live 2026-12-11:
        # Red Dead Redemption 2 added twice). Answer gracefully instead.
        existing = (await session.execute(
            select(WishlistItem).where(
                WishlistItem.user_id == callback.from_user.id,
                WishlistItem.normalized_title == normalized))).scalar_one_or_none()
        if existing is not None:
            await callback.message.edit_text(t("wishlist_exists", lang, title=title))
            await callback.answer()
            return
        session.add(WishlistItem(user_id=callback.from_user.id, title=title,
                                 normalized_title=normalized, min_discount_pct=pct))
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            await callback.message.edit_text(t("wishlist_exists", lang, title=title))
            await callback.answer()
            return
    await callback.message.edit_text(t("wishlist_added", lang, title=title, pct=pct))
    await callback.answer()
