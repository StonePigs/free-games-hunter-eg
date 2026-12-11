"""Offer listing commands: /free /today /new /steam /epic /gog /ending /hurry /history."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from ...database import repositories as repo
from ...database.models import Offer
from ...utils.formatting import offer_card_text
from ..i18n import t
from ..keyboards.common import offer_keyboard

router = Router()


def _offer_dict(o: Offer) -> dict:
    return {"title": o.title, "platform": o.platform, "original_price": o.original_price,
            "currency": o.currency, "discount_pct": o.discount_pct, "ends_at": o.ends_at,
            "description": o.description, "genres": [g for g in (o.genres or "").split(",") if g],
            "store_url": o.store_url, "kind": o.kind, "free_to_keep": o.free_to_keep}


async def _send_offers(message: Message, offers: list[Offer], lang: str):
    if not offers:
        await message.answer(t("no_offers", lang))
        return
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


def _lang_of(message: Message) -> str:
    return (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"


@router.message(Command("free", "today", "new"))
async def cmd_free(message: Message, data: dict):
    lang = _lang_of(message)
    cache_key = f"free:{lang}"
    cached = data["cache"].get(cache_key)
    if cached is not None:
        offers = cached
    else:
        async with data["session_factory"]() as session:
            offers = await repo.active_offers(session, limit=10)
        data["cache"].set(cache_key, offers, ttl=600)
    await _send_offers(message, offers, lang)


@router.message(Command("steam", "epic", "gog"))
async def cmd_platform(message: Message, data: dict):
    lang = _lang_of(message)
    platform = message.text.lstrip("/").split()[0].lower()
    async with data["session_factory"]() as session:
        offers = await repo.active_offers(session, platform=platform, limit=10)
    await _send_offers(message, offers, lang)


@router.message(Command("ending"))
async def cmd_ending(message: Message, data: dict):
    lang = _lang_of(message)
    async with data["session_factory"]() as session:
        offers = await repo.ending_soon(session, hours=72, limit=10)
    await _send_offers(message, offers, lang)


@router.message(Command("hurry"))
async def cmd_hurry(message: Message, data: dict):
    """Offers ending in <24h, one message, soonest first."""
    lang = _lang_of(message)
    async with data["session_factory"]() as session:
        offers = await repo.ending_soon(session, hours=24, limit=10)
    if not offers:
        await message.answer(t("no_offers", lang))
        return
    header = "⏰ <b>لازم تلحق — أقل من 24 ساعة!</b>\n\n" if lang == "ar" else "⏰ <b>Hurry — under 24h left!</b>\n\n"
    await message.answer(header + "\n\n".join(
        offer_card_text(_offer_dict(o), lang) for o in offers[:5]))


@router.message(Command("history"))
async def cmd_history(message: Message, data: dict):
    lang = _lang_of(message)
    async with data["session_factory"]() as session:
        from sqlalchemy import select
        rows = list((await session.execute(
            select(Offer).where(Offer.status == "expired").order_by(Offer.ends_at.desc()).limit(10)
        )).scalars().all())
    if not rows:
        await message.answer(t("no_offers", lang))
        return
    lines = [("📜 <b>سجل العروض السابقة</b>" if lang == "ar" else "📜 <b>Past offers</b>")]
    for offer in rows:
        lines.append(f"• {offer.title} ({offer.platform.upper()}) — was {offer.original_price:,.0f} {offer.currency}")
    await message.answer("\n".join(lines))
