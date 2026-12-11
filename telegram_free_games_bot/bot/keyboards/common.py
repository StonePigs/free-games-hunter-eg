"""Inline keyboards for users — every label comes from the locales,
so English is fully English and Arabic fully Arabic."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ..i18n import t


def join_keyboard(channel: str, lang: str = "ar") -> InlineKeyboardMarkup:
    url = channel if channel.startswith("http") else f"https://t.me/{channel.lstrip('@')}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("join_button", lang), url=url)],
        [InlineKeyboardButton(text=t("check_button", lang), callback_data="check_join")],
    ])


def offer_keyboard(offer_id: int, store_url: str, claimed: bool = False, lang: str = "ar") -> InlineKeyboardMarkup:
    """One link only: the old keyboard had BOTH 'Get it free' and 'Store'
    pointing at the same URL. The second button is now Details — the
    place where DLC-vs-game and the base-game link live."""
    claim_text = t("offer_claimed", lang) if claimed else t("offer_claim", lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + t("offer_get_free", lang), url=store_url)],
        [InlineKeyboardButton(text="🔍 " + t("offer_details", lang), callback_data=f"details:{offer_id}"),
         InlineKeyboardButton(text=claim_text, callback_data=f"claim:{offer_id}")],
    ])


def details_keyboard(offer_id: int, store_url: str, kind: str, claimed: bool = False,
                     base_url: str | None = None, base_name: str | None = None,
                     lang: str = "ar") -> InlineKeyboardMarkup:
    """Details view buttons. A DLC gets its own 'Get it free' PLUS the
    base-game link (the known free-offer URL when the base game is free
    too, else the platform search page) — both links, easy to reach.
    A full game gets 'Same game on other stores' instead."""
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="🎁 " + t("offer_get_free", lang), url=store_url)],
    ]
    if kind == "dlc" and base_url:
        rows.append([InlineKeyboardButton(
            text=t("details_base_button", lang, base=base_name or "…"), url=base_url)])
    elif kind == "game":
        rows.append([InlineKeyboardButton(
            text=t("details_stores_button", lang), callback_data=f"details:stores:{offer_id}")])
    claim_text = t("offer_claimed", lang) if claimed else t("offer_claim", lang)
    rows.append([InlineKeyboardButton(text=claim_text, callback_data=f"claim:{offer_id}")])
    rows.append([InlineKeyboardButton(text=t("details_back_offer", lang),
                                      callback_data=f"details:back:{offer_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + t("menu_free", lang), callback_data="menu:free"),
         InlineKeyboardButton(text="⏰ " + t("menu_hurry", lang), callback_data="menu:hurry")],
        [InlineKeyboardButton(text="🔍 " + t("menu_search", lang), callback_data="menu:search"),
         InlineKeyboardButton(text="💸 " + t("menu_deals", lang), callback_data="menu:deals")],
        [InlineKeyboardButton(text="📝 " + t("menu_wishlist", lang), callback_data="menu:wishlist"),
         InlineKeyboardButton(text="💰 " + t("menu_savings", lang), callback_data="menu:savings")],
        [InlineKeyboardButton(text="⚙️ " + t("menu_settings", lang), callback_data="menu:settings"),
         InlineKeyboardButton(text="📋 " + t("menu_help", lang), callback_data="menu:help")],
    ])


def back_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    """Single ⬅️ button returning to the main menu (every submenu has one)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ " + t("menu_main", lang),
                              callback_data="menu:main")],
    ])
