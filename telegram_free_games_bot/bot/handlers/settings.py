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


def _back_row(kb: InlineKeyboardBuilder, lang: str) -> None:
    kb.button(text="⬅️ " + ("القائمة الرئيسية" if lang == "ar" else "Main menu"),
              callback_data="menu:main")


@router.message(Command("language"))
async def cmd_language(message: Message):
    lang = (message.from_user.language_code or "ar")[:2]
    kb = InlineKeyboardBuilder()
    kb.button(text="🇪🇬 العربية", callback_data="lang:ar")
    kb.button(text="🇬🇧 English", callback_data="lang:en")
    _back_row(kb, lang)
    kb.adjust(2)
    await message.answer("🌐 " + ("اختار اللغة:" if (message.from_user.language_code or 'ar').startswith('ar') else "Choose language:"),
                         reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("lang:"))
async def cb_language(callback: CallbackQuery, session_factory):
    lang = callback.data.split(":")[-1]
    async with session_factory() as session:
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
async def cmd_region(message: Message):
    lang = (message.from_user.language_code or "ar")[:2]
    kb = InlineKeyboardBuilder()
    for code, info in REGIONS.items():
        kb.button(text=f"{info.name_ar} ({code})", callback_data=f"region:{code}")
    _back_row(kb, lang)
    kb.adjust(2)
    await message.answer("🌍 " + ("اختار المنطقة:" if True else "Choose region:"), reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data and c.data.startswith("region:"))
async def cb_region(callback: CallbackQuery, session_factory):
    code = callback.data.split(":")[-1]
    async with session_factory() as session:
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


def _settings_text(pref, lang: str) -> str:
    text = "⚙️ <b>Settings</b>\n"
    if pref:
        text += f"Steam: {'✅' if pref.notify_steam else '❌'} | Epic: {'✅' if pref.notify_epic else '❌'} | GOG: {'✅' if pref.notify_gog else '❌'}\n"
        text += f"Min discount: {pref.min_discount_pct}% | Region: {pref.region} | Lang: {pref.language}"
    return text


def _settings_keyboard(pref, lang: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="🌐 Language", callback_data="menu:language")
    kb.button(text="🌍 Region", callback_data="menu:region")
    for platform in ("steam", "epic", "gog"):
        on = bool(pref and getattr(pref, f"notify_{platform}", True))
        kb.button(text=f"{'✅' if on else '❌'} {platform.capitalize()}",
                  callback_data=f"pref:{platform}")
    _back_row(kb, lang)
    kb.adjust(2)
    return kb.as_markup()


@router.message(Command("settings"))
async def cmd_settings(message: Message, session_factory):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    async with session_factory() as session:
        pref = await session.get(UserPref, message.from_user.id)
    await message.answer(_settings_text(pref, lang),
                         reply_markup=_settings_keyboard(pref, lang))


@router.callback_query(lambda c: c.data and c.data.startswith("pref:"))
async def cb_pref(callback: CallbackQuery, session_factory):
    platform = callback.data.split(":")[-1]
    lang = (callback.from_user.language_code or "ar")[:2]
    async with session_factory() as session:
        pref = await session.get(UserPref, callback.from_user.id)
        if pref:
            current = getattr(pref, f"notify_{platform}")
            setattr(pref, f"notify_{platform}", not current)
            await session.commit()
        # re-read for the fresh toggle state, then edit in place
        pref = await session.get(UserPref, callback.from_user.id)
    await callback.answer("✅")
    try:
        await callback.message.edit_text(_settings_text(pref, lang),
                                         reply_markup=_settings_keyboard(pref, lang))
    except Exception:
        await callback.message.answer(_settings_text(pref, lang),
                                      reply_markup=_settings_keyboard(pref, lang))


@router.message(Command("mysavings"))
async def cmd_savings(message: Message, session_factory):
    lang = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    async with session_factory() as session:
        total, count = await user_savings(session, message.from_user.id)
        board = await repo.leaderboard(session)
    text = t("savings", lang, count=count, total=f"{total:,.0f}", currency="EGP")
    if board:
        text += "\n\n🏆 " + ("أكتر ناس وفّرت (بموافقتهم):" if lang == "ar" else "Top savers (opted in):")
        for i, (_uid, val) in enumerate(board[:5], 1):
            text += f"\n{i}. {val:,.0f} EGP"
    await message.answer(text)
