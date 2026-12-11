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
    claim_text = t("offer_claimed", lang) if claimed else t("offer_claim", lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + t("offer_get_free", lang), url=store_url)],
        [InlineKeyboardButton(text="🔍 " + t("offer_details", lang), callback_data=f"details:{offer_id}"),
         InlineKeyboardButton(text="🌐 " + t("offer_store", lang), url=store_url)],
        [InlineKeyboardButton(text=claim_text, callback_data=f"claim:{offer_id}")],
    ])


def main_menu_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + t("menu_free", lang), callback_data="menu:free"),
         InlineKeyboardButton(text="⏰ " + t("menu_hurry", lang), callback_data="menu:hurry")],
        [InlineKeyboardButton(text="🔍 " + t("menu_search", lang), callback_data="menu:search"),
         InlineKeyboardButton(text="💸 " + t("menu_deals", lang), callback_data="menu:deals")],
        [InlineKeyboardButton(text="📝 " + t("menu_wishlist", lang), callback_data="menu:wishlist"),
         InlineKeyboardButton(text="💰 " + t("menu_savings", lang), callback_data="menu:savings")],
        [InlineKeyboardButton(text="⚙️ " + t("menu_settings", lang), callback_data="menu:settings")],
    ])


def back_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    """Single ⬅️ button returning to the main menu (every submenu has one)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ " + t("menu_main", lang),
                              callback_data="menu:main")],
    ])
