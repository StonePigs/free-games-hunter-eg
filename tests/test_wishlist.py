from telegram_free_games_bot.database.models import WishlistItem
from telegram_free_games_bot.services.wishlist_matcher import match_wishlist, titles_match


def _item(title, pct):
    return WishlistItem(user_id=1, title=title, normalized_title=title.lower(), min_discount_pct=pct)


def test_exact_title_match():
    assert titles_match("Elden Ring", "ELDEN RING")
    assert not titles_match("Elden Ring", "Dark Souls")


def test_free_offer_matches_100_threshold():
    offer = {"title": "Elden Ring", "discount_pct": 100, "free_to_keep": True}
    assert match_wishlist(offer, [_item("Elden Ring", 100)])[0]["alert_kind"] == "free"


def test_90_threshold_gets_discount_alert_not_free():
    offer = {"title": "Elden Ring", "discount_pct": 92, "free_to_keep": False}
    matches = match_wishlist(offer, [_item("Elden Ring", 90)])
    assert len(matches) == 1 and matches[0]["alert_kind"] == "discount"


def test_90_threshold_does_not_fire_below_threshold():
    offer = {"title": "Elden Ring", "discount_pct": 50, "free_to_keep": False}
    assert match_wishlist(offer, [_item("Elden Ring", 90)]) == []


def test_100_threshold_does_not_fire_on_discount():
    offer = {"title": "Elden Ring", "discount_pct": 92, "free_to_keep": False}
    assert match_wishlist(offer, [_item("Elden Ring", 100)]) == []
