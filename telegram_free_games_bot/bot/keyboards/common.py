"""Inline keyboards for users."""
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
    claim_text = "✅ تم الاستلام" if claimed else ("✅ خدتها" if lang == "ar" else "✅ Claimed it")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + ("احصل عليها مجاناً" if lang == "ar" else "Get it free"), url=store_url)],
        [InlineKeyboardButton(text="🔍 " + ("تفاصيل" if lang == "ar" else "Details"), callback_data=f"details:{offer_id}"),
         InlineKeyboardButton(text="🌐 " + ("المتجر" if lang == "ar" else "Store"), url=store_url)],
        [InlineKeyboardButton(text=claim_text, callback_data=f"claim:{offer_id}")],
    ])


def main_menu_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    ar = lang == "ar"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 " + ("العروض الحالية" if ar else "Current offers"), callback_data="menu:free"),
         InlineKeyboardButton(text="⏰ " + ("لازم تلحق" if ar else "Hurry"), callback_data="menu:hurry")],
        [InlineKeyboardButton(text="🔍 " + ("بحث" if ar else "Search"), callback_data="menu:search"),
         InlineKeyboardButton(text="💸 " + ("خصومات" if ar else "Deals"), callback_data="menu:deals")],
        [InlineKeyboardButton(text="📝 " + ("أمنياتي" if ar else "Wishlist"), callback_data="menu:wishlist"),
         InlineKeyboardButton(text="💰 " + ("وفّرت كام؟" if ar else "My savings"), callback_data="menu:savings")],
        [InlineKeyboardButton(text="⚙️ " + ("الإعدادات" if ar else "Settings"), callback_data="menu:settings")],
    ])


def back_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    """Single ⬅️ button returning to the main menu (every submenu has one)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ " + ("القائمة الرئيسية" if lang == "ar" else "Main menu"),
                              callback_data="menu:main")],
    ])
