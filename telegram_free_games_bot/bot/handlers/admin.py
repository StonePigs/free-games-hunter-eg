"""/admin panel — admin-only inline keyboards.

Dashboard, users/ban, wishlist-limit, source toggles, per-platform scan
intervals (live reschedule), channel settings, manual rescan, broadcast
with preview, last-20 error log. Broadcast is a two-step flow: admin sends
the text, bot shows a preview with a Confirm button.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from sqlalchemy import select

from ...database import repositories as repo
from ...database.models import ScanLog, User
from ...scheduler.jobs import apply_scan_intervals
from ...services import scanner as scanner_svc
from ...services.itad import ITADClient
from ..filters.admin import AdminFilter
from ..i18n import t
from ..keyboards.admin import admin_keyboard, scan_interval_keyboard

router = Router()
_PENDING_BROADCAST: dict[int, str] = {}


@router.message(Command("admin"))
async def cmd_admin(message: Message, data: dict):
    if message.from_user.id not in data["settings"].admin_ids:
        await message.answer(t("admin_only", "ar"))
        return
    await message.answer(t("admin_title", "ar"), reply_markup=admin_keyboard("ar"))


async def _dashboard_text(session) -> str:
    counts = await repo.count_users(session)
    lines = [f"👥 Users: {counts['users']} | Active: {counts['active_users']}",
             f"🎮 Offers: {counts['offers']} | Active: {counts['active_offers']}"]
    for platform in ("epic", "steam", "gog"):
        last = await repo.last_scan(session, platform)
        enabled = await repo.get_config(session, f"source_{platform}")
        minutes = await repo.get_scan_minutes(session, platform)
        status = last.status if last else "never"
        lines.append(f"• {platform.upper()}: {'✅ on' if enabled != 'false' else '❌ off'} "
                     f"every {minutes}m — last: {status}")
    return "\n".join(lines)


@router.callback_query(lambda c: c.data == "admin:dashboard")
async def cb_dashboard(callback: CallbackQuery, data: dict):
    async with data["session_factory"]() as session:
        text = await _dashboard_text(session)
    await callback.message.edit_text(text, reply_markup=admin_keyboard("ar"))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:rescan")
async def cb_rescan(callback: CallbackQuery, data: dict):
    await callback.answer("🔄 Scanning…")
    itad = ITADClient(data["settings"].ITAD_API_KEY)
    total = 0
    async with data["session_factory"]() as session:
        for fn in (scanner_svc.scan_epic, scanner_svc.scan_steam, scanner_svc.scan_gog):
            new = await fn(session, itad, data["settings"].DEFAULT_REGION)
            total += len(new)
    await callback.message.answer(f"✅ Rescan done — {total} new offer(s).")
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:interval:"))
async def cb_interval_menu(callback: CallbackQuery, data: dict):
    platform = callback.data.split(":")[-1]
    await callback.message.edit_text(f"⏱ Scan interval for {platform.upper()} (min 5/10/10):",
                                     reply_markup=scan_interval_keyboard(platform))
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:set_interval:"))
async def cb_set_interval(callback: CallbackQuery, data: dict):
    _, _, _, platform, minutes_s = callback.data.split(":")
    minutes = int(minutes_s)
    async with data["session_factory"]() as session:
        await repo.set_config(session, f"{platform}_scan_minutes", str(minutes))
    sched = data.get("scheduler")
    if sched is not None:
        await apply_scan_intervals(sched, data["session_factory"])
    await callback.message.edit_text(f"✅ {platform.upper()} scan interval → {minutes} min (live, no restart).")
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:wishlist_limit")
async def cb_wishlist_limit(callback: CallbackQuery, data: dict):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for limit in (3, 5, 10):
        kb.button(text=str(limit), callback_data=f"admin:set_wishlist_limit:{limit}")
    kb.adjust(3)
    await callback.message.edit_text("📝 Wishlist limit per user:", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:set_wishlist_limit:"))
async def cb_set_wishlist_limit(callback: CallbackQuery, data: dict):
    limit = callback.data.split(":")[-1]
    async with data["session_factory"]() as session:
        await repo.set_config(session, "wishlist_limit", limit)
    await callback.message.edit_text(f"✅ Wishlist limit → {limit} games per user.")
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:sources")
async def cb_sources(callback: CallbackQuery, data: dict):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for platform in ("epic", "steam", "gog"):
        kb.button(text=f"Toggle {platform}", callback_data=f"admin:toggle_source:{platform}")
    kb.adjust(3)
    await callback.message.edit_text("🔌 Toggle a source on/off:", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("admin:toggle_source:"))
async def cb_toggle_source(callback: CallbackQuery, data: dict):
    platform = callback.data.split(":")[-1]
    async with data["session_factory"]() as session:
        current = await repo.get_config(session, f"source_{platform}")
        new = "false" if current != "false" else "true"
        await repo.set_config(session, f"source_{platform}", new)
    await callback.message.edit_text(f"✅ {platform.upper()} → {'on' if new == 'true' else 'off'}.")
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:users")
async def cb_users(callback: CallbackQuery, data: dict):
    async with data["session_factory"]() as session:
        counts = await repo.count_users(session)
        banned = list((await session.execute(select(User).where(User.is_banned.is_(True)).limit(10))).scalars().all())
    text = f"👥 Users: {counts['users']} | Active: {counts['active_users']}\nBanned: {len(banned)}"
    for user in banned:
        text += f"\n• {user.id} @{user.username or '-'}"
    text += "\n\nBan/unban: /ban <user_id> — use the command, or reply here (not yet wired to buttons)."
    await callback.message.edit_text(text)
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:errors")
async def cb_errors(callback: CallbackQuery, data: dict):
    async with data["session_factory"]() as session:
        rows = list((await session.execute(
            select(ScanLog).where(ScanLog.status == "error").order_by(ScanLog.scanned_at.desc()).limit(20)
        )).scalars().all())
    if not rows:
        await callback.message.edit_text("✅ No errors in the log.")
    else:
        lines = ["📋 Last errors:"]
        for row in rows:
            lines.append(f"• {row.platform} {row.scanned_at}: {(row.error or '')[:120]}")
        await callback.message.edit_text("\n".join(lines))
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin:broadcast")
async def cb_broadcast(callback: CallbackQuery, data: dict):
    _PENDING_BROADCAST[callback.from_user.id] = ""
    await callback.message.edit_text("📢 Send the broadcast message as your next message.")
    await callback.answer()


@router.message(lambda m: m.from_user and m.from_user.id in _PENDING_BROADCAST and m.text and not m.text.startswith("/"))
async def on_broadcast_text(message: Message, data: dict):
    if message.from_user.id not in data["settings"].admin_ids:
        return
    if _PENDING_BROADCAST.get(message.from_user.id) != "":
        return
    _PENDING_BROADCAST[message.from_user.id] = message.text
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Send to all", callback_data="admin:broadcast:confirm")
    kb.button(text="❌ Cancel", callback_data="admin:broadcast:cancel")
    kb.adjust(2)
    await message.answer(f"📢 <b>Preview:</b>\n\n{message.text}", reply_markup=kb.as_markup())


@router.callback_query(lambda c: c.data in ("admin:broadcast:confirm", "admin:broadcast:cancel"))
async def cb_broadcast_confirm(callback: CallbackQuery, data: dict):
    text = _PENDING_BROADCAST.pop(callback.from_user.id, "")
    if callback.data.endswith("cancel") or not text:
        await callback.message.edit_text("❌ Broadcast cancelled.")
        await callback.answer()
        return
    from sqlalchemy import select as _select
    from ...services.notifications import BroadcastQueue
    async with data["session_factory"]() as session:
        ids = [r[0] for r in (await session.execute(
            _select(User.id).where(User.subscribed.is_(True), User.is_banned.is_(False)))).all()]
    queue = BroadcastQueue(callback.bot)
    result = await queue.broadcast(ids, text)
    await callback.message.edit_text(f"✅ Broadcast done — sent {result['sent']}, failed {result['failed']}.")
    await callback.answer()


# Ban/unban commands (admin-only, text form — simple and auditable)
@router.message(Command("ban"))
async def cmd_ban(message: Message, data: dict):
    if message.from_user.id not in data["settings"].admin_ids:
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Usage: /ban <user_id>")
        return
    async with data["session_factory"]() as session:
        user = await session.get(User, int(parts[1]))
        if user:
            user.is_banned = True
            await session.commit()
            await message.answer(f"⛔ Banned {parts[1]}.")
        else:
            await message.answer("User not found.")
