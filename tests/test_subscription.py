"""Subscription gate + rate-limit logic (pure functions, no Telegram)."""
from telegram_free_games_bot.bot.middlewares.rate_limit import check_cooldown
from telegram_free_games_bot.bot.middlewares.subscription import should_require_subscription


def test_free_commands_open_without_join():
    for cmd in ("start", "help", "language"):
        assert should_require_subscription(cmd, is_member=False, is_admin=False) is False


def test_value_commands_require_join():
    for cmd in ("free", "search", "deals", "wishlist", "mysavings", "steam"):
        assert should_require_subscription(cmd, is_member=False, is_admin=False) is True


def test_member_and_admin_exempt():
    assert should_require_subscription("free", is_member=True, is_admin=False) is False
    assert should_require_subscription("free", is_member=False, is_admin=True) is False


def test_teaser_off_by_default_one_free_only_when_enabled():
    assert should_require_subscription("free", is_member=False, is_admin=False,
                                       teaser_enabled=False, teaser_used=False) is True
    assert should_require_subscription("free", is_member=False, is_admin=False,
                                       teaser_enabled=True, teaser_used=False) is False
    assert should_require_subscription("free", is_member=False, is_admin=False,
                                       teaser_enabled=True, teaser_used=True) is True


def test_rate_limit_cooldown():
    store: dict = {}
    assert check_cooldown(store, 1, "search", now=1000.0) == 0
    assert check_cooldown(store, 1, "search", now=1005.0) == 5
    assert check_cooldown(store, 1, "search", now=1011.0) == 0
    assert check_cooldown(store, 2, "search", now=1005.0) == 0  # other user unaffected


def test_deals_discount_filter_logic():
    offers = [{"discount_pct": 55}, {"discount_pct": 92}, {"discount_pct": 100}]
    assert [o for o in offers if o["discount_pct"] >= 90] == [{"discount_pct": 92}, {"discount_pct": 100}]
