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
        self.texts: list[str] = []
        self.edits: list[str] = []
        self.markups: list = []  # reply_markup of every send/edit call

    async def close(self):
        pass

    async def make_request(self, bot, method, timeout=None):
        name = method.__api_method__
        self.calls.append(name)
        if name == "sendMessage":
            self.texts.append(getattr(method, "text", "") or "")
        if name in ("editMessageText", "editMessageCaption"):
            self.edits.append(getattr(method, "text", "") or getattr(method, "caption", "") or "")
        if name in ("sendMessage", "editMessageText", "editMessageCaption", "sendPhoto"):
            self.markups.append(getattr(method, "reply_markup", None))
        if name == "getChatMember":
            # a raw dict comes back unparsed (member.status then raises
            # AttributeError and the subscription gate treats everyone as
            # a non-member); return a real ChatMember object instead
            from aiogram.types import ChatMemberMember
            uid = getattr(method, "user_id", ADMIN_ID)
            return ChatMemberMember(
                status="member",
                user={"id": uid, "is_bot": False, "first_name": "T"})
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


BOT_ID = 9267141911


def _bot_user():
    return User(id=BOT_ID, is_bot=True, first_name="FreeGamesHunterEG_bot",
                username="FreeGamesHunterEG_bot")


def _bot_msg(text="x"):
    """A message as it really arrives inside a CallbackQuery: sent BY
    the bot, so from_user is the bot. Tests that build callbacks with
    _msg() (from_user = the tapping user) mask the bug where a view
    reads the user/language off the message and renders for the bot."""
    return Message(message_id=1, date=1700000000,
                   chat=Chat(id=ADMIN_ID, type="private"),
                   from_user=_bot_user(), text=text)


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
async def test_every_command_answers(dp):
    # Every command driven through the real dispatcher must answer.
    # v1.0.1 fixed the `data: dict` signatures but left bare `data`
    # references in /subscribe /unsubscribe /status — those raised
    # NameError live while the five commands tested here passed.
    session = StubSession()
    bot = _bot(session)
    commands = ("/start", "/help", "/free", "/steam", "/ending", "/hurry",
                "/history", "/search", "/language", "/region", "/mysavings",
                "/wishlist", "/deals", "/settings", "/subscribe",
                "/unsubscribe", "/status", "/admin")
    for i, text in enumerate(commands):
        await dp.feed_update(bot, Update(update_id=i + 1, message=_msg(text)))
    sends = [c for c in session.calls if c in ("sendMessage", "sendPhoto")]
    # one answer per command — a handler that raises produces no answer
    assert len(sends) >= len(commands), session.calls


@pytest.mark.asyncio
async def test_check_join_callback_answers(dp):
    session = StubSession()
    bot = _bot(session)
    cb = CallbackQuery(id="cb1", from_user=_user(), chat_instance="ci",
                       data="check_join", message=_msg("x"))
    await dp.feed_update(bot, Update(update_id=10, callback_query=cb))
    assert ("editMessageText" in session.calls
            or "answerCallbackQuery" in session.calls), session.calls


@pytest.mark.asyncio
async def test_menu_buttons_render_real_views(dp):
    # v1.1.0: menu buttons must render their view, not reply
    # "Use the command: /free". v1.2.0: every menu view edits the SAME
    # message in place — settings/free/main all edit, none sends new.
    session = StubSession()
    bot = _bot(session)
    for cb_id, data, update_id in (
            ("cb-menu-1", "menu:settings", 20),
            ("cb-menu-2", "menu:free", 21)):
        cb = CallbackQuery(id=cb_id, from_user=_user(), chat_instance="ci",
                           data=data, message=_bot_msg())
        await dp.feed_update(bot, Update(update_id=update_id, callback_query=cb))
    assert "editMessageText" in session.calls, session.calls
    assert session.calls.count("sendMessage") == 0, session.calls
    cb = CallbackQuery(id="cb-menu-3", from_user=_user(), chat_instance="ci",
                       data="menu:main", message=_bot_msg())
    await dp.feed_update(bot, Update(update_id=22, callback_query=cb))
    assert "editMessageText" in session.calls, session.calls


@pytest.mark.asyncio
async def test_menu_settings_language_returns_to_settings(dp):
    # v1.2.0: settings -> language -> pick English -> back to the
    # SETTINGS view, all in the same message, in the new language.
    session = StubSession()
    bot = _bot(session)
    _clear_cooldowns(dp)
    for cb_id, data, update_id in (
            ("cb-nav-1", "menu:settings", 60),
            ("cb-nav-2", "menu:language", 61),
            ("cb-nav-3", "lang:en", 62)):
        cb = CallbackQuery(id=cb_id, from_user=_user(), chat_instance="ci",
                           data=data, message=_bot_msg())
        await dp.feed_update(bot, Update(update_id=update_id, callback_query=cb))
    assert session.calls.count("sendMessage") == 0, session.calls
    assert len(session.edits) >= 3, session.edits
    # the last edit is the settings view, now in English
    assert "Settings" in session.edits[-1], session.edits
    assert "Steam" in session.edits[-1], session.edits


@pytest.mark.asyncio
async def test_menu_search_pending_flow(dp):
    # 🔍 button asks for a name; the next text message IS the query.
    session = StubSession()
    bot = _bot(session)
    cb = CallbackQuery(id="cb-search-1", from_user=_user(), chat_instance="ci",
                       data="menu:search", message=_bot_msg())
    await dp.feed_update(bot, Update(update_id=30, callback_query=cb))
    sends_before = session.calls.count("sendMessage")
    await dp.feed_update(bot, Update(update_id=31, message=_msg("elden ring")))
    # the plain text was consumed as a search (ITAD disabled in this
    # fixture, so it answers "no results") — not ignored
    assert session.calls.count("sendMessage") > sends_before, session.calls


def _clear_cooldowns(dp):
    # the rate-limit middleware is per-dispatcher and its store survives
    # across tests in this module (shared dp fixture) — clear it so a
    # re-sent command is not answered with a cooldown instead. In
    # aiogram 3 the middlewares live in observer.middleware._middlewares.
    for obs in (dp.message, dp.callback_query):
        mgr = getattr(obs, "middleware", None)
        middlewares = getattr(mgr, "_middlewares", []) or []
        for m in middlewares:
            store = getattr(m, "_store", None)
            if isinstance(store, dict):
                store.clear()


@pytest.mark.asyncio
async def test_status_and_help_hide_admin_commands(dp):
    # v1.1.1: /status used to leak user/offer counts and scan internals
    # to ANY user, and /help advertised it. Both must be admin-only now.
    session = StubSession()
    bot = _bot(session)
    _clear_cooldowns(dp)
    await dp.feed_update(bot, Update(update_id=40, message=_msg("/status", uid=999)))
    assert any("⛔" in t for t in session.texts), session.texts
    assert not any("Users:" in t for t in session.texts), session.texts
    await dp.feed_update(bot, Update(update_id=41, message=_msg("/help", uid=999)))
    helps = [t for t in session.texts if "الأوامر" in t or "Commands" in t]
    assert helps and "/status" not in helps[-1] and "/admin" not in helps[-1], session.texts
    _clear_cooldowns(dp)
    await dp.feed_update(bot, Update(update_id=42, message=_msg("/help")))
    helps = [t for t in session.texts if "الأوامر" in t or "Commands" in t]
    assert "/status" in helps[-1] and "/admin" in helps[-1], session.texts


def test_no_handler_uses_data_name():
    # static backstop: the name `data` must not appear anywhere in handler
    # sources — aiogram 3 injects workflow data by name only (settings,
    # session_factory, cache, scheduler). v1.0.1 removed the `data: dict`
    # parameters but left bare `_ensure_user(message, data)` calls in
    # /subscribe /unsubscribe /status, which crashed live with NameError
    # while the tested commands passed. `.data` attribute access
    # (callback.data) is legitimate and excluded.
    import pathlib
    import re

    bare_data = re.compile(r"(?<![\w.])data(?![\w])")
    handlers_dir = pathlib.Path(__file__).parent.parent / \
        "telegram_free_games_bot" / "bot" / "handlers"
    for path in sorted(handlers_dir.glob("*.py")):
        hits = [m for m in bare_data.finditer(path.read_text())]
        assert not hits, f"{path.name} still uses bare 'data'"


async def _seed_user_en_with_claim(dp):
    """Admin user: saved language English + one USD claim (a $24.29
    Steam DLC, like the live World of Warships case). Idempotent — the
    module shares one DB, so both tests that need it call this."""
    from sqlalchemy import select
    from telegram_free_games_bot.database import repositories as repo
    from telegram_free_games_bot.database.models import Offer
    from telegram_free_games_bot.services.savings import claim_offer, is_claimed
    sf = dp["session_factory"]
    async with sf() as session:
        dlc = (await session.execute(
            select(Offer).where(Offer.platform == "steam",
                                Offer.external_id == "2440150"))).scalars().first()
        if dlc is None:
            game = await repo.get_or_create_game(session, "World of Warships", "world of warships")
            session.add(Offer(game_id=game.id, platform="steam", external_id="552990",
                              title="World of Warships", original_price=0.0, current_price=0.0,
                              currency="USD", discount_pct=0,
                              store_url="https://store.steampowered.com/app/552990/World_of_Warships/",
                              status="active", kind="game"))
            game2 = await repo.get_or_create_game(
                session, "World of Warships — Starter Pack: Ishizuchi",
                "world of warships starter pack ishizuchi")
            dlc = Offer(game_id=game2.id, platform="steam", external_id="2440150",
                        title="World of Warships — Starter Pack: Ishizuchi",
                        original_price=24.29, current_price=0.0, currency="USD",
                        discount_pct=100, store_url="https://store.steampowered.com/app/2440150/",
                        status="active", kind="dlc")
            session.add(dlc)
            await session.commit()
        user = await repo.upsert_user(session, ADMIN_ID, "Mostafa_Adel_01", "Mostafa", "en")
        user.language = "en"
        await session.commit()
        if not await is_claimed(session, ADMIN_ID, dlc.id):
            await claim_offer(session, ADMIN_ID, dlc.id, 24.29, "USD")
        base = (await session.execute(
            select(Offer).where(Offer.platform == "steam",
                                Offer.external_id == "552990"))).scalars().first()
        return dlc.id, base.id


@pytest.mark.asyncio
async def test_menu_views_use_tapping_user_not_bot(dp):
    """v1.2.1 regression: the user picked English and claimed a game,
    but every menu view stayed Arabic and /mysavings showed 0 — because
    the views read user/language off callback.message.from_user, which
    is the BOT. With bot-sender callback messages, savings must show
    HIS claim (1 game, 24.29 USD) in English, and settings must be in
    English with his real toggles."""
    dlc_id, _base_id = await _seed_user_en_with_claim(dp)
    session = StubSession()
    bot = _bot(session)
    _clear_cooldowns(dp)
    for cb_id, data, update_id in (
            ("cb-u-1", "menu:savings", 70),
            ("cb-u-2", "menu:settings", 71),
            ("cb-u-3", "menu:language", 72)):
        cb = CallbackQuery(id=cb_id, from_user=_user(), chat_instance="ci",
                           data=data, message=_bot_msg())
        await dp.feed_update(bot, Update(update_id=update_id, callback_query=cb))
    assert session.calls.count("sendMessage") == 0, session.calls
    savings, settings_v, lang_v = session.edits[-3], session.edits[-2], session.edits[-1]
    assert "How much did you save?" in savings, savings
    assert "Games claimed: <b>1</b>" in savings, savings
    assert "24.29" in savings and "USD" in savings, savings
    assert "Settings" in settings_v and "Steam" in settings_v, settings_v
    assert "Choose language" in lang_v, lang_v


@pytest.mark.asyncio
async def test_details_dlc_shows_base_game_link(dp):
    """v1.2.1: a DLC's Details must name the base game and link it —
    the known free-offer URL when the base game is free too, so both
    links are one tap away. The old card had two buttons to the same URL."""
    dlc_id, base_id = await _seed_user_en_with_claim(dp)
    session = StubSession()
    bot = _bot(session)
    cb = CallbackQuery(id="cb-d-1", from_user=_user(), chat_instance="ci",
                       data=f"details:{dlc_id}", message=_bot_msg())
    await dp.feed_update(bot, Update(update_id=80, callback_query=cb))
    assert session.edits, session.calls
    text = session.edits[-1]
    assert "World of Warships" in text, text
    assert "DLC" in text, text
    # the details keyboard carries BOTH links: the DLC's own "Get it
    # free" URL and the base game's KNOWN free-offer URL (not a search
    # page) — the old card had two buttons to the same URL
    urls = [b.url for m in session.markups if m for row in m.inline_keyboard
            for b in row if getattr(b, "url", None)]
    assert any("552990" in u for u in urls), urls
    assert any("2440150" in u for u in urls), urls
    assert len(set(urls)) >= 2, urls


@pytest.mark.asyncio
async def test_menu_help_shows_commands(dp):
    session = StubSession()
    bot = _bot(session)
    cb = CallbackQuery(id="cb-h-1", from_user=_user(), chat_instance="ci",
                       data="menu:help", message=_bot_msg())
    await dp.feed_update(bot, Update(update_id=90, callback_query=cb))
    assert session.edits, session.calls
    assert "/free" in session.edits[-1], session.edits
    assert "Commands" in session.edits[-1] or "الأوامر" in session.edits[-1], session.edits
