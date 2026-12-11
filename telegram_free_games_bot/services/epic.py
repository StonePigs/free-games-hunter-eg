"""Epic Games Store source.

Endpoint (Phase 0, verified live 2026-12-10): freeGamesPromotions, no key.
Traps baked into the parser:
  * prices come back in USD even with country=EG — EGP comes from ITAD.
  * vault items (the weekly free game, e.g. Skull and Bones Deluxe
    Edition, Dec 2026) come back with originalPrice == 0 AND
    discountPrice == 0 in the feed — the feed simply does not carry
    their price. That does NOT mean "always free" or "not an offer":
    the store page shows -100% / $29.99 Free until 2026-12-17. So a
    0/0 item with an ACTIVE promotion is a candidate that must be
    verified against ITAD (real Epic price), never silently dropped.
  * placeholder titles ("Mystery Game …") are excluded here, not later.
"""
from __future__ import annotations

import logging
from datetime import datetime

import httpx

from ..utils.time_utils import parse_iso
from .http import fetch_json, make_client
from .normalizer import canonical_genres, normalize_title
from .verifier import is_placeholder, verify_free_offer

logger = logging.getLogger(__name__)
FEED_URL = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"


def _cover_image(element: dict) -> str | None:
    for img in element.get("keyImages") or []:
        if img.get("type") in ("OfferImageWide", "DieselStoreFrontWide"):
            return img.get("url")
    images = element.get("keyImages") or []
    return images[0].get("url") if images else None


def _store_url(element: dict) -> str:
    slug = element.get("productSlug") or element.get("urlSlug") or ""
    if slug:
        return f"https://store.epicgames.com/en-US/p/{slug}"
    offer_id = element.get("id", "")
    return f"https://store.epicgames.com/en-US/product/{offer_id}" if offer_id else "https://store.epicgames.com/en-US/free-games"


def parse_epic_free_games(data: dict, *, country: str = "EG") -> list[dict]:
    """Parse the freeGamesPromotions JSON into normalised *candidate* offers.

    Only candidates that pass the strict verifier are returned as free
    offers; real discounts <100% are returned with free_to_keep=False and
    discount_pct set, so /deals can use them — never the free channel.
    """
    offers: list[dict] = []
    try:
        elements = data["data"]["Catalog"]["searchStore"]["elements"]
    except (KeyError, TypeError):
        return []
    for el in elements:
        if not isinstance(el, dict):
            continue
        title = (el.get("title") or "").strip()
        if is_placeholder(title):
            continue
        price = (el.get("price") or {}).get("totalPrice") or {}
        original = price.get("originalPrice")
        current = price.get("discountPrice")
        if original is None or current is None:
            continue
        original_f = original / 100.0
        current_f = current / 100.0
        # Epic: discountSetting.discountPercentage == 0 means pay 0% of full price
        setting = ((el.get("price") or {}).get("discountSetting") or {})
        setting_pct = setting.get("discountPercentage")
        if setting_pct == 0 and original_f > 0:
            discount_pct = 100
        else:
            discount_pct = int(round(100 * (1 - current_f / original_f))) if original_f else 0
        promos = (el.get("promotions") or {})
        current_offers = promos.get("promotionalOffers") or []
        upcoming = promos.get("upcomingPromotionalOffers") or []
        starts_at = ends_at = None
        if current_offers:
            first = (current_offers[0].get("promotionalOffers") or [{}])[0]
            starts_at = parse_iso(first.get("startDate"))
            ends_at = parse_iso(first.get("endDate"))
        elif upcoming:
            first = (upcoming[0].get("promotionalOffers") or [{}])[0]
            starts_at = parse_iso(first.get("startDate"))
            ends_at = parse_iso(first.get("endDate"))
        result = verify_free_offer(title=title, original_price=original_f,
                                   current_price=current_f, discount_pct=discount_pct)
        categories = [c.get("path", "") for c in el.get("categories") or []]
        genres = canonical_genres([p.split("/")[-1] for p in categories])
        offers.append({
            "platform": "epic",
            "external_id": str(el.get("id", "")),
            "title": title,
            "normalized_title": normalize_title(title),
            "kind": "dlc" if (el.get("offerType") or "").upper() == "DLC" else "game",
            "original_price": original_f,
            "current_price": current_f,
            "currency": price.get("currencyCode") or "USD",  # Phase 0: USD, not EGP
            "discount_pct": discount_pct,
            "free_to_keep": result.ok,
            "verified": result.ok,
            "verify_reason": result.reason,
            "is_deal": result.is_deal,
            # vault membership + an active promo window: the scanner
            # verifies these against ITAD (feed price is 0/0 for them)
            "is_vault": "freegames" in categories,
            "has_active_promo": bool(current_offers),
            "description": (el.get("description") or "")[:500],
            "genres": genres,
            "image_url": _cover_image(el),
            "store_url": _store_url(el),
            "region": country,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "source": "epic_feed",
        })
    return offers


async def fetch_epic_candidates(country: str = "EG", client: httpx.AsyncClient | None = None) -> list[dict]:
    own = client is None
    client = client or make_client()
    try:
        data = await fetch_json(client, FEED_URL, params={"locale": "en-US", "country": country, "allowCountries": country})
        if not isinstance(data, dict):
            return []
        return parse_epic_free_games(data, country=country)
    finally:
        if own:
            await client.aclose()
