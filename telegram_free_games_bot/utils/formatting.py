"""Telegram HTML formatting for offer cards (no Markdown — HTML only)."""
from __future__ import annotations

import html
from datetime import datetime

from .time_utils import format_countdown, format_end_time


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
    genres = ", ".join(offer.get("genres") or []) or "—"
    kind = offer.get("kind", "game")
    kind_label = {"game": "🎮 لعبة كاملة" if ar else "🎮 Full game",
                  "dlc": "🧩 إضافة DLC" if ar else "🧩 DLC",
                  "bundle": "📦 حزمة" if ar else "📦 Bundle"}.get(kind, kind)
    keep = "✅ Free to Keep — تبقى في مكتبتك للأبد" if offer.get("free_to_keep") else \
        ("⚠️ خصم كبير — ليست مجانية بالكامل" if ar else "⚠️ Big discount — not fully free")
    ends = offer.get("ends_at")
    countdown = format_countdown(ends) if isinstance(ends, datetime) else "—"
    end_txt = format_end_time(ends) if isinstance(ends, datetime) else "—"
    if ar:
        return (
            f"🎁 <b>{title}</b>\n"
            f"🏷 المنصة: <b>{platform}</b> | {kind_label}\n"
            f"💰 السعر الأصلي: <s>{format_price(offer.get('original_price'), offer.get('currency', 'EGP'))}</s>\n"
            f"🆓 السعر الحالي: <b>FREE</b> ({offer.get('discount_pct', 100)}% OFF)\n"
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
