"""Regression test: build_dispatcher must not crash.

Covers the 2026-12-11 live-start bug where the ``settings`` handler module
was shadowed by the ``settings: Settings`` parameter, so
``dp.include_router(settings.router)`` raised
``AttributeError: 'Settings' object has no attribute 'router'`` and the
bot never started polling.
"""
from telegram_free_games_bot.bot.dispatcher import build_dispatcher
from telegram_free_games_bot.config import Settings


def test_build_dispatcher_includes_settings_router():
    cfg = Settings(BOT_TOKEN="test-token", ADMIN_IDS="6828614606",
                   CHANNEL_ID="-1005944594414")
    dp = build_dispatcher(cfg, session_factory=lambda: None)
    # All routers registered, including the settings handler router.
    assert len(dp.sub_routers) >= 8
    assert dp["settings"] is cfg
    assert dp["lang"] == "ar"
