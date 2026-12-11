"""ITAD v2.11.0 contract tests — shapes taken from the official docs
(docs.isthereanydeal.com) and the OpenAPI spec, not from live data.

Regression: the first ITAD client guessed several endpoints wrong
(GET instead of POST, bare-list instead of {list: [...]}, ``price.old``
instead of ``deal.regular.amount``, ``data["id"]`` instead of
``data["game"]["id"]``), so Steam discovery could never match a real row.
"""
import json

import httpx
import pytest

from telegram_free_games_bot.services.itad import ITADClient
from telegram_free_games_bot.services.steam import (
    itad_deal_to_candidate,
    itad_giveaway_game_to_candidate,
)

ITAD_ID = "018d937f-012f-73b8-ab2c-898516969e6a"

# Docs-shaped /deals/v2 row (Steam 61, 100% off)
DEAL_ROW = {
    "id": ITAD_ID, "slug": "test-free-game", "title": "Test Free Game", "type": "game",
    "deal": {
        "shop": {"id": 61, "name": "Steam"},
        "price": {"amount": 0, "amountInt": 0, "currency": "EGP"},
        "regular": {"amount": 299.99, "amountInt": 29999, "currency": "EGP"},
        "cut": 100, "timestamp": "2026-12-11T10:00:00+02:00",
        "expiry": "2026-12-18T10:00:00+02:00",
    },
}

# Docs-shaped /giveaways/v1 row (GOG 35)
GIVEAWAY_ROW = {
    "id": 16541, "title": "Test Game - Free on GOG",
    "shop": {"id": 35, "name": "GOG"},
    "publish": "2026-12-10T19:00:00+02:00", "expiry": "2026-12-13T15:00:00+02:00",
    "games": [{"id": ITAD_ID, "slug": "test-game", "title": "Test Game", "type": "game"}],
}


def make_client(handler):
    return ITADClient("test-key", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


@pytest.mark.asyncio
async def test_deals_posts_cut_filter_and_unwraps_list():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"nextOffset": 1, "hasMore": False, "list": [DEAL_ROW]})

    itad = make_client(handler)
    rows = await itad.deals(country="EG", limit=100, shops=[61], cut_min=100)
    assert seen["method"] == "POST"
    assert "/deals/v2" in seen["url"]
    assert seen["body"]["filter"] == {"cut": {"min": 100, "max": 100}}
    assert seen["body"]["shops"] == [61]
    assert rows == [DEAL_ROW]


@pytest.mark.asyncio
async def test_prices_posts_uuid_list_body():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["body"] = json.loads(request.content)
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[{"id": ITAD_ID, "deals": []}])

    itad = make_client(handler)
    out = await itad.prices([ITAD_ID], country="EG", shops=[61])
    assert seen["method"] == "POST"
    assert seen["body"] == [ITAD_ID]
    assert "currency" not in seen["url"]
    assert out[0]["id"] == ITAD_ID


@pytest.mark.asyncio
async def test_lookup_by_steam_appid_parses_found_game():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["appid"] == "220"
        return httpx.Response(200, json={"found": True, "game": {"id": ITAD_ID, "title": "Half-Life 2"}})

    itad = make_client(handler)
    assert await itad.lookup_by_steam_appid(220) == ITAD_ID


@pytest.mark.asyncio
async def test_lookup_by_steam_appid_not_found():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"found": False})

    itad = make_client(handler)
    assert await itad.lookup_by_steam_appid(999999) is None


@pytest.mark.asyncio
async def test_history_max_regular_uses_regular_amounts_and_shops_param():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[
            {"timestamp": "2026-11-01T00:00:00+01:00", "shop": {"id": 61, "name": "Steam"},
             "deal": {"price": {"amount": 0}, "regular": {"amount": 299.99}, "cut": 100}},
            {"timestamp": "2026-10-01T00:00:00+01:00", "shop": {"id": 61, "name": "Steam"},
             "deal": {"price": {"amount": 149.99}, "regular": {"amount": 299.99}, "cut": 50}},
        ])

    itad = make_client(handler)
    assert await itad.history_max_regular(ITAD_ID, shop_id=61, country="EG") == 299.99
    assert "shops=61" in seen["url"]
    assert "since=" in seen["url"]  # full history, not the 3-month default


@pytest.mark.asyncio
async def test_giveaways_returns_bare_list():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith("https://api.isthereanydeal.com/giveaways/v1")
        return httpx.Response(200, json=[GIVEAWAY_ROW])

    itad = make_client(handler)
    assert await itad.giveaways(limit=50) == [GIVEAWAY_ROW]


def test_steam_deal_parser_docs_shape():
    cand = itad_deal_to_candidate(DEAL_ROW, country="EG")
    assert cand is not None
    assert cand["platform"] == "steam"
    assert cand["itad_id"] == ITAD_ID
    assert cand["original_price"] == 299.99
    assert cand["current_price"] == 0
    assert cand["discount_pct"] == 100
    assert cand["verified"] is True
    assert cand["ends_at"] is not None and cand["ends_at"].day == 18
    assert cand["starts_at"] is not None and cand["starts_at"].day == 11
    assert cand["kind"] == "game"


def test_steam_deal_parser_rejects_non_steam_and_dlc_marked():
    gog_row = {**DEAL_ROW, "deal": {**DEAL_ROW["deal"], "shop": {"id": 35, "name": "GOG"}}}
    assert itad_deal_to_candidate(gog_row, country="EG") is None
    dlc_row = {**DEAL_ROW, "type": "dlc", "title": "Test DLC"}
    cand = itad_deal_to_candidate(dlc_row, country="EG")
    assert cand is not None and cand["kind"] == "dlc"


def test_giveaway_parser_gog_and_unknown_shop():
    game = GIVEAWAY_ROW["games"][0]
    cand = itad_giveaway_game_to_candidate(GIVEAWAY_ROW, game, country="EG")
    assert cand is not None
    assert cand["platform"] == "gog"
    assert cand["verified"] is False  # needs prices/history first
    assert cand["ends_at"] is not None and cand["ends_at"].day == 13
    unknown = {**GIVEAWAY_ROW, "shop": {"id": 999, "name": "Some Shop"}}
    assert itad_giveaway_game_to_candidate(unknown, game, country="EG") is None
