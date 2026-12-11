"""Regression test for the live /start crash (Railway, 2026-12-11).

Every handler declared ``data: dict``, which aiogram 3 never injects,
so EVERY command raised ``TypeError: ... missing 1 required positional
argument: 'data'`` and the bot answered nothing (it only kept polling
because aiogram catches handler errors). This test drives real updates
through the real dispatcher with a stubbed Telegram session and
asserts the bot actually answers.
"""
import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from telegram_free_games_bot.bot.dispatcher import build_dispatcher
from telegram_free_games_bot.config import Settings
from telegram_free_games_bot.database import db as dbmod

ADMIN_ID = 6828614606


class StubSession(BaseSession):
    """Pretends to be api.telegram.org: records methods, returns
    plausible payloads so handlers run end to end."""

    def __init__(self):
        super().__init__()
        self.calls: list[str] = []

    async def close(self):
        pass

    async def make_request(self, bot, method, timeout=None):
        name = method.__api_method__
        self.calls.append(name)
        if name == "getChatMember":
            return {"status": "member",
                    "user": {"id": ADMIN_ID, "is_bot": False, "first_name": "T"}}
        if name in ("answerCallbackQuery", "deleteMessage"):
            return True
        # sendMessage / editMessageText / editMessageCaption / sendPhoto ...
        return {"message_id": 1, "date": 1700000000,
                "chat": {"id": ADMIN_ID, "type": "private"}}

    async def stream_content(self, url, timeout=None, chunk_size=65536):
        if False:
            yield b""


def _user(uid=ADMIN_ID):
    return User(id=uid, is_bot=False, first_name="Mostafa",
                username="Mostafa_Adel_01")


def _msg(text, uid=ADMIN_ID):
    return Message(message_id=1, date=1700000000,
                   chat=Chat(id=uid, type="private"),
                   from_user=_user(uid), text=text)


@pytest.fixture(scope="module")
def dp(tmp_path_factory):
    # module-scoped AND sync (this pytest-asyncio version cannot run a
    # module-scoped async fixture): aiogram routers can only attach to
    # ONE dispatcher, so all tests in this file share one (with one
    # throwaway DB)
    import asyncio

    dbmod._engine = None
    dbmod._session_factory = None
    dbmod.engine = None
    dbmod.session_factory = None
    url = f"sqlite+aiosqlite:///{tmp_path_factory.mktemp('db')}/test.db"
    asyncio.run(dbmod.init_db(url))
    cfg = Settings(BOT_TOKEN="123456:TESTTOKEN", ITAD_API_KEY="",
                   ADMIN_IDS=str(ADMIN_ID), CHANNEL_ID="-1005944594414",
                   CHANNEL_USERNAME="@FreeGamesHunterEG")
    # test-only surgery: handler routers are module singletons and
    # aiogram refuses to attach a router twice. Earlier test files may
    # already have built a dispatcher, so detach the routers first.
    from telegram_free_games_bot.bot import handlers as h

    for r in (h.common.router, h.offers.router, h.search.router,
              h.deals.router, h.wishlist.router, h.settings.router,
              h.admin.router, h.callbacks.router):
        parent = r._parent_router
        if parent is not None:
            try:
                parent.sub_routers.remove(r)
            except ValueError:
                pass
            r._parent_router = None
    dispatcher = build_dispatcher(cfg, dbmod.get_session_factory(url))
    dispatcher["scheduler"] = None
    return dispatcher


def _bot(session):
    return Bot(token="123456:TESTTOKEN", session=session)


@pytest.mark.asyncio
async def test_start_help_free_settings_admin_answer(dp):
    session = StubSession()
    bot = _bot(session)
    for i, text in enumerate(("/start", "/help", "/free", "/settings", "/admin")):
        await dp.feed_update(bot, Update(update_id=i + 1, message=_msg(text)))
    sends = [c for c in session.calls if c in ("sendMessage", "sendPhoto")]
    # one answer per command — before the fix every one of these raised
    # TypeError (missing 'data') and produced no answer at all
    assert len(sends) >= 5, session.calls


@pytest.mark.asyncio
async def test_check_join_callback_answers(dp):
    session = StubSession()
    bot = _bot(session)
    cb = CallbackQuery(id="cb1", from_user=_user(), chat_instance="ci",
                       data="check_join", message=_msg("x"))
    await dp.feed_update(bot, Update(update_id=10, callback_query=cb))
    assert ("editMessageText" in session.calls
            or "answerCallbackQuery" in session.calls), session.calls


def test_no_handler_takes_data_param():
    # static backstop: no handler may declare a `data` parameter, because
    # aiogram 3 injects workflow data by name only (settings,
    # session_factory, cache, scheduler)
    import inspect

    from telegram_free_games_bot.bot import handlers as h

    for module in (h.common, h.offers, h.search, h.deals, h.wishlist,
                   h.settings, h.callbacks, h.admin):
        for name, fn in vars(module).items():
            if inspect.iscoroutinefunction(fn):
                assert "data" not in inspect.signature(fn).parameters, \
                    f"{module.__name__}.{name} still takes 'data'"
