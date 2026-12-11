"""Offer listing commands: /free /today /new /steam /epic /gog /ending /hurry /history."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from ...database import repositories as repo
from ...database.models import Offer
from ...utils.formatting import offer_card_text
from ..i18n import t
from ..keyboards.common import back_keyboard, offer_keyboard
from .common import show, view_user

router = Router()


def _offer_dict(o: Offer) -> dict:
    return {"title": o.title, "platform": o.platform, "original_price": o.original_price,
            "currency": o.currency, "discount_pct": o.discount_pct, "ends_at": o.ends_at,
            "description": o.description, "genres": [g for g in (o.genres or "").split(",") if g],
            "store_url": o.store_url, "kind": o.kind, "free_to_keep": o.free_to_keep}


async def _send_offers(message: Message, offers: list[Offer], lang: str,
                       edit: bool = False):
    """Offer cards each need their own message (photo + buttons). From the
    menu, the menu message itself edits into a header with a Back button
    first, so the user always has a way home."""
    if not offers:
        await show(message, t("no_offers", lang),
                   reply_markup=back_keyboard(lang), edit=edit)
        return
    if edit:
        await show(message, t("free_header", lang),
                   reply_markup=back_keyboard(lang), edit=True)
    for offer in offers[:5]:
        text = offer_card_text(_offer_dict(offer), lang)
        kb = offer_keyboard(offer.id, offer.store_url or "https://store.epicgames.com", lang=lang)
        if offer.image_url:
            try:
                await message.answer_photo(offer.image_url, caption=text, reply_markup=kb)
                continue
            except Exception:
                pass
        await message.answer(text, reply_markup=kb)


@router.message(Command("free", "today", "new"))
async def cmd_free(message: Message, cache, session_factory, edit: bool = False,
                   user_id: int | None = None, lang: str | None = None):
    _uid, lang = await view_user(session_factory, message, user_id, lang)
    cache_key = f"free:{lang}"
    cached = cache.get(cache_key)
    if cached is not None:
        offers = cached
    else:
        async with session_factory() as session:
            offers = await repo.active_offers(session, limit=10)
        cache.set(cache_key, offers, ttl=600)
    await _send_offers(message, offers, lang, edit=edit)


@router.message(Command("steam", "epic", "gog"))
async def cmd_platform(message: Message, session_factory):
    _uid, lang = await view_user(session_factory, message)
    platform = message.text.lstrip("/").split()[0].lower()
    async with session_factory() as session:
        offers = await repo.active_offers(session, platform=platform, limit=10)
    await _send_offers(message, offers, lang)


@router.message(Command("ending"))
async def cmd_ending(message: Message, session_factory):
    _uid, lang = await view_user(session_factory, message)
    async with session_factory() as session:
        offers = await repo.ending_soon(session, hours=72, limit=10)
    await _send_offers(message, offers, lang)


@router.message(Command("hurry"))
async def cmd_hurry(message: Message, session_factory, edit: bool = False,
                    user_id: int | None = None, lang: str | None = None):
    """Offers ending in <24h, one message, soonest first."""
    _uid, lang = await view_user(session_factory, message, user_id, lang)
    async with session_factory() as session:
        offers = await repo.ending_soon(session, hours=24, limit=10)
    if not offers:
        await show(message, t("no_offers", lang),
                   reply_markup=back_keyboard(lang), edit=edit)
        return
    header = t("hurry_title", lang) + "\n\n"
    await show(message, header + "\n\n".join(
        offer_card_text(_offer_dict(o), lang) for o in offers[:5]),
        reply_markup=back_keyboard(lang), edit=edit)


@router.message(Command("history"))
async def cmd_history(message: Message, session_factory):
    _uid, lang = await view_user(session_factory, message)
    async with session_factory() as session:
        from sqlalchemy import select
        rows = list((await session.execute(
            select(Offer).where(Offer.status == "expired").order_by(Offer.ends_at.desc()).limit(10)
        )).scalars().all())
    if not rows:
        await message.answer(t("no_offers", lang))
        return
    lines = [t("history_title", lang)]
    for offer in rows:
        lines.append(t("history_line", lang, title=offer.title,
                       platform=offer.platform.upper(),
                       price=f"{offer.original_price:,.0f}",
                       currency=offer.currency))
    await message.answer("\n".join(lines))
