"""Channel control — what the bot posts to the public channel, and when.

All of it lives in admin_config (DB), so the admin panel changes it live
with no restart and no redeploy:
  channel_lang           "en" (default) | "ar" — language of channel posts
  channel_instant_posts  "true" | "false" — post each new offer instantly
  channel_digest         "true" | "false" — post the daily digest
  digest_time            "HH:MM" Cairo time, default "19:00"
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..database import repositories as repo


async def get_channel_settings(session: AsyncSession) -> dict:
    lang = (await repo.get_config(session, "channel_lang") or "en").lower()
    if lang not in ("ar", "en"):
        lang = "en"
    instant = (await repo.get_config(session, "channel_instant_posts") or "true").lower() != "false"
    digest = (await repo.get_config(session, "channel_digest") or "true").lower() != "false"
    digest_time = (await repo.get_config(session, "digest_time") or "19:00").strip() or "19:00"
    return {"lang": lang, "instant_posts": instant, "digest": digest,
            "digest_time": digest_time}
