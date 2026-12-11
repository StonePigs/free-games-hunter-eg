"""/admin panel — admin-only inline keyboards, single-message navigation.

Dashboard, users (detail + ban/unban buttons), offers (remove), wishlist
limit, source toggles, per-platform scan intervals (live reschedule),
channel settings (language, instant posts, digest on/off + time — all
live, no restart), price repair for zero-price offers, manual rescan,
broadcast with preview, last-20 error log. Broadcast is a two-step flow:
admin sends the text, bot shows a preview with a Confirm button.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from sqlalchemy import select

from ...database import repositories as repo
from ...database.models import Offer, ScanLog, User
from ...scheduler.jobs import apply_digest_time, apply_scan_intervals
from ...services import scanner as scanner_svc
from ...services.channel_settings import get_channel_settings
from ...services.itad import ITADClient
from ...services.price_resolve import repair_zero_prices
from ..i18n import t
from ..keyboards.admin import admin_back_keyboard, admin_keyboard, scan_interval_keyboard

router = Router()
_PENDING_BROADCAST: dict[int, str] = {}
ADMIN_LANG = "ar"  # the admin panel speaks Arabic (the admin's language)


def _is_admin(who_id: int, settings) -> bool:
    return who_id in settings.admin_ids


async def _guard(callback: CallbackQuery, settings) -> bool:
    if _is_admin(callback.from_user.id, settings):
        return True
    await callback.answer(t("admin_only", ADMIN_LANG), show_alert=True)
    return False


@router.message(Command("admin"))
async def cmd_admin(message: Message, settings):
    if message.from_user.id not in settings.admin_ids:
        await message.answer(t("admin_only", "ar"))
        return
    await message.answer(t("admin_title", ADMIN_LANG),
                         reply_markup=admin_keyboard(ADMIN_LANG))


@router.callback_query(lambda c: c.data == "admin:main")
async def cb_admin_main(callback: CallbackQuery, settings):
    if not await _guard(callback, settings):
        return
    await callback.message.edit_text(t("admin_title", ADMIN_LANG),
                                     reply_markup=admin_keyboard(ADMIN_LANG))
    await callback.answer()


async def _dashboard_text(session) -> str:
    counts = await repo.count_users(session)
    lines = [t("admin_dash_users", ADMIN_LANG, total=counts["users"],
               active=counts["active_users"]),
             t("admin_dash_offers", ADMIN_LANG, total=counts["offers"],
               active=counts["active_offers"])]
    for platform in ("epic", "steam", "gog"):
        last = await repo.last_scan(session, platform)
        enabled = await repo.get_config(session, f"source_{platform}")
        minutes = await repo.get_scan_minutes(session, platform)
        status = last.status if last else "never"
        lines.append(t("admin_dash_platform", ADMIN_LANG, platform=platform.upper(),
                       state=t("admin_state_on", ADMIN_LANG) if enabled != "false"
                       else t("admin_state_off", ADMIN_LANG),
                       minutes=minutes, status=status))
    return "\n".join(lines)


@router.callback_query(lambda c: c.data == "admin:dashboard")
async def cb_dashboard(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    async with session_factory() as session:
        text = await _dashboard_text(session)
    await callback.message.edit_text(text, reply_markup=admin_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:rescan")
async def cb_rescan(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    await callback.answer(t("admin_scanning", ADMIN_LANG))
    itad = ITADClient(settings.ITAD_API_KEY)
    total = 0
    async with session_factory() as session:
        for fn in (scanner_svc.scan_epic, scanner_svc.scan_steam, scanner_svc.scan_gog):
            new = await fn(session, itad, settings.DEFAULT_REGION)
            total += len(new)
    await callback.message.edit_text(
        t("admin_rescan_done", ADMIN_LANG, total=total),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:interval:"))
async def cb_interval_menu(callback: CallbackQuery, settings):
    if not await _guard(callback, settings):
        return
    platform = callback.data.split(":")[-1]
    minimum = {"epic": 5, "steam": 10, "gog": 10}.get(platform, 10)
    await callback.message.edit_text(
        t("admin_interval_title", ADMIN_LANG, platform=platform.upper(), min=minimum),
        reply_markup=scan_interval_keyboard(platform, ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:set_interval:"))
async def cb_set_interval(callback: CallbackQuery, settings, session_factory, scheduler):
    if not await _guard(callback, settings):
        return
    _, _, _, platform, minutes_s = callback.data.split(":")
    minutes = int(minutes_s)
    async with session_factory() as session:
        await repo.set_config(session, f"{platform}_scan_minutes", str(minutes))
    if scheduler is not None:
        await apply_scan_intervals(scheduler, session_factory)
    await callback.message.edit_text(
        t("admin_interval_set", ADMIN_LANG, platform=platform.upper(), minutes=minutes),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:wishlist_limit")
async def cb_wishlist_limit(callback: CallbackQuery, settings):
    if not await _guard(callback, settings):
        return
    kb = InlineKeyboardBuilder()
    for limit in (3, 5, 10):
        kb.button(text=str(limit), callback_data=f"admin:set_wishlist_limit:{limit}")
    kb.button(text=t("admin_back", ADMIN_LANG), callback_data="admin:main")
    kb.adjust(3)
    await callback.message.edit_text(t("admin_wishlist_limit_title", ADMIN_LANG),
                                     reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:set_wishlist_limit:"))
async def cb_set_wishlist_limit(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    limit = callback.data.split(":")[-1]
    async with session_factory() as session:
        await repo.set_config(session, "wishlist_limit", limit)
    await callback.message.edit_text(
        t("admin_wishlist_limit_set", ADMIN_LANG, limit=limit),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:sources")
async def cb_sources(callback: CallbackQuery, settings):
    if not await _guard(callback, settings):
        return
    kb = InlineKeyboardBuilder()
    for platform in ("epic", "steam", "gog"):
        kb.button(text=f"Toggle {platform}", callback_data=f"admin:toggle_source:{platform}")
    kb.button(text=t("admin_back", ADMIN_LANG), callback_data="admin:main")
    kb.adjust(3)
    await callback.message.edit_text(t("admin_sources_title", ADMIN_LANG),
                                     reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:toggle_source:"))
async def cb_toggle_source(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    platform = callback.data.split(":")[-1]
    async with session_factory() as session:
        current = await repo.get_config(session, f"source_{platform}")
        new = "false" if current != "false" else "true"
        await repo.set_config(session, f"source_{platform}", new)
    state = (t("admin_state_on", ADMIN_LANG) if new == "true"
             else t("admin_state_off", ADMIN_LANG))
    await callback.message.edit_text(
        t("admin_source_set", ADMIN_LANG, platform=platform.upper(), state=state),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


def _users_keyboard(users: list[User]) -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    for user in users:
        label = f"{'⛔ ' if user.is_banned else ''}@{user.username or user.id}"
        kb.button(text=label, callback_data=f"admin:user:{user.id}")
    kb.button(text=t("admin_back", ADMIN_LANG), callback_data="admin:main")
    kb.adjust(1)
    return kb


@router.callback_query(lambda c: c.data == "admin:users")
async def cb_users(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    async with session_factory() as session:
        counts = await repo.count_users(session)
        banned = (await session.execute(
            select(User).where(User.is_banned.is_(True)))).scalars().all()
        users = list((await session.execute(
            select(User).order_by(User.created_at.desc()).limit(8))).scalars().all())
    if not users:
        await callback.message.edit_text(t("admin_no_users", ADMIN_LANG),
                                         reply_markup=admin_back_keyboard(ADMIN_LANG))
        await callback.answer()
        return
    await callback.message.edit_text(
        t("admin_users", ADMIN_LANG, total=counts["users"],
          active=counts["active_users"], banned=len(banned)),
        reply_markup=_users_keyboard(users).as_markup())
    await callback.answer()


async def _render_user_detail(callback: CallbackQuery, session_factory, user_id: int) -> bool:
    """Edit the message into one user's detail view. Returns False if
    the user does not exist (caller answers the alert)."""
    async with session_factory() as session:
        user = await session.get(User, user_id)
    if not user:
        return False
    kb = InlineKeyboardBuilder()
    kb.button(text=(t("admin_unban", ADMIN_LANG) if user.is_banned
                    else t("admin_ban", ADMIN_LANG)),
              callback_data=f"admin:toggle_ban:{user.id}")
    kb.button(text="⬅️ " + ("المستخدمون" if ADMIN_LANG == "ar" else "Users"),
              callback_data="admin:users")
    kb.adjust(1)
    name = user.first_name or str(user.id)
    await callback.message.edit_text(
        t("admin_user_detail", ADMIN_LANG, name=name, id=user.id,
          username=user.username or "-", language=user.language or "-",
          region=user.region or "-",
          sub="✅" if user.subscribed else "❌",
          status=("⛔ محظور" if user.is_banned else "✅ نشط")),
        reply_markup=kb.as_markup())
    return True


@router.callback_query(lambda c: c.data and c.data.startswith("admin:user:"))
async def cb_user_detail(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    user_id = int(callback.data.split(":")[-1])
    if not await _render_user_detail(callback, session_factory, user_id):
        await callback.answer(t("admin_user_not_found", ADMIN_LANG), show_alert=True)
        return
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:toggle_ban:"))
async def cb_toggle_ban(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    user_id = int(callback.data.split(":")[-1])
    async with session_factory() as session:
        user = await session.get(User, user_id)
        if not user:
            await callback.answer(t("admin_user_not_found", ADMIN_LANG), show_alert=True)
            return
        user.is_banned = not user.is_banned
        banned = user.is_banned
        await session.commit()
    # re-render the detail view with the new state, then one toast
    await _render_user_detail(callback, session_factory, user_id)
    await callback.answer(
        t("admin_banned", ADMIN_LANG, id=user_id) if banned
        else t("admin_unbanned", ADMIN_LANG, id=user_id))


async def _render_offers(callback: CallbackQuery, session_factory) -> None:
    async with session_factory() as session:
        offers = await repo.active_offers(session, limit=10)
    if not offers:
        await callback.message.edit_text(t("admin_no_offers", ADMIN_LANG),
                                         reply_markup=admin_back_keyboard(ADMIN_LANG))
        return
    kb = InlineKeyboardBuilder()
    for offer in offers:
        kb.button(text=f"❌ {offer.title[:32]} ({offer.platform.upper()})",
                  callback_data=f"admin:remove_offer:{offer.id}")
    kb.button(text=t("admin_back", ADMIN_LANG), callback_data="admin:main")
    kb.adjust(1)
    await callback.message.edit_text(t("admin_offers", ADMIN_LANG),
                                     reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data == "admin:offers")
async def cb_offers(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    await _render_offers(callback, session_factory)
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:remove_offer:"))
async def cb_remove_offer(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    offer_id = int(callback.data.split(":")[-1])
    async with session_factory() as session:
        offer = await session.get(Offer, offer_id)
        if offer:
            offer.status = "expired"
            title = offer.title
            await session.commit()
        else:
            title = ""
    await _render_offers(callback, session_factory)
    if title:
        await callback.answer(t("admin_offer_removed", ADMIN_LANG, title=title))
    else:
        await callback.answer()


def _channel_keyboard(cfg: dict) -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    other = "ar" if cfg["lang"] == "en" else "en"
    kb.button(text=f"🌐 Language: {cfg['lang'].upper()} → {other.upper()}",
              callback_data="admin:channel:lang")
    kb.button(text=f"⚡ Instant posts: {'✅' if cfg['instant_posts'] else '❌'}",
              callback_data="admin:channel:instant")
    kb.button(text=f"📅 Digest: {'✅' if cfg['digest'] else '❌'}",
              callback_data="admin:channel:digest")
    for hhmm in ("12:00", "18:00", "19:00", "21:00"):
        mark = "✅ " if cfg["digest_time"] == hhmm else ""
        kb.button(text=f"{mark}🕖 {hhmm}", callback_data=f"admin:channel:time:{hhmm}")
    kb.button(text="🧪 " + ("بوست تجريبي" if ADMIN_LANG == "ar" else "Test post"),
              callback_data="admin:channel:test")
    kb.button(text=t("admin_back", ADMIN_LANG), callback_data="admin:main")
    kb.adjust(2)
    return kb


@router.callback_query(lambda c: c.data == "admin:channel")
async def cb_channel(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    async with session_factory() as session:
        cfg = await get_channel_settings(session)
    state = lambda on: (t("admin_state_on", ADMIN_LANG) if on
                        else t("admin_state_off", ADMIN_LANG))
    await callback.message.edit_text(
        t("admin_channel_title", ADMIN_LANG, language=cfg["lang"].upper(),
          instant=state(cfg["instant_posts"]), digest=state(cfg["digest"]),
          time=cfg["digest_time"]),
        reply_markup=_channel_keyboard(cfg).as_markup())
    await callback.answer()


async def _render_channel(callback: CallbackQuery, session_factory) -> None:
    async with session_factory() as session:
        cfg = await get_channel_settings(session)
    state = lambda on: (t("admin_state_on", ADMIN_LANG) if on
                        else t("admin_state_off", ADMIN_LANG))
    await callback.message.edit_text(
        t("admin_channel_title", ADMIN_LANG, language=cfg["lang"].upper(),
          instant=state(cfg["instant_posts"]), digest=state(cfg["digest"]),
          time=cfg["digest_time"]),
        reply_markup=_channel_keyboard(cfg).as_markup())


@router.callback_query(lambda c: c.data == "admin:channel")
async def cb_channel(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    await _render_channel(callback, session_factory)
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:channel:"))
async def cb_channel_action(callback: CallbackQuery, settings, session_factory, scheduler):
    if not await _guard(callback, settings):
        return
    # "admin:channel:time:19:00" contains a colon in the value — split
    # with maxsplit so the time stays whole
    parts = callback.data.split(":", 3)
    action = parts[2]
    if action == "test":
        async with session_factory() as session:
            cfg = await get_channel_settings(session)
        try:
            await callback.bot.send_message(
                settings.channel_chat_id,
                t("admin_test_post_text", cfg["lang"]))
            await callback.answer(t("admin_test_post_sent", ADMIN_LANG))
        except Exception as exc:  # noqa: BLE001
            await callback.answer(f"❌ {exc}", show_alert=True)
        return
    async with session_factory() as session:
        cfg = await get_channel_settings(session)
        if action == "lang":
            new_lang = "ar" if cfg["lang"] == "en" else "en"
            await repo.set_config(session, "channel_lang", new_lang)
            toast = t("admin_lang_set", ADMIN_LANG, language=new_lang.upper())
        elif action == "instant":
            new = "false" if cfg["instant_posts"] else "true"
            await repo.set_config(session, "channel_instant_posts", new)
            state = (t("admin_state_on", ADMIN_LANG) if new == "true"
                     else t("admin_state_off", ADMIN_LANG))
            toast = t("admin_instant_set", ADMIN_LANG, state=state)
        elif action == "digest":
            new = "false" if cfg["digest"] else "true"
            await repo.set_config(session, "channel_digest", new)
            state = (t("admin_state_on", ADMIN_LANG) if new == "true"
                     else t("admin_state_off", ADMIN_LANG))
            toast = t("admin_digest_set", ADMIN_LANG, state=state)
        elif action == "time":
            hhmm = parts[3]
            await repo.set_config(session, "digest_time", hhmm)
            if scheduler is not None:
                await apply_digest_time(scheduler, session_factory)
            toast = t("admin_digest_time_set", ADMIN_LANG, time=hhmm)
        else:
            await callback.answer()
            return
    # re-render the channel view with the new state, then one toast
    await _render_channel(callback, session_factory)
    await callback.answer(toast)


@router.callback_query(lambda c: c.data == "admin:fix_prices")
async def cb_fix_prices(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    await callback.answer(t("admin_scanning", ADMIN_LANG))
    itad = ITADClient(settings.ITAD_API_KEY)
    async with session_factory() as session:
        result = await repair_zero_prices(session, itad, settings.DEFAULT_REGION)
    await callback.message.edit_text(
        t("admin_prices_fixed", ADMIN_LANG, fixed=result["fixed"], total=result["total"]),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:errors")
async def cb_errors(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    async with session_factory() as session:
        rows = list((await session.execute(
            select(ScanLog).where(ScanLog.status == "error").order_by(ScanLog.scanned_at.desc()).limit(20)
        )).scalars().all())
    if not rows:
        await callback.message.edit_text(t("admin_errors_none", ADMIN_LANG),
                                         reply_markup=admin_back_keyboard(ADMIN_LANG))
    else:
        lines = [t("admin_errors_title", ADMIN_LANG)]
        for row in rows:
            lines.append(f"• {row.platform} {row.scanned_at}: {(row.error or '')[:120]}")
        await callback.message.edit_text("\n".join(lines),
                                         reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:broadcast")
async def cb_broadcast(callback: CallbackQuery, settings):
    if not await _guard(callback, settings):
        return
    _PENDING_BROADCAST[callback.from_user.id] = ""
    await callback.message.edit_text(t("admin_broadcast_ask", ADMIN_LANG))
    await callback.answer()


@router.message(lambda m: m.from_user and m.from_user.id in _PENDING_BROADCAST and m.text and not m.text.startswith("/"))
async def on_broadcast_text(message: Message, settings):
    if message.from_user.id not in settings.admin_ids:
        return
    if _PENDING_BROADCAST.get(message.from_user.id) != "":
        return
    _PENDING_BROADCAST[message.from_user.id] = message.text
    kb = InlineKeyboardBuilder()
    kb.button(text=t("admin_broadcast_send", ADMIN_LANG), callback_data="admin:broadcast:confirm")
    kb.button(text=t("admin_broadcast_cancel", ADMIN_LANG), callback_data="admin:broadcast:cancel")
    kb.adjust(2)
    await message.answer(f"{t('admin_broadcast_preview', ADMIN_LANG)}\n\n{message.text}",
                         reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data in ("admin:broadcast:confirm", "admin:broadcast:cancel"))
async def cb_broadcast_confirm(callback: CallbackQuery, settings, session_factory):
    if not await _guard(callback, settings):
        return
    text = _PENDING_BROADCAST.pop(callback.from_user.id, "")
    if callback.data.endswith("cancel") or not text:
        await callback.message.edit_text(t("admin_broadcast_cancelled", ADMIN_LANG),
                                         reply_markup=admin_back_keyboard(ADMIN_LANG))
        await callback.answer()
        return
    from sqlalchemy import select as _select
    from ...services.notifications import BroadcastQueue
    async with session_factory() as session:
        ids = [r[0] for r in (await session.execute(
            _select(User.id).where(User.subscribed.is_(True), User.is_banned.is_(False)))).all()]
    queue = BroadcastQueue(callback.bot)
    result = await queue.broadcast(ids, text)
    await callback.message.edit_text(
        t("admin_broadcast_done", ADMIN_LANG, sent=result["sent"], failed=result["failed"]),
        reply_markup=admin_back_keyboard(ADMIN_LANG))
    await callback.answer()


# Ban/unban commands (admin-only, text form — simple and auditable)
@router.message(Command("ban"))
async def cmd_ban(message: Message, settings, session_factory):
    if message.from_user.id not in settings.admin_ids:
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(t("admin_ban_usage", ADMIN_LANG))
        return
    async with session_factory() as session:
        user = await session.get(User, int(parts[1]))
        if user:
            user.is_banned = True
            await session.commit()
            await message.answer(t("admin_banned", ADMIN_LANG, id=parts[1]))
        else:
            await message.answer(t("admin_user_not_found", ADMIN_LANG))


@router.message(Command("unban"))
async def cmd_unban(message: Message, settings, session_factory):
    if message.from_user.id not in settings.admin_ids:
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(t("admin_unban_usage", ADMIN_LANG))
        return
    async with session_factory() as session:
        user = await session.get(User, int(parts[1]))
        if user:
            user.is_banned = False
            await session.commit()
            await message.answer(t("admin_unbanned", ADMIN_LANG, id=parts[1]))
        else:
            await message.answer(t("admin_user_not_found", ADMIN_LANG))
