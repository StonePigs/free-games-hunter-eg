"""Common commands: /start /help /status /subscribe /unsubscribe + join check."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ...database import repositories as repo
from ...database.models import User
from ..i18n import t
from ..keyboards.common import main_menu_keyboard

router = Router()


def _lang(message: Message) -> str:
    return (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"


async def user_lang(session_factory, user_id: int, fallback: str = "ar") -> str:
    """The user's SAVED language (from /language), falling back to their
    Telegram app language. Handlers must prefer this over language_code
    alone, or /language appears to do nothing."""
    try:
        async with session_factory() as session:
            user = await session.get(User, user_id)
            if user and user.language in ("ar", "en"):
                return user.language
    except Exception:
        pass
    return fallback if fallback in ("ar", "en") else "ar"


async def view_user(session_factory, message: Message, user_id: int | None = None,
                    lang: str | None = None) -> tuple[int, str]:
    """(user_id, lang) for a view, whether opened by a command or from the
    menu. CRITICAL: ``callback.message.from_user`` is the BOT, never the
    tapping user — a menu view that reads the user/language off the
    message renders for the bot: wrong language, empty settings, 0
    savings. That was the live v1.2.0 bug (user picked English, every
    menu view stayed Arabic and /mysavings showed 0). Menu callbacks
    must pass the tapping user's id/lang explicitly."""
    uid = user_id if user_id is not None else (
        message.from_user.id if message.from_user else 0)
    if lang in ("ar", "en"):
        return uid, lang
    fb = (message.from_user.language_code or "ar")[:2] if message.from_user else "ar"
    return uid, await user_lang(session_factory, uid, fb)


async def show(message: Message, text: str, reply_markup=None, edit: bool = False):
    """Render one view. Menu navigation (edit=True) edits the SAME
    message in place — back/forward/settings all live in one message.
    Commands (edit=False) send a new message as before."""
    if edit:
        try:
            await message.edit_text(text, reply_markup=reply_markup)
            return
        except Exception:
            pass
    await message.answer(text, reply_markup=reply_markup)


async def _ensure_user(message: Message, session_factory):
    sf = session_factory
    async with sf() as session:
        lang = _lang(message)
        user = await repo.upsert_user(session, message.from_user.id,
                                      message.from_user.username,
                                      message.from_user.first_name, lang)
        return user.language or lang


@router.message(Command("start"))
async def cmd_start(message: Message, session_factory):
    lang = await _ensure_user(message, session_factory)
    await message.answer(t("start", lang), reply_markup=main_menu_keyboard(lang))


@router.message(Command("help"))
async def cmd_help(message: Message, session_factory, settings):
    lang = await _ensure_user(message, session_factory)
    # Admin-only commands (/status, /admin) are listed only for admins —
    # a normal user must never even learn they exist.
    key = "help_admin" if message.from_user.id in settings.admin_ids else "help"
    await message.answer(t(key, lang))


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, session_factory):
    lang = await _ensure_user(message, session_factory)
    async with session_factory() as session:
        user = await session.get(User, message.from_user.id)
        if user:
            user.subscribed = True
            await session.commit()
    await message.answer(t("subscribed", lang))


@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message, session_factory):
    lang = await _ensure_user(message, session_factory)
    async with session_factory() as session:
        user = await session.get(User, message.from_user.id)
        if user:
            user.subscribed = False
            await session.commit()
    await message.answer(t("unsubscribed", lang))


@router.message(Command("status"))
async def cmd_status(message: Message, session_factory, settings):
    lang = await _ensure_user(message, session_factory)
    # Internal monitoring numbers (user counts, offer counts, scan
    # internals) are admin-only: a normal user must never see them.
    if message.from_user.id not in settings.admin_ids:
        await message.answer(t("admin_only", lang))
        return
    lines = [t("status_title", lang)]
    async with session_factory() as session:
        counts = await repo.count_users(session)
        lines.append(f"👥 Users: {counts['users']} | Active: {counts['active_users']}")
        lines.append(f"🎮 Offers: {counts['offers']} | Active: {counts['active_offers']}")
        for platform in ("epic", "steam", "gog"):
            last = await repo.last_scan(session, platform)
            if last is None:
                lines.append(f"• {platform.upper()}: never scanned")
            else:
                lines.append(f"• {platform.upper()}: {last.status} — last {last.scanned_at} "
                             f"(found {last.found}, new {last.new_offers})")
    await message.answer("\n".join(lines))


@router.callback_query(lambda c: c.data == "check_join")
async def cb_check_join(callback: CallbackQuery, settings):
    bot = callback.bot
    try:
        member = await bot.get_chat_member(settings.channel_chat_id, callback.from_user.id)
        ok = member.status in ("member", "administrator", "creator")
    except Exception:
        ok = False
    lang = (callback.from_user.language_code or "ar")[:2]
    if ok:
        await callback.message.edit_text(t("joined_ok", lang))
    else:
        await callback.answer(t("not_joined", lang), show_alert=True)
    await callback.answer()
