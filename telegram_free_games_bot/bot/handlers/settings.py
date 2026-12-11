"""/settings /language /region /mysavings — user preferences.

One-message navigation: every view edits the same message in place when
opened from the menu (edit=True). Picking a language or region returns
to the Settings view — never to a new message, never to /start.

Every view takes explicit (user_id, lang) when called from a menu
callback: callback.message.from_user is the BOT, so reading the user
off the message renders the bot's (empty) settings, the bot's language
and the bot's (zero) savings — the live v1.2.0 bug.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ...config.regions import REGIONS
from ...database import repositories as repo
from ...database.models import User, UserPref
from ...services.savings import user_savings
from ..i18n import t
from .common import show, user_lang, view_user

router = Router()


def _back_row(kb: InlineKeyboardBuilder, lang: str) -> None:
    kb.button(text="⬅️ " + t("menu_main", lang), callback_data="menu:main")


def _settings_back_row(kb: InlineKeyboardBuilder, lang: str) -> None:
    kb.button(text=t("settings_back_to", lang), callback_data="menu:settings")


def _settings_text(pref, lang: str) -> str:
    text = t("settings_title", lang) + "\n"
    if pref:
        on = "✅"
        off = "❌"
        text += t("settings_platforms", lang,
                  steam=on if pref.notify_steam else off,
                  epic=on if pref.notify_epic else off,
                  gog=on if pref.notify_gog else off) + "\n"
        text += t("settings_min", lang, pct=pref.min_discount_pct,
                  region=pref.region, language=pref.language)
    return text


def _settings_keyboard(pref, lang: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="🌐 " + t("settings_lang_btn", lang), callback_data="menu:language")
    kb.button(text="🌍 " + t("settings_region_btn", lang), callback_data="menu:region")
    for platform in ("steam", "epic", "gog"):
        on = bool(pref and getattr(pref, f"notify_{platform}", True))
        kb.button(text=f"{'✅' if on else '❌'} {platform.capitalize()}",
                  callback_data=f"pref:{platform}")
    _back_row(kb, lang)
    kb.adjust(2)
    return kb.as_markup()


async def _render_settings(message: Message, session_factory, lang: str, edit: bool,
                           user_id: int | None = None):
    uid = user_id if user_id is not None else (
        message.from_user.id if message.from_user else 0)
    async with session_factory() as session:
        pref = await session.get(UserPref, uid)
    await show(message, _settings_text(pref, lang),
               reply_markup=_settings_keyboard(pref, lang), edit=edit)


def _region_name(code: str, lang: str) -> str:
    info = REGIONS[code]
    return info.name_en if lang == "en" else info.name_ar


@router.message(Command("language"))
async def cmd_language(message: Message, edit: bool = False,
                       user_id: int | None = None, lang: str | None = None):
    # The picker only needs the caller's language; the menu already
    # resolved it (the saved one), a command falls back to the app lang.
    lang = lang or ((message.from_user.language_code or "ar")[:2]
                    if message.from_user else "ar")
    kb = InlineKeyboardBuilder()
    kb.button(text="🇪🇬 العربية", callback_data="lang:ar")
    kb.button(text="🇬🇧 English", callback_data="lang:en")
    _settings_back_row(kb, lang)
    kb.adjust(2)
    await show(message, t("settings_choose_lang", lang),
               reply_markup=kb.as_markup(), edit=edit)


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
    # back to the Settings view, in the same message, in the new language
    await _render_settings(callback.message, session_factory, lang, edit=True,
                           user_id=callback.from_user.id)
    await callback.answer()


@router.message(Command("region"))
async def cmd_region(message: Message, edit: bool = False,
                     user_id: int | None = None, lang: str | None = None):
    lang = lang or ((message.from_user.language_code or "ar")[:2]
                    if message.from_user else "ar")
    kb = InlineKeyboardBuilder()
    for code in REGIONS:
        kb.button(text=f"{_region_name(code, lang)} ({code})",
                  callback_data=f"region:{code}")
    _settings_back_row(kb, lang)
    kb.adjust(2)
    await show(message, t("settings_choose_region", lang),
               reply_markup=kb.as_markup(), edit=edit)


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
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    # confirm briefly, then back to the Settings view in the same message
    await callback.answer(t("settings_region_set", lang,
                            name=_region_name(code, lang),
                            currency=info.currency))
    await _render_settings(callback.message, session_factory, lang, edit=True,
                           user_id=callback.from_user.id)


@router.message(Command("settings"))
async def cmd_settings(message: Message, session_factory, edit: bool = False,
                       user_id: int | None = None, lang: str | None = None):
    _uid, lang = await view_user(session_factory, message, user_id, lang)
    await _render_settings(message, session_factory, lang, edit=edit, user_id=_uid)


@router.callback_query(lambda c: c.data and c.data.startswith("pref:"))
async def cb_pref(callback: CallbackQuery, session_factory):
    platform = callback.data.split(":")[-1]
    lang = await user_lang(session_factory, callback.from_user.id,
                           (callback.from_user.language_code or "ar")[:2])
    async with session_factory() as session:
        pref = await session.get(UserPref, callback.from_user.id)
        if pref:
            current = getattr(pref, f"notify_{platform}")
            setattr(pref, f"notify_{platform}", not current)
            await session.commit()
        # re-read for the fresh toggle state, then edit in place
        pref = await session.get(UserPref, callback.from_user.id)
    await callback.answer("✅")
    await _render_settings(callback.message, session_factory, lang, edit=True,
                           user_id=callback.from_user.id)


@router.message(Command("mysavings"))
async def cmd_savings(message: Message, session_factory, edit: bool = False,
                      user_id: int | None = None, lang: str | None = None):
    uid, lang = await view_user(session_factory, message, user_id, lang)
    async with session_factory() as session:
        totals, count, unknown = await user_savings(session, uid)
        board = await repo.leaderboard(session)
    if totals:
        totals_text = "\n".join(
            t("savings_total_line", lang, total=f"{v:,.2f}", currency=cur)
            for cur, v in sorted(totals.items()))
    else:
        totals_text = t("savings_no_value", lang)
    text = t("savings", lang, count=count, totals=totals_text)
    if unknown:
        text += t("savings_unknown", lang, n=unknown)
    if board:
        text += "\n\n" + t("savings_board", lang)
        for i, (_uid, val) in enumerate(board[:5], 1):
            text += f"\n{i}. {val:,.0f} EGP"
    from ..keyboards.common import back_keyboard
    await show(message, text, reply_markup=back_keyboard(lang), edit=edit)
