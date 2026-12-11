"""Admin panel keyboards — Arabic panel (the admin's language),
every label from the locales."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ...database.repositories import SCAN_CHOICES
from ..i18n import t


def admin_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 " + ("لوحة المعلومات" if lang == "ar" else "Dashboard"), callback_data="admin:dashboard")],
        [InlineKeyboardButton(text="👥 " + ("المستخدمون" if lang == "ar" else "Users"), callback_data="admin:users"),
         InlineKeyboardButton(text="📢 " + ("بث جماعي" if lang == "ar" else "Broadcast"), callback_data="admin:broadcast")],
        [InlineKeyboardButton(text="🔄 " + ("إعادة فحص الآن" if lang == "ar" else "Rescan now"), callback_data="admin:rescan")],
        [InlineKeyboardButton(text="⏱ " + ("وقت فحص Epic" if lang == "ar" else "Epic interval"), callback_data="admin:interval:epic"),
         InlineKeyboardButton(text="⏱ " + ("وقت فحص Steam" if lang == "ar" else "Steam interval"), callback_data="admin:interval:steam")],
        [InlineKeyboardButton(text="⏱ " + ("وقت فحص GOG" if lang == "ar" else "GOG interval"), callback_data="admin:interval:gog"),
         InlineKeyboardButton(text="📝 " + ("حد الـ Wishlist" if lang == "ar" else "Wishlist limit"), callback_data="admin:wishlist_limit")],
        [InlineKeyboardButton(text="🔌 " + ("المصادر" if lang == "ar" else "Sources"), callback_data="admin:sources"),
         InlineKeyboardButton(text="📋 " + ("سجل الأخطاء" if lang == "ar" else "Error log"), callback_data="admin:errors")],
        [InlineKeyboardButton(text=t("admin_channel", lang), callback_data="admin:channel"),
         InlineKeyboardButton(text="🎮 " + ("العروض" if lang == "ar" else "Offers"), callback_data="admin:offers")],
        [InlineKeyboardButton(text=t("admin_fix_prices", lang), callback_data="admin:fix_prices")],
    ])


def admin_back_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("admin_back", lang), callback_data="admin:main")],
    ])


def scan_interval_keyboard(platform: str, lang: str = "ar") -> InlineKeyboardMarkup:
    rows = []
    for minutes in SCAN_CHOICES:
        rows.append([InlineKeyboardButton(text=f"{minutes} min", callback_data=f"admin:set_interval:{platform}:{minutes}")])
    rows.append([InlineKeyboardButton(text=t("admin_back", lang), callback_data="admin:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
