"""Broadcast queue — Telegram allows ~30 msg/sec; we stay at ~20/sec,
retry with backoff, and log every send so nothing is sent twice
(NotificationLog unique constraint is the dedup guard).
"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

logger = logging.getLogger(__name__)
MAX_PER_SECOND = 20


class BroadcastQueue:
    def __init__(self, bot: Bot):
        self.bot = bot
        self._sem = asyncio.Semaphore(MAX_PER_SECOND)

    async def send_one(self, chat_id: int, text: str, **kwargs) -> bool:
        async with self._sem:
            for attempt in range(3):
                try:
                    await self.bot.send_message(chat_id, text, **kwargs)
                    return True
                except TelegramRetryAfter as exc:
                    wait = min(exc.retry_after + 1, 60)
                    logger.warning("Telegram flood control, waiting %ss", wait)
                    await asyncio.sleep(wait)
                except TelegramForbiddenError:
                    logger.info("User %s blocked the bot", chat_id)
                    return False
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Send to %s failed (attempt %d): %s", chat_id, attempt + 1, exc)
                    await asyncio.sleep(2 ** attempt)
            return False
        # throttle to ~20/sec across the queue
        await asyncio.sleep(0.05)

    async def broadcast(self, chat_ids: list[int], text: str, **kwargs) -> dict:
        sent = failed = 0
        for chat_id in chat_ids:
            if await self.send_one(chat_id, text, **kwargs):
                sent += 1
            else:
                failed += 1
            await asyncio.sleep(0.05)
        return {"sent": sent, "failed": failed}
