"""Entry point: python -m telegram_free_games_bot.main

Wires everything: DB -> scheduler -> dispatcher -> polling.
On a new verified offer: notify subscribed users (per-platform prefs,
no duplicates), check wishlists, and post to the channel.
"""
from __future__ import annotations

import asyncio
import logging
import os

from aiohttp import web
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from sqlalchemy import select

from .bot.dispatcher import build_dispatcher
from .config import get_settings
from .database import init_db
from .database import repositories as repo
from .database.models import User, UserPref, WishlistItem
from .scheduler.jobs import build_scheduler
from .services.alerts import check_expiry_alerts
from .services.itad import ITADClient
from .services.notifications import BroadcastQueue
from .services.wishlist_matcher import match_wishlist
from .utils.formatting import offer_card_text
from .utils.logging_config import setup_logging

logger = logging.getLogger(__name__)


async def on_new_offers(bot: Bot, sf, settings, new_offers: list[dict]) -> None:
    from .bot.i18n import t
    from .services.channel_settings import get_channel_settings

    queue = BroadcastQueue(bot)
    async with sf() as session:
        channel_cfg = await get_channel_settings(session)
        users = list((await session.execute(
            select(User).where(User.subscribed.is_(True), User.is_banned.is_(False))
        )).scalars().all())
        prefs = {u.id: await session.get(UserPref, u.id) for u in users}
        for cand in new_offers:
            # 1) Channel post (public channel, channel language, if enabled)
            if settings.channel_chat_id and channel_cfg["instant_posts"]:
                text = offer_card_text({**cand, "genres": cand.get("genres") or []},
                                       channel_cfg["lang"])
                try:
                    await bot.send_message(settings.channel_chat_id, text)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Channel post failed: %s", exc)
            # 2) DM notifications (per-platform prefs, no duplicates)
            for user in users:
                pref = prefs.get(user.id)
                if pref and not getattr(pref, f"notify_{cand['platform']}", True):
                    continue
                if await repo.already_notified(session, user.id, cand["id"], "new"):
                    continue
                lang = (pref.language if pref else None) or user.language or "ar"
                msg = offer_card_text({**cand, "genres": cand.get("genres") or []}, lang)
                if await queue.send_one(user.id, msg):
                    await repo.mark_notified(session, user.id, cand["id"], "new")
            # 3) Wishlist matches (any threshold, in each user's language)
            items = list((await session.execute(select(WishlistItem))).scalars().all())
            by_user: dict[int, list] = {}
            for item in items:
                by_user.setdefault(item.user_id, []).append(item)
            for user_id, user_items in by_user.items():
                user = next((u for u in users if u.id == user_id), None)
                lang = ((prefs.get(user_id).language if prefs.get(user_id) else None)
                        or (user.language if user else None) or "ar")
                text = offer_card_text({**cand, "genres": cand.get("genres") or []}, lang)
                for match in match_wishlist(cand, user_items):
                    kind = match["alert_kind"]
                    if kind == "free":
                        label = t("wishlist_alert_free", lang)
                    else:
                        label = t("wishlist_alert_discount", lang,
                                  pct=cand.get("discount_pct"))
                    await queue.send_one(user_id, f"{label}\n\n{text}")


def health_app() -> web.Application:
    """Tiny HTTP health endpoint (GET / and /health -> {"ok": true}).

    The bot itself is polling-only and needs no inbound traffic, but
    free hosts like Render spin a web service down after 15 minutes
    without inbound traffic. Binding $PORT (Render sets it; default
    10000) gives an uptime monitor (e.g. UptimeRobot, free, 5-min
    checks) something to ping, which keeps the service awake. The
    endpoint serves no data and no secrets — only an ok flag.
    """
    async def _health(request: web.Request) -> web.Response:
        return web.json_response({"ok": True, "service": "free-games-hunter"})

    app = web.Application()
    app.router.add_get("/", _health)
    app.router.add_get("/health", _health)
    return app


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL)
    token = settings.require_token()  # clear error if BOT_TOKEN is missing
    # Health endpoint first: Render requires the service to bind $PORT
    # quickly, and the pinger needs it up before polling starts.
    health_runner: web.AppRunner | None = None
    try:
        port = int(os.environ.get("PORT", "10000"))
        health_runner = web.AppRunner(health_app())
        await health_runner.setup()
        await web.TCPSite(health_runner, "0.0.0.0", port).start()
        logger.info("Health endpoint listening on :%d", port)
    except (OSError, ValueError) as exc:
        logger.warning("Health endpoint could not start: %s (polling continues)", exc)
        health_runner = None
    # Use the factory init_db RETURNS. Never `from .database import
    # session_factory` — that name is bound at import time (None) and
    # stays None; the live bot passed None into the dispatcher and the
    # scheduler, so every command and every scan crashed with
    # "TypeError: 'NoneType' object is not callable".
    _, sf = await init_db(settings.DATABASE_URL)
    # aiohttp does not use env proxies by default; in proxied environments
    # (this VM's egress proxy, some VPS setups) a direct TLS attempt to
    # api.telegram.org fails with SSL WRONG_VERSION_NUMBER. Pass the env
    # proxy through when one is set; direct connection otherwise.
    _proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") \
        or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    _session = AiohttpSession(proxy=_proxy) if _proxy else AiohttpSession()
    bot = Bot(token=token, session=_session,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    itad = ITADClient(settings.ITAD_API_KEY)
    dp = build_dispatcher(settings, sf)

    async def _on_new(new_offers):
        await on_new_offers(bot, sf, settings, new_offers)

    async def _on_digest():
        from .services.digest import send_digest
        await send_digest(bot, sf, settings)

    scheduler = build_scheduler(settings, sf, itad, on_new_offers=_on_new,
                                on_digest=_on_digest)
    dp["scheduler"] = scheduler
    # Expiry alerts every hour (24h/6h/1h), wired here so the scheduler
    # module stays free of Telegram imports.
    from apscheduler.triggers.interval import IntervalTrigger
    scheduler.add_job(lambda: check_expiry_alerts(sf, bot), IntervalTrigger(hours=1),
                      id="expiry_alerts", replace_existing=True)
    scheduler.start()
    # Align the digest job with the DB-configured time (the admin panel
    # may have changed it since the last start).
    from .scheduler.jobs import apply_digest_time
    await apply_digest_time(scheduler, sf)
    logger.info("Free Games Hunter started — channel %s", settings.channel_chat_id)
    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        if health_runner is not None:
            await health_runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
