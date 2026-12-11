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

router = Router()
# user_id -> title waiting for a threshold choice
_PENDING: dict[int, str] = {}


@router.message(Command("wishlist"))
async def cmd_wishlist(message: Message, session_factory, settings):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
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
                await message.answer(t("wishlist_limit", lang, limit=limit))
                return
            _PENDING[message.from_user.id] = title
            kb = InlineKeyboardBuilder()
            for pct in (100, 90, 75, 50):
                kb.button(text=f"{pct}%", callback_data=f"wish:threshold:{pct}")
            kb.button(text="⬅️ " + ("القائمة الرئيسية" if lang == "ar" else "Main menu"),
                      callback_data="menu:main")
            kb.adjust(4)
            await message.answer("🔔 " + ("نبهك عند خصم كام؟" if lang == "ar" else "Alert at which discount?"),
                                 reply_markup=kb.as_markup())
            return
        if sub in ("remove", "del", "rm") and len(parts) > 2:
            title = parts[2].strip()
            row = (await session.execute(select(WishlistItem).where(
                WishlistItem.user_id == message.from_user.id,
                WishlistItem.normalized_title == normalize_title(title)))).scalar_one_or_none()
            if row:
                await session.delete(row)
                await session.commit()
                await message.answer("🗑 " + ("اتحذفت." if lang == "ar" else "Removed."))
            else:
                await message.answer("❌ " + ("مش موجودة في قائمتك." if lang == "ar" else "Not in your list."))
            return
        items = list((await session.execute(
            select(WishlistItem).where(WishlistItem.user_id == message.from_user.id))).scalars().all())
    if not items:
        await message.answer(t("wishlist_empty", lang))
        return
    lines = ["📝 <b>Wishlist</b>"]
    for item in items:
        lines.append(f"• {item.title} — ≥{item.min_discount_pct}%")
    await message.answer("\n".join(lines))


@router.callback_query(lambda c: c.data and c.data.startswith("wish:threshold:"))
async def cb_threshold(callback: CallbackQuery, session_factory):
    lang = (callback.from_user.language_code or "ar")[:2]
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
