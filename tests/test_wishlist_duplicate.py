"""Duplicate wishlist add must answer gracefully, not crash.

Live 2026-12-11: the owner added "Red Dead Redemption 2" twice and
the second threshold tap raised sqlalchemy.exc.IntegrityError
(UniqueViolationError on uq_wishlist_user_title) — cb_threshold had no
duplicate check and no IntegrityError handling, so the bot answered
nothing. v1.1.1 answers "already in your wishlist".
"""
import os
import tempfile
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from telegram_free_games_bot.bot.handlers.wishlist import cb_threshold, cmd_wishlist
from telegram_free_games_bot.config import Settings
from telegram_free_games_bot.database.db import Base

ADMIN_ID = 6828614606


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


class FakeMsg:
    def __init__(self, text, uid=ADMIN_ID):
        self.text = text
        self.from_user = SimpleNamespace(id=uid, language_code="ar",
                                         username="x", first_name="T")
        self.sent: list[str] = []

    async def answer(self, text, reply_markup=None):
        self.sent.append(text)


class FakeCbMsg:
    def __init__(self):
        self.edits: list[str] = []

    async def edit_text(self, text, reply_markup=None):
        self.edits.append(text)


class FakeCb:
    def __init__(self, data, uid, msg):
        self.data = data
        self.from_user = SimpleNamespace(id=uid, language_code="ar")
        self.message = msg
        self.answered: list[str] = []

    async def answer(self, text=""):
        self.answered.append(text)


@pytest.mark.asyncio
async def test_duplicate_wishlist_add_answers_gracefully(session_factory):
    cfg = Settings(BOT_TOKEN="123456:TESTTOKEN", ITAD_API_KEY="",
                   ADMIN_IDS=str(ADMIN_ID), CHANNEL_ID="-1005944594414",
                   CHANNEL_USERNAME="@FreeGamesHunterEG")
    # first add: prompt + confirm
    msg1 = FakeMsg("/wishlist add Red Dead Redemption 2")
    await cmd_wishlist(msg1, session_factory, cfg)
    assert msg1.sent
    cbmsg1 = FakeCbMsg()
    await cb_threshold(FakeCb("wish:threshold:100", ADMIN_ID, cbmsg1),
                       session_factory)
    assert cbmsg1.edits and "اتضافت" in cbmsg1.edits[-1], cbmsg1.edits
    # second add of the same title: must answer "already there",
    # not raise IntegrityError
    msg2 = FakeMsg("/wishlist add Red Dead Redemption 2")
    await cmd_wishlist(msg2, session_factory, cfg)
    cbmsg2 = FakeCbMsg()
    await cb_threshold(FakeCb("wish:threshold:100", ADMIN_ID, cbmsg2),
                       session_factory)
    assert cbmsg2.edits and "موجودة" in cbmsg2.edits[-1], cbmsg2.edits
