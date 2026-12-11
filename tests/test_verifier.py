"""Verifier tests — including the Phase 0 traps."""
from telegram_free_games_bot.services.verifier import verify_free_offer


def test_valid_free_offer():
    r = verify_free_offer(title="Some Game", original_price=29.99, current_price=0, discount_pct=100)
    assert r.ok and r.reason == "ok"


def test_skull_and_bones_trap_original_zero_rejected():
    # Phase 0: Skull and Bones Deluxe Edition, original price 0 in the feed.
    r = verify_free_offer(title="Skull and Bones Deluxe Edition", original_price=0, current_price=0, discount_pct=100)
    assert not r.ok and r.reason == "original_price_not_positive"


def test_mystery_placeholder_rejected():
    r = verify_free_offer(title="Mystery Game 2 - Holiday Sale 2026", original_price=59.99, current_price=0, discount_pct=100)
    assert not r.ok and r.reason == "placeholder_title"


def test_55_percent_discount_is_deal_not_free():
    r = verify_free_offer(title="LISA", original_price=10.0, current_price=4.5, discount_pct=55)
    assert not r.ok and r.is_deal


def test_free_weekend_rejected():
    r = verify_free_offer(title="Game", original_price=20.0, current_price=0, discount_pct=100, is_free_weekend=True)
    assert not r.ok and r.reason == "free_weekend"


def test_never_paid_before_rejected_by_history():
    r = verify_free_offer(title="Game", original_price=20.0, current_price=0, discount_pct=100, history_max_price=0)
    assert not r.ok and r.reason == "never_paid_before"


def test_current_price_not_zero_rejected():
    r = verify_free_offer(title="Game", original_price=20.0, current_price=5.0, discount_pct=75)
    assert not r.ok
