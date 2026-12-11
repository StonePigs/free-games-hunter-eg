"""Daily digest — ordered soonest-first, in the channel language,
and reschedulable live from the admin panel (no restart)."""
import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.database.db import Base
from telegram_free_games_bot.scheduler.jobs import apply_digest_time
from telegram_free_games_bot.services.digest import build_digest_text


@pytest.fixture
async def session_factory():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()
    os.unlink(path)


def _offer(title, hours_left):
    return SimpleNamespace(
        title=title, platform="epic", store_url=f"https://example.com/{title}",
        ends_at=datetime.now(timezone.utc) + timedelta(hours=hours_left))


def test_digest_orders_soonest_first_and_uses_channel_language():
    offers = [_offer("Slow Game", 72), _offer("Urgent Game", 5), _offer("Mid Game", 30)]
    text = build_digest_text(offers, "en")
    assert text.index("Urgent Game") < text.index("Mid Game") < text.index("Slow Game")
    assert "Today's free games digest" in text
    assert "https://example.com/Urgent Game" in text


def test_digest_arabic_when_channel_is_arabic():
    text = build_digest_text([_offer("لعبة", 10)], "ar")
    assert "ملخص عروض اليوم" in text


@pytest.mark.asyncio
async def test_apply_digest_time_reschedules_live(session_factory):
    from telegram_free_games_bot.database import repositories as repo
    sched = AsyncIOScheduler(timezone="Africa/Cairo")
    sched.add_job(lambda: None, CronTrigger(hour=19, minute=0), id="daily_digest")
    sched.start()
    try:
        async with session_factory() as session:
            await repo.set_config(session, "digest_time", "21:30")
        effective = await apply_digest_time(sched, session_factory)
        assert effective == "21:30"
        job = sched.get_job("daily_digest")
        fields = {f.name: str(f) for f in job.trigger.fields}
        assert fields["hour"] == "21" and fields["minute"] == "30"
    finally:
        sched.shutdown(wait=False)
