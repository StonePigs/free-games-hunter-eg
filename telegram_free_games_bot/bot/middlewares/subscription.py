"""Forced channel subscription middleware.

Free without joining: /start, /help, /language (+ the join-check callback).
Everything of value requires membership. Admins are exempt.
TEASER: if enabled, one /free is allowed before joining (off by default).
"""
from __future__ import annotations

from aiogram import BaseMiddleware
from aiogram.types import Message

FREE_COMMANDS = {"start", "help", "language"}


def should_require_subscription(command: str | None, *, is_member: bool,
                                is_admin: bool, teaser_enabled: bool = False,
                                teaser_used: bool = False) -> bool:
    """Pure, unit-testable gate logic. Returns True if the user must join."""
    if is_admin or is_member:
        return False
    if not command:
        return True
    cmd = command.lstrip("/").split()[0].lower()
    if cmd in FREE_COMMANDS:
        return False
    if teaser_enabled and cmd == "free" and not teaser_used:
        return False
    return True


class SubscriptionMiddleware(BaseMiddleware):
    def __init__(self, channel_id: str, admin_ids: set[int], teaser_enabled: bool = False):
        self.channel_id = channel_id
        self.admin_ids = admin_ids
        self.teaser_enabled = teaser_enabled

    async def _is_member(self, bot, user_id: int) -> bool:
        if not self.channel_id:
            return True  # no channel configured → gate is open (setup phase)
        try:
            member = await bot.get_chat_member(self.channel_id, user_id)
            return member.status in ("member", "administrator", "creator")
        except Exception:
            return False

    async def __call__(self, handler, event, data):
        if not isinstance(event, Message) or not event.from_user:
            return await handler(event, data)
        user_id = event.from_user.id
        command = (event.text or "").split()[0] if event.text and event.text.startswith("/") else None
        is_admin = user_id in self.admin_ids
        is_member = await self._is_member(event.bot, user_id)
        session_factory = data.get("session_factory")
        teaser_used = False
        if session_factory is not None:
            async with session_factory() as session:
                from ...database.models import User
                user = await session.get(User, user_id)
                teaser_used = bool(user and user.teaser_used)
        if should_require_subscription(command, is_member=is_member, is_admin=is_admin,
                                       teaser_enabled=self.teaser_enabled, teaser_used=teaser_used):
            from ..i18n import t
            from ..keyboards.common import join_keyboard
            lang = data.get("lang", "ar")
            await event.answer(
                t("join_required", lang, channel=self.channel_id or "@FreeGamesHunterEG"),
                reply_markup=join_keyboard(self.channel_id or "@FreeGamesHunterEG", lang),
            )
            return None
        return await handler(event, data)
