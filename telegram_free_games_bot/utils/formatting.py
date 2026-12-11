"""Telegram HTML formatting for offer cards (no Markdown — HTML only)."""
from __future__ import annotations

import html
from datetime import datetime

from .time_utils import format_countdown, format_end_time

_GENRE_KEYS = {
    "Action": "genre_action", "Adventure": "genre_adventure", "RPG": "genre_rpg",
    "Story Rich": "genre_story_rich", "Indie": "genre_indie", "Strategy": "genre_strategy",
    "Horror": "genre_horror", "Simulation": "genre_simulation",
    "Multiplayer": "genre_multiplayer",
}


def genre_label(name: str, lang: str) -> str:
    """Genre names are category labels, not proper nouns — translate them
    so an Arabic card is fully Arabic and an English card fully English."""
    key = _GENRE_KEYS.get((name or "").strip())
    if not key:
        return name
    # lazy import: importing bot.i18n at module level creates a circular
    # import (bot/__init__ -> dispatcher -> handlers -> scheduler ->
    # services -> utils/__init__ -> formatting).
    from ..bot.i18n import t
    return t(key, lang)


def escape_html(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def format_price(amount: float | None, currency: str = "EGP") -> str:
    # Only used for the ORIGINAL price line: 0 means "unknown" (Epic
    # vault items carry no price in the feed), never "free" — the
    # current price is rendered as FREE separately.
    if amount is None or float(amount) == 0:
        return "—"
    return f"{amount:,.2f} {currency}".rstrip("0").rstrip(".")


def offer_card_text(offer: dict, lang: str = "ar") -> str:
    """Build the professional offer message from a normalised offer dict.

    Expected keys: title, platform, original_price, currency, discount_pct,
    ends_at (datetime|None), description, genres, store_url, kind
    ('game'|'dlc'|'bundle'), free_to_keep (bool).
    """
    ar = lang == "ar"
    title = escape_html(offer.get("title", "—"))
    platform = escape_html(str(offer.get("platform", "")).upper())
    desc = escape_html((offer.get("description") or "")[:220])
    genres = ", ".join(genre_label(g, lang) for g in (offer.get("genres") or [])) or "—"
    kind = offer.get("kind", "game")
    kind_label = {"game": "🎮 لعبة كاملة" if ar else "🎮 Full game",
                  "dlc": "🧩 إضافة DLC" if ar else "🧩 DLC",
                  "bundle": "📦 حزمة" if ar else "📦 Bundle"}.get(kind, kind)
    # Fully localized: the old line mixed English "Free to Keep" into the
    # Arabic card (and vice versa) — the user's screenshot caught it.
    if offer.get("free_to_keep"):
        keep = ("✅ مجانية للأبد — تبقى في مكتبتك للأبد" if ar else
                "✅ Free to Keep — yours to keep forever")
    else:
        keep = ("⚠️ خصم كبير — ليست مجانية بالكامل" if ar else
                "⚠️ Big discount — not fully free")
    ends = offer.get("ends_at")
    countdown = format_countdown(ends) if isinstance(ends, datetime) else "—"
    end_txt = format_end_time(ends) if isinstance(ends, datetime) else "—"
    if ar:
        return (
            f"🎁 <b>{title}</b>\n"
            f"🏷 المنصة: <b>{platform}</b> | {kind_label}\n"
            f"💰 السعر الأصلي: <s>{format_price(offer.get('original_price'), offer.get('currency', 'EGP'))}</s>\n"
            f"🆓 السعر الحالي: <b>مجاني</b> (خصم {offer.get('discount_pct', 100)}%)\n"
            f"⏰ ينتهي: {end_txt}\n"
            f"⏳ المتبقي: <b>{countdown}</b>\n"
            f"🎭 النوع: {escape_html(genres)}\n"
            f"{keep}\n"
            + (f"📝 {desc}\n" if desc else "")
        )
    return (
        f"🎁 <b>{title}</b>\n"
        f"🏷 Platform: <b>{platform}</b> | {kind_label}\n"
        f"💰 Original price: <s>{format_price(offer.get('original_price'), offer.get('currency', 'EGP'))}</s>\n"
        f"🆓 Now: <b>FREE</b> ({offer.get('discount_pct', 100)}% OFF)\n"
        f"⏰ Ends: {end_txt}\n"
        f"⏳ Left: <b>{countdown}</b>\n"
        f"🎭 Genre: {escape_html(genres)}\n"
        f"{keep}\n"
        + (f"📝 {desc}\n" if desc else "")
    )
