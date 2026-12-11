"""Admin panel keyboards."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ...database.repositories import SCAN_CHOICES


def admin_keyboard(lang: str = "ar") -> InlineKeyboardMarkup:
    ar = lang == "ar"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 " + ("لوحة المعلومات" if ar else "Dashboard"), callback_data="admin:dashboard")],
        [InlineKeyboardButton(text="👥 " + ("المستخدمون" if ar else "Users"), callback_data="admin:users"),
         InlineKeyboardButton(text="📢 " + ("بث جماعي" if ar else "Broadcast"), callback_data="admin:broadcast")],
        [InlineKeyboardButton(text="🔄 " + ("إعادة فحص الآن" if ar else "Rescan now"), callback_data="admin:rescan")],
        [InlineKeyboardButton(text="⏱ " + ("وقت فحص Epic" if ar else "Epic interval"), callback_data="admin:interval:epic"),
         InlineKeyboardButton(text="⏱ " + ("وقت فحص Steam" if ar else "Steam interval"), callback_data="admin:interval:steam")],
        [InlineKeyboardButton(text="⏱ " + ("وقت فحص GOG" if ar else "GOG interval"), callback_data="admin:interval:gog"),
         InlineKeyboardButton(text="📝 " + ("حد الـ Wishlist" if ar else "Wishlist limit"), callback_data="admin:wishlist_limit")],
        [InlineKeyboardButton(text="🔌 " + ("المصادر" if ar else "Sources"), callback_data="admin:sources"),
         InlineKeyboardButton(text="📋 " + ("سجل الأخطاء" if ar else "Error log"), callback_data="admin:errors")],
    ])


def scan_interval_keyboard(platform: str) -> InlineKeyboardMarkup:
    rows = []
    for minutes in SCAN_CHOICES:
        rows.append([InlineKeyboardButton(text=f"{minutes} min", callback_data=f"admin:set_interval:{platform}:{minutes}")])
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data="admin:dashboard")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
