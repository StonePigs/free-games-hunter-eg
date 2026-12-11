"""Steam appdetails batch 400 -> per-appid fallback (live 2026-12-11).

Railway log 21:58:39: the batch appdetails call for
844890,1300710,3896600,4355450 returned 400 after 3 attempts, while
each appid alone returns 200 success=true. One bad batch must not sink
the whole Steam scan.
"""
import httpx
import pytest

from telegram_free_games_bot.services.steam import fetch_steam_appdetails

APPIDS = [844890, 1300710, 3896600, 4355450]


def _handler(request: httpx.Request) -> httpx.Response:
    appids = request.url.params.get("appids", "")
    if "," in appids:
        return httpx.Response(400, json={})
    body = {appids: {"success": True, "data": {
        "type": "game", "name": f"Game {appids}", "is_free": False,
        "price_overview": {"currency": "EGP", "initial": 29999, "final": 0,
                           "discount_percent": 100},
        "header_image": "https://example.com/img.jpg",
        "short_description": "test game",
        "genres": [{"description": "Action"}]}}}
    return httpx.Response(200, json=body)


@pytest.mark.asyncio
async def test_batch_400_falls_back_to_singles():
    client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    try:
        out = await fetch_steam_appdetails(APPIDS, country="EG", client=client)
    finally:
        await client.aclose()
    assert sorted(out) == sorted(APPIDS)
    assert all(v["original_price"] == 299.99 for v in out.values())
    assert all(v["current_price"] == 0.0 for v in out.values())
