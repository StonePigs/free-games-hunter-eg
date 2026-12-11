from datetime import datetime, timezone

from telegram_free_games_bot.services.dedup import dedup_key
from telegram_free_games_bot.services.normalizer import canonical_genres, normalize_title


def test_dedup_key_stable_and_platform_scoped():
    start = datetime(2026, 12, 10, 16, tzinfo=timezone.utc)
    assert dedup_key("epic", "abc", start) == dedup_key("epic", "abc", start)
    assert dedup_key("epic", "abc", start) != dedup_key("steam", "abc", start)
    assert dedup_key("epic", "abc", start) != dedup_key("epic", "abc", None)


def test_normalize_title_strips_edition_and_case():
    assert normalize_title("ELDEN RING Deluxe Edition") == "elden ring"
    assert normalize_title("  LISA: The First  ") == "lisa the first"


def test_canonical_genres_maps_aliases():
    assert canonical_genres(["Action", "role-playing", "co-op"]) == ["Action", "RPG", "Multiplayer"]
    assert canonical_genres(["unknown-thing"]) == []
