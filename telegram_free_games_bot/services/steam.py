"""Steam source — NO SteamDB scraping (SteamDB FAQ forbids it).

Discovery: IsThereAnyDeal /deals/v2 (giveaways + 100% deals).
Verification: Steam Store API appdetails (current price, type game vs DLC)
+ ITAD /games/history/v2 (was it ever paid?).
Free Weekends are excluded: they are not a 100% price discount.
"""
from __future__ import annotations

import logging

import httpx

from ..utils.time_utils import parse_iso
from .http import fetch_json, make_client
from .normalizer import canonical_genres, normalize_title
from .verifier import discount_percent, verify_free_offer

logger = logging.getLogger(__name__)
APPDATAILS_URL = "https://store.steampowered.com/api/appdetails"


def parse_steam_appdetails(appid: int, data: dict, *, country: str = "EG") -> dict | None:
    entry = (data or {}).get(str(appid))
    if not entry or not entry.get("success"):
        return None
    d = entry.get("data") or {}
    title = (d.get("name") or "").strip()
    if not title:
        return None
    price = d.get("price_overview") or {}
    original = (price.get("initial") or 0) / 100.0
    current = (price.get("final") or 0) / 100.0
    is_free = bool(d.get("is_free"))
    app_type = (d.get("type") or "game").lower()
    kind = "dlc" if app_type == "dlc" else ("game" if app_type == "game" else app_type)
    genres = canonical_genres([(g.get("description") or "") for g in d.get("genres") or []])
    return {
        "platform": "steam",
        "external_id": str(appid),
        "title": title,
        "normalized_title": normalize_title(title),
        "kind": kind,
        "original_price": original,
        "current_price": current,
        "currency": price.get("currency") or "USD",
        "discount_pct": price.get("discount_percent") or discount_percent(original, current),
        "is_free_flag": is_free,
        "description": (d.get("short_description") or "")[:500],
        "genres": genres,
        "image_url": d.get("header_image"),
        "store_url": f"https://store.steampowered.com/app/{appid}/",
        "region": country,
    }


async def fetch_steam_appdetails(appids: list[int], country: str = "EG",
                                 client: httpx.AsyncClient | None = None) -> dict[int, dict]:
    """Batch appdetails (Steam allows comma-separated appids).

    Live 2026-12-11: a batch of 4 valid appids returned HTTP 400 while
    each appid alone returned 200 success=true — one bad batch must not
    sink the whole Steam scan, so anything the batch misses is retried
    one appid at a time.
    """
    own = client is None
    client = client or make_client()
    out: dict[int, dict] = {}
    try:
        data = await fetch_json(client, APPDATAILS_URL, params={
            "appids": ",".join(str(a) for a in appids), "cc": country.lower(), "l": "english"})
        if isinstance(data, dict):
            for appid in appids:
                parsed = parse_steam_appdetails(appid, data, country=country)
                if parsed:
                    out[appid] = parsed
        for appid in [a for a in appids if a not in out]:
            data1 = await fetch_json(client, APPDATAILS_URL, params={
                "appids": str(appid), "cc": country.lower(), "l": "english"})
            if isinstance(data1, dict):
                parsed = parse_steam_appdetails(appid, data1, country=country)
                if parsed:
                    out[appid] = parsed
        return out
    finally:
        if own:
            await client.aclose()


def itad_deal_to_candidate(deal: dict, *, country: str = "EG") -> dict | None:
    """One ITAD deals-list row -> candidate.

    Real shape (docs, /deals/v2): ``{id: <itad uuid>, slug, title,
    type: "game"|"dlc", deal: {shop: {id: 61, name: "Steam"},
    price: {amount}, regular: {amount}, cut, expiry, timestamp, …}}``.
    The old code read ``deal["shop"]["id"] == "steam"`` and
    ``price["old"/"new"]`` — neither exists in the spec, so it could
    never match a real row. Shop id 61 = Steam (documented).
    """
    inner = deal.get("deal") or {}
    shop = inner.get("shop") or {}
    if shop.get("id") != 61 and str(shop.get("name", "")).lower() != "steam":
        return None
    title = (deal.get("title") or "").strip()
    if not title:
        return None
    price = inner.get("price") or {}
    regular = inner.get("regular") or {}
    original = regular.get("amount")
    current = price.get("amount")
    if original is None or current is None:
        return None
    cut = inner.get("cut")
    result = verify_free_offer(title=title, original_price=float(original),
                               current_price=float(current),
                               discount_pct=cut)
    kind = (deal.get("type") or "game").lower()
    return {
        "platform": "steam",
        "external_id": f"itad:{deal.get('id') or title}",
        "itad_id": deal.get("id"),
        "steam_appid": None,
        "title": title,
        "normalized_title": normalize_title(title),
        "kind": "dlc" if kind == "dlc" else "game",
        "original_price": float(original),
        "current_price": float(current),
        "currency": price.get("currency") or regular.get("currency") or "USD",
        "discount_pct": int(cut or 0),
        "free_to_keep": result.ok,
        "verified": result.ok,
        "verify_reason": result.reason,
        "is_deal": result.is_deal,
        "description": "",
        "genres": [],
        "image_url": None,
        "store_url": "",
        "region": country,
        "starts_at": parse_iso(inner.get("timestamp")),
        "ends_at": parse_iso(inner.get("expiry")),
        "source": "itad-deals",
    }


def itad_giveaway_game_to_candidate(giveaway: dict, game: dict, *,
                                    country: str = "EG") -> dict | None:
    """One game inside an ITAD giveaway (/giveaways/v1) -> candidate.

    Giveaway shape: ``{id, title, shop: {id, name}, publish, expiry,
    games: [{id, slug, title, type, …}]}``. The giveaway proves the
    game is free to claim, but NOT that it was paid before — the
    caller must still verify via prices/history before inserting
    (original price is filled in by the scanner, not here).
    """
    shop = giveaway.get("shop") or {}
    shop_id = shop.get("id")
    shop_name = str(shop.get("name", "")).lower()
    if shop_id == 61 or shop_name == "steam":
        platform = "steam"
    elif shop_id == 35 or shop_name == "gog":
        platform = "gog"
    else:
        return None
    title = (game.get("title") or "").strip()
    if not title:
        return None
    kind = (game.get("type") or "game").lower()
    return {
        "platform": platform,
        "external_id": f"itad-giveaway:{giveaway.get('id')}:{game.get('id')}",
        "itad_id": game.get("id"),
        "giveaway_id": giveaway.get("id"),
        "title": title,
        "normalized_title": normalize_title(title),
        "kind": "dlc" if kind == "dlc" else "game",
        "original_price": None,
        "current_price": 0.0,
        "currency": "USD",
        "discount_pct": 100,
        "free_to_keep": False,  # pending prices/history verification
        "verified": False,
        "verify_reason": "pending_verification",
        "is_deal": False,
        "description": "",
        "genres": [],
        "image_url": None,
        "store_url": "",
        "region": country,
        "starts_at": parse_iso(giveaway.get("publish")),
        "ends_at": parse_iso(giveaway.get("expiry")),
        "source": "itad-giveaways",
    }
