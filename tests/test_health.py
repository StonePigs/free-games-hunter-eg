"""Health endpoint: GET / and /health return {"ok": true}.

This is what keeps the bot alive on Render's free tier: an uptime
monitor pings it, and Render counts that as inbound traffic.
The endpoint must serve no data and no secrets.
"""
import pytest
from aiohttp import ClientSession, web

from telegram_free_games_bot.main import health_app


@pytest.mark.asyncio
async def test_health_endpoint():
    runner = web.AppRunner(health_app())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        # aiohttp client (not httpx): the test env's NO_PROXY contains
        # bracketed IPv6 entries that break httpx's env-proxy parsing
        # (same trap as services/http.py make_client).
        async with ClientSession() as client:
            for path in ("/", "/health"):
                async with client.get(f"http://127.0.0.1:{port}{path}") as resp:
                    assert resp.status == 200
                    assert await resp.json() == {"ok": True, "service": "free-games-hunter"}
            async with client.get(f"http://127.0.0.1:{port}/nope") as resp:
                assert resp.status == 404
    finally:
        await runner.cleanup()


def test_normalize_postgres_url():
    from telegram_free_games_bot.database.db import normalize_url

    # sslmode is a libpq param asyncpg rejects: it becomes ssl=require
    assert normalize_url(
        "postgresql://u:p@ep-x-pooler.aws.neon.tech/db?sslmode=require"
    ) == "postgresql+asyncpg://u:p@ep-x-pooler.aws.neon.tech/db?ssl=require"
    assert normalize_url("postgres://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert normalize_url("postgresql+asyncpg://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert normalize_url("sqlite+aiosqlite:///data/bot.db") == "sqlite+aiosqlite:///data/bot.db"


def test_normalize_postgres_url_libpq_params():
    from telegram_free_games_bot.database.db import normalize_url

    # canonical Neon pooled string: sslmode + channel_binding are libpq
    # params asyncpg rejects — translate to asyncpg's ssl=require
    assert normalize_url(
        "postgresql://u:p@ep-x-pooler.aws.neon.tech/db?sslmode=require&channel_binding=require"
    ) == "postgresql+asyncpg://u:p@ep-x-pooler.aws.neon.tech/db?ssl=require"
    # sslmode=disable -> no ssl param at all
    assert normalize_url("postgresql://u:p@h/db?sslmode=disable") == "postgresql+asyncpg://u:p@h/db"
    # already-correct asyncpg form passes through untouched
    assert normalize_url("postgresql+asyncpg://u:p@h/db?ssl=require") == "postgresql+asyncpg://u:p@h/db?ssl=require"
