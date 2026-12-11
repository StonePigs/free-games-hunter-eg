"""Wishlist matching.

Runs on every newly verified offer. A wishlist item matches when the
normalised titles are equal or one contains the other (fuzzy-lite).
The item's own min_discount_pct decides the alert:
  * 100% → only a verified Free-to-Keep offer triggers it.
  * <100% → a real discount >= threshold triggers a *discount* alert,
    clearly labelled as NOT free to keep.
"""
from __future__ import annotations

from ..database.models import WishlistItem
from .normalizer import normalize_title


def titles_match(a: str, b: str) -> bool:
    na, nb = normalize_title(a), normalize_title(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    # "elden ring" matches "elden ring deluxe edition" (suffix already stripped)
    return na in nb or nb in na


def match_wishlist(offer: dict, items: list[WishlistItem]) -> list[dict]:
    """Returns [{item, alert_kind}] where alert_kind is 'free' or 'discount'."""
    out = []
    discount = int(offer.get("discount_pct") or 0)
    for item in items:
        if not titles_match(offer.get("title", ""), item.title):
            continue
        threshold = int(item.min_discount_pct or 100)
        if threshold >= 100:
            if offer.get("free_to_keep") and discount >= 100:
                out.append({"item": item, "alert_kind": "free"})
        elif discount >= threshold and discount > 0:
            out.append({"item": item, "alert_kind": "discount"})
    return out
