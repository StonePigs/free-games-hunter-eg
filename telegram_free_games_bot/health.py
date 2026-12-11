"""Health check — no token needed.

Usage:  python -m telegram_free_games_bot.health
Prints: config sanity (token present? ITAD key present?), DB reachability,
per-source last scan status + error count. Exit code 0 = healthy enough
to start, 1 = misconfigured (missing token is reported, not fatal here —
the bot itself refuses to poll without it).
"""
from __future__ import annotations

import asyncio
import sys

from .config import get_settings
from .database import init_db
from .database import repositories as repo
from .database.db import get_session_factory


async def _check() -> int:
    settings = get_settings()
    print(f"bot_token: {'set' if settings.BOT_TOKEN else 'MISSING (bot will not start)'}")
    print(f"itad_key: {'set' if settings.ITAD_API_KEY else 'MISSING (Steam history disabled)'}")
    print(f"channel: {settings.channel_chat_id}")
    print(f"database: {settings.DATABASE_URL}")
    await init_db(settings.DATABASE_URL)
    session_factory = get_session_factory(settings.DATABASE_URL)
    async with session_factory() as session:
        counts = await repo.count_users(session)
        print(f"users={counts['users']} active_users={counts['active_users']} "
              f"offers={counts['offers']} active_offers={counts['active_offers']}")
        for platform in ("epic", "steam", "gog"):
            last = await repo.last_scan(session, platform)
            if last is None:
                print(f"{platform}: never scanned")
            else:
                print(f"{platform}: {last.status} at {last.scanned_at} "
                      f"(found={last.found} new={last.new_offers} err={last.error or '-'})")
    return 0 if settings.BOT_TOKEN else 1


def main() -> None:
    sys.exit(asyncio.run(_check()))


if __name__ == "__main__":
    main()
