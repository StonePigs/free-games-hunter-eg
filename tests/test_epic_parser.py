"""Epic parser tests against the TEST FIXTURE (not a real offer)."""
import json
import os

from telegram_free_games_bot.services.epic import parse_epic_free_games

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "epic_sample.json")


def _load():
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


def test_only_real_free_game_is_verified():
    offers = parse_epic_free_games(_load())
    by_id = {o["external_id"]: o for o in offers}
    assert by_id["epic-real-free"]["free_to_keep"] is True
    assert by_id["epic-real-free"]["original_price"] == 29.99
    assert by_id["epic-real-free"]["discount_pct"] == 100
    assert by_id["epic-skull-trap"]["free_to_keep"] is False
    assert by_id["epic-lisa"]["free_to_keep"] is False
    assert by_id["epic-lisa"]["is_deal"] is True


def test_mystery_placeholder_excluded():
    offers = parse_epic_free_games(_load())
    assert not any(o["external_id"] == "epic-mystery" for o in offers)


def test_store_url_built_from_slug():
    offers = parse_epic_free_games(_load())
    real = next(o for o in offers if o["external_id"] == "epic-real-free")
    assert real["store_url"] == "https://store.epicgames.com/en-US/p/test-free-game"


def test_empty_data_returns_empty():
    assert parse_epic_free_games({}) == []
    assert parse_epic_free_games({"data": {}}) == []
