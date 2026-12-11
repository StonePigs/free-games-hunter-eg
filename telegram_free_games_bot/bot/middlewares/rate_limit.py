"""Per-user command cooldowns — polite, not annoying.

/search: 10s, /free and friends: 30s, everything else: 3s.
Pure function check_cooldown() is unit-tested; the middleware wraps it.
"""
from __future__ import annotations

import time

from aiogram import BaseMiddleware
from aiogram.types import Message

COOLDOWNS = {"search": 10, "free": 30, "today": 30, "new": 30, "steam": 30,
             "epic": 30, "gog": 30, "ending": 30, "hurry": 30, "deals": 10}
DEFAULT_COOLDOWN = 3


def check_cooldown(store: dict, user_id: int, command: str, now: float | None = None) -> int:
    """Returns seconds remaining (0 = allowed) and records the call."""
    now = now if now is not None else time.monotonic()
    key = (user_id, command)
    limit = COOLDOWNS.get(command, DEFAULT_COOLDOWN)
    last = store.get(key, 0)
    remaining = int(limit - (now - last))
    if remaining > 0:
        return remaining
    store[key] = now
    return 0


class RateLimitMiddleware(BaseMiddleware):
    def __init__(self):
        self._store: dict = {}

    async def __call__(self, handler, event, data):
        if isinstance(event, Message) and event.text and event.text.startswith("/"):
            cmd = event.text.lstrip("/").split()[0].lower()
            remaining = check_cooldown(self._store, event.from_user.id, cmd)
            if remaining > 0:
                from ..i18n import t
                await event.answer(t("cooldown", data.get("lang", "ar"), seconds=remaining))
                return None
        return await handler(event, data)
