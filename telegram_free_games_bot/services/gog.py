"""GOG source — no official free-games feed (Phase 0).

Discovery:  www.gog.com/giveaway/api/get   (404 = no active giveaway)
Verification: api.gog.com/products/{id}/prices (+ ITAD history where possible)
The zero-price catalog is verification/search only: it also lists
permanently-free titles, so price 0 there is NOT a giveaway.
"""
from __future__ import annotations

import logging

import httpx

from .http import fetch_json, make_client
from .normalizer import canonical_genres, normalize_title
from .verifier import verify_free_offer

logger = logging.getLogger(__name__)
GIVEAWAY_URL = "https://www.gog.com/giveaway/api/get"
CATALOG_URL = "https://catalog.gog.com/v1/catalog"
PRICES_URL = "https://api.gog.com/products/{pid}/prices"


async def fetch_gog_giveaway(client: httpx.AsyncClient | None = None) -> dict | None:
    """Returns the active giveaway dict, or None (404 = none active)."""
    own = client is None
    client = client or make_client()
    try:
        return await fetch_json(client, GIVEAWAY_URL)
    finally:
        if own:
            await client.aclose()


def parse_gog_giveaway(data: dict | None, *, country: str = "EG") -> dict | None:
    if not isinstance(data, dict):
        return None
    product = data.get("product") or data
    title = (product.get("title") or "").strip()
    pid = product.get("id")
    if not title or pid is None:
        return None
    price = product.get("price") or {}
    original = price.get("baseAmount")
    current = price.get("finalAmount")
    if original is None or current is None:
        return None
    result = verify_free_offer(title=title, original_price=float(original),
                               current_price=float(current))
    return {
        "platform": "gog",
        "external_id": str(pid),
        "title": title,
        "normalized_title": normalize_title(title),
        "kind": "game",
        "original_price": float(original),
        "current_price": float(current),
        "currency": price.get("currency") or "USD",
        "discount_pct": int(price.get("discount") or 0),
        "free_to_keep": result.ok,
        "verified": result.ok,
        "verify_reason": result.reason,
        "is_deal": result.is_deal,
        "description": (product.get("description") or "")[:500],
        "genres": canonical_genres(product.get("genres") or []),
        "image_url": product.get("image"),
        "store_url": f"https://www.gog.com/game/{product.get('slug') or pid}",
        "region": country,
        "starts_at": None,
        "ends_at": None,
        "source": "gog_api",
    }


async def fetch_gog_prices(product_id: int | str, country: str = "EG",
                           client: httpx.AsyncClient | None = None) -> dict | None:
    own = client is None
    client = client or make_client()
    try:
        return await fetch_json(client, PRICES_URL.format(pid=product_id),
                                params={"countryCode": country})
    finally:
        if own:
            await client.aclose()


async def search_gog_catalog(query: str, country: str = "EG", limit: int = 10,
                             client: httpx.AsyncClient | None = None) -> list[dict]:
    own = client is None
    client = client or make_client()
    try:
        data = await fetch_json(client, CATALOG_URL, params={
            "query": query, "limit": limit, "countryCode": country, "currencyCode": "USD"})
        if not isinstance(data, dict):
            return []
        return data.get("products") or []
    finally:
        if own:
            await client.aclose()
