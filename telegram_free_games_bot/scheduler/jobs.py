"""APScheduler jobs — staggered scans, expiry checks, digest.

Per-platform intervals are read from admin_config (DB) and can be changed
live from the admin panel; apply_scan_intervals() reschedules without a
restart. Enforced minimums: Epic 5 min, Steam 10, GOG 10.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..config import Settings
from ..database import repositories as repo
from ..services import scanner as scanner_svc
from ..services.itad import ITADClient

logger = logging.getLogger(__name__)


async def _run_scan(session_factory, itad: ITADClient, platform: str, region: str):
    async with session_factory() as session:
        enabled = await repo.get_config(session, f"source_{platform}")
        if enabled.lower() == "false":
            await repo.log_scan(session, platform, "disabled", 0, 0, None, 0)
            return []
        fn = {"epic": scanner_svc.scan_epic, "steam": scanner_svc.scan_steam,
              "gog": scanner_svc.scan_gog}[platform]
        new = await fn(session, itad, region)
        # Always log — a silent 0-new scan is indistinguishable from a
        # scan that never ran (live 2026-12-11: Epic/GOG looked dead in
        # the logs only because they found nothing).
        logger.info("Scan %s: %d new offer(s)", platform, len(new))
        return new


def build_scheduler(settings: Settings, session_factory, itad: ITADClient,
                    on_new_offers=None) -> AsyncIOScheduler:
    """on_new_offers(new_offers) is called (awaited) after each scan that
    found offers — the bot layer wires it to notifications + channel posts."""
    sched = AsyncIOScheduler(timezone="Africa/Cairo")
    region = settings.DEFAULT_REGION

    async def scan_job(platform: str):
        new = await _run_scan(session_factory, itad, platform, region)
        if new and on_new_offers:
            await on_new_offers(new)

    async def expiry_job():
        async with session_factory() as session:
            count = await scanner_svc.expire_offers(session)
            if count:
                logger.info("Expired %d offer(s)", count)

    async def digest_job():
        logger.info("Daily digest job (channel + DM opt-in) — wired by bot layer")

    sched.add_job(scan_job, IntervalTrigger(minutes=settings.EPIC_SCAN_MINUTES),
                  args=["epic"], id="scan_epic", replace_existing=True)
    sched.add_job(scan_job, IntervalTrigger(minutes=settings.STEAM_SCAN_MINUTES),
                  args=["steam"], id="scan_steam", replace_existing=True)
    sched.add_job(scan_job, IntervalTrigger(minutes=settings.GOG_SCAN_MINUTES),
                  args=["gog"], id="scan_gog", replace_existing=True)
    sched.add_job(expiry_job, IntervalTrigger(hours=1), id="expiry_check", replace_existing=True)
    hour, minute = (settings.DIGEST_TIME or "19:00").split(":")
    sched.add_job(digest_job, CronTrigger(hour=int(hour), minute=int(minute)),
                  id="daily_digest", replace_existing=True)
    return sched


async def apply_scan_intervals(sched: AsyncIOScheduler, session_factory) -> dict:
    """Re-read intervals from admin_config and reschedule live. Returns the
    effective minutes per platform."""
    async with session_factory() as session:
        effective = {}
        for platform in ("epic", "steam", "gog"):
            minutes = await repo.get_scan_minutes(session, platform)
            effective[platform] = minutes
            job = sched.get_job(f"scan_{platform}")
            if job is not None:
                job.reschedule(trigger=IntervalTrigger(minutes=minutes))
    logger.info("Scan intervals applied live: %s", effective)
    return effective
