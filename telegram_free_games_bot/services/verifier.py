"""The strict 100%-OFF verifier — the heart of the bot (Phase 0).

A game is a real "free to keep" offer ONLY if ALL of these hold:
  * original_price > 0            (an original of 0 in the FEED does not
                                   by itself disprove an offer: Epic vault
                                   items like Skull and Bones Deluxe
                                   Edition carry no price in the feed but
                                   are -100% on the store — those go
                                   through ITAD verification / the vault
                                   rule in the scanner, not this check)
  * current_price == 0
  * discount_pct >= 100 (or Epic's discountSetting == 0, i.e. pay 0%)
  * not a placeholder title ("Mystery Game …")
  * not a Free Weekend / trial / always-free title
  * if price history is available, the game was paid before
    (history_max_price > 0)

Current price 0 alone is NEVER enough. A discount below 100% is a *deal*,
not a free game — it goes to /deals, never to the free-offer channel.
"""
from __future__ import annotations

from dataclasses import dataclass

PLACEHOLDER_MARKERS = ("mystery game", "mystery title", "coming soon", "tba", "to be announced")


@dataclass
class VerificationResult:
    ok: bool
    reason: str
    is_deal: bool = False  # real discount < 100% — usable for /deals only


def is_placeholder(title: str) -> bool:
    low = (title or "").strip().lower()
    return any(marker in low for marker in PLACEHOLDER_MARKERS) or not low


def verify_free_offer(*, title: str, original_price: float | None,
                      current_price: float | None, discount_pct: int | float | None = None,
                      is_free_weekend: bool = False, is_trial: bool = False,
                      history_max_price: float | None = None,
                      was_ever_paid: bool | None = None) -> VerificationResult:
    if is_placeholder(title):
        return VerificationResult(False, "placeholder_title")
    if is_free_weekend:
        return VerificationResult(False, "free_weekend")
    if is_trial:
        return VerificationResult(False, "trial")
    if original_price is None or original_price <= 0:
        return VerificationResult(False, "original_price_not_positive")
    if current_price is None or current_price != 0:
        # Real discount but not free → a deal, not a free offer
        if current_price is not None and 0 < current_price < original_price:
            pct = discount_pct if discount_pct is not None else round(100 * (1 - current_price / original_price))
            if pct >= 50:
                return VerificationResult(False, "discount_not_100", is_deal=True)
        return VerificationResult(False, "current_price_not_zero")
    if discount_pct is not None and discount_pct < 100:
        return VerificationResult(False, "discount_not_100", is_deal=True)
    if history_max_price is not None and history_max_price <= 0:
        return VerificationResult(False, "never_paid_before")
    if was_ever_paid is False:
        return VerificationResult(False, "never_paid_before")
    return VerificationResult(True, "ok")


def discount_percent(original: float, current: float) -> int:
    if not original or original <= 0:
        return 0
    return int(round(100 * (1 - current / original)))
