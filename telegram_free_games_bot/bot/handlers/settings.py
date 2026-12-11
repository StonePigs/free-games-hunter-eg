"""/settings /language /region /mysavings — user preferences."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from sqlalchemy import select

from ...config.regions import REGIONS
from ...database import repositories as repo
from ...database.models import User, UserPref
from ...services.savings import user_savings
from ..i18n import t

router = Router()


@router.message(Command("language"))
async def cmd_language(message: Message, data: dict):
    kb = InlineKeyboardBuilder()
    kb.button(text="🇪🇬 العربية", callback_data="lang:ar")
    kb.button(text="🇬🇧 English", callback_data="lang:en")
    kb.adjust(2)
    await message.answer("🌐 " + ("اختار اللغة:" if (message.from_user.language_code or 'ar').startswith('ar') else "Choose language:"),
                         reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("lang:"))
async def cb_language(callback: CallbackQuery, data: dict):
    lang = callback.data.split(":")[-1]
    async with data["session_factory"]() as session:
        user = await session.get(User, callback.from_user.id)
        if user:
            user.language = lang
        pref = await session.get(UserPref, callback.from_user.id)
        if pref:
            pref.language = lang
        await session.commit()
    await callback.message.edit_text(t("start", lang) if lang == "ar" else t("start", lang))
    await callback.answer()


@router.message(Command("region"))
async def cmd_region(message: Message, data: dict):
    kb = InlineKeyboardBuilder()
    for code, info in REGIONS.items():
        kb.button(text=f"{info.name_ar} ({code})", callback_data=f"region:{code}")
    kb.adjust(2)
    await message.answer("🌍 " + ("اختار المنطقة:" if True else "Choose region:"), reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("region:"))
async def cb_region(callback: CallbackQuery, data: dict):
    code = callback.data.split(":")[-1]
    async with data["session_factory"]() as session:
        user = await session.get(User, callback.from_user.id)
        if user:
            user.region = code
        pref = await session.get(UserPref, callback.from_user.id)
        if pref:
            pref.region = code
        await session.commit()
    info = REGIONS[code]
    await callback.message.edit_text(f"🌍 {info.name_ar} ({info.currency}) — " + "تم التغيير.")
    await callback.answer()


@router.message(Command("settings"))
async def cmd_settings(message: Message, data: dict):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    async with data["session_factory"]() as session:
        pref = await session.get(UserPref, message.from_user.id)
    kb = InlineKeyboardBuilder()
    kb.button(text="🌐 Language", callback_data="menu:language")
    kb.button(text="🌍 Region", callback_data="menu:region")
    kb.button(text="🔔 Steam", callback_data="pref:steam")
    kb.button(text="🔔 Epic", callback_data="pref:epic")
    kb.button(text="🔔 GOG", callback_data="pref:gog")
    kb.adjust(2)
    text = "⚙️ <b>Settings</b>\n"
    if pref:
        text += f"Steam: {'✅' if pref.notify_steam else '❌'} | Epic: {'✅' if pref.notify_epic else '❌'} | GOG: {'✅' if pref.notify_gog else '❌'}\n"
        text += f"Min discount: {pref.min_discount_pct}% | Region: {pref.region} | Lang: {pref.language}"
    await message.answer(text, reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("pref:"))
async def cb_pref(callback: CallbackQuery, data: dict):
    platform = callback.data.split(":")[-1]
    async with data["session_factory"]() as session:
        pref = await session.get(UserPref, callback.from_user.id)
        if pref:
            current = getattr(pref, f"notify_{platform}")
            setattr(pref, f"notify_{platform}", not current)
            await session.commit()
    await callback.answer("✅")
    await cmd_settings(callback.message, data)


@router.message(Command("mysavings"))
async def cmd_savings(message: Message, data: dict):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    async with data["session_factory"]() as session:
        total, count = await user_savings(session, message.from_user.id)
        board = await repo.leaderboard(session)
    text = t("savings", lang, count=count, total=f"{total:,.0f}", currency="EGP")
    if board:
        text += "\n\n🏆 " + ("أكتر ناس وفّرت (بموافقتهم):" if lang == "ar" else "Top savers (opted in):")
        for i, (_uid, val) in enumerate(board[:5], 1):
            text += f"\n{i}. {val:,.0f} EGP"
    await message.answer(text)
