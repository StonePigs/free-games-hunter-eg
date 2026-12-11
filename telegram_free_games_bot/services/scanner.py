"""Scanner — one pass per platform, staggered by the scheduler.

Flow per source: discover -> verify (strict) -> history check (ITAD, Steam)
-> dedup (DB unique constraint) -> insert -> return NEW offers only.
A source failing never stops the others; every run is logged in scan_logs.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from ..database import repositories as repo
from . import epic as epic_src
from . import gog as gog_src
from . import steam as steam_src
from .itad import ITADClient
from .normalizer import normalize_title
from .verifier import verify_free_offer

logger = logging.getLogger(__name__)


async def _insert_candidate(session: AsyncSession, cand: dict, game_title: str) -> dict | None:
    if not cand.get("verified"):
        return None
    game = await repo.get_or_create_game(session, game_title, cand["normalized_title"],
                                         genres=",".join(cand.get("genres") or []))
    row = await repo.insert_offer_if_new(session, {
        "game_id": game.id, "platform": cand["platform"], "external_id": cand["external_id"],
        "title": cand["title"], "kind": cand.get("kind", "game"),
        "original_price": cand["original_price"], "current_price": cand["current_price"],
        "currency": cand.get("currency", "USD"), "discount_pct": cand.get("discount_pct", 100),
        "free_to_keep": True, "description": cand.get("description"),
        "genres": ",".join(cand.get("genres") or []), "image_url": cand.get("image_url"),
        "store_url": cand.get("store_url", ""), "region": cand.get("region", "EG"),
        "starts_at": cand.get("starts_at"), "ends_at": cand.get("ends_at"),
        "source": cand.get("source", ""),
    })
    if row is None:
        return None
    await session.commit()
    return {**cand, "id": row.id, "game_id": game.id}


def _pick_itad_match(results: list[dict], title: str) -> str | None:
    """Best ITAD UUID for a title: exact normalized match first, then a
    contains-match, then a single result. Anything else -> None (a wrong
    game would mean a wrong price)."""
    if not results:
        return None
    want = normalize_title(title)
    for row in results:
        if normalize_title(row.get("title") or "") == want and row.get("id"):
            return row["id"]
    for row in results:
        other = normalize_title(row.get("title") or "")
        if (want and other and (want in other or other in want)) and row.get("id"):
            return row["id"]
    if len(results) == 1 and results[0].get("id"):
        return results[0]["id"]
    return None


async def _verify_epic_zero_price(itad: ITADClient, cand: dict, region: str) -> dict | None:
    """Verify an Epic vault item whose feed price is 0/0 (e.g. Skull and
    Bones Deluxe Edition, Dec 2026: the store shows -100% / $29.99 Free
    until 2026-12-17, but the feed carries no price at all).

    Primary: ITAD prices for the Epic shop (real original price, EGP for
    EG) + history-low proof it was paid before. Fallback: the item is in
    Epic's own free-games vault with an ACTIVE promotion window — that
    membership is itself the proof it is a genuine limited-time free
    offer; the original price stays unknown (0.0, displayed as "—").
    """
    title = cand["title"]
    if itad.enabled:
        try:
            results = await itad.search(title, limit=5)
            itad_id = _pick_itad_match(results, title)
            if itad_id:
                shop_map = await itad.shop_map()
                epic_shop = next((sid for name, sid in shop_map.items()
                                  if "epic" in name), None)
                if epic_shop:
                    prices = await itad.prices([itad_id], country=region,
                                               shops=[epic_shop])
                    row = None
                    if prices:
                        for deal in (prices[0].get("deals") or []):
                            if (deal.get("shop") or {}).get("id") == epic_shop:
                                row = deal
                                break
                    if row:
                        original = (row.get("regular") or {}).get("amount")
                        current = (row.get("price") or {}).get("amount")
                        lows = await itad.history_low([itad_id], country=region)
                        hist_regular = None
                        if lows:
                            hist_regular = ((lows[0].get("low") or {}).get("regular") or {}).get("amount")
                        check = verify_free_offer(
                            title=title,
                            original_price=float(original) if original is not None else None,
                            current_price=float(current) if current is not None else None,
                            discount_pct=row.get("cut"),
                            history_max_price=float(hist_regular) if hist_regular else None)
                        if check.ok:
                            return {**cand,
                                    "original_price": float(original),
                                    "current_price": float(current),
                                    "currency": (row.get("price") or {}).get("currency") or "EGP",
                                    "discount_pct": int(row.get("cut") or 100),
                                    "free_to_keep": True, "verified": True,
                                    "verify_reason": "ok_itad",
                                    "source": "epic_feed+itad"}
        except Exception:  # noqa: BLE001 — ITAD failure falls through to the vault rule
            logger.exception("Epic zero-price ITAD verification failed for %s", title)
    if cand.get("is_vault") and cand.get("has_active_promo"):
        return {**cand, "original_price": 0.0, "current_price": 0.0,
                "currency": "EGP", "discount_pct": 100,
                "free_to_keep": True, "verified": True,
                "verify_reason": "epic_vault", "source": "epic_feed"}
    return None


async def scan_epic(session: AsyncSession, itad: ITADClient, region: str = "EG") -> list[dict]:
    started = time.monotonic()
    new: list[dict] = []
    try:
        candidates = await epic_src.fetch_epic_candidates(country=region)
        for cand in candidates:
            if cand.get("free_to_keep"):
                inserted = await _insert_candidate(session, cand, cand["title"])
                if inserted:
                    new.append(inserted)
            elif (cand.get("current_price") == 0
                  and (cand.get("original_price") or 0) <= 0
                  and cand.get("has_active_promo")):
                # Vault item with a 0/0 feed price: verify against ITAD
                # (or the vault rule) instead of silently dropping it —
                # this is how Skull and Bones Deluxe Edition was missed.
                verified = await _verify_epic_zero_price(itad, cand, region)
                if verified:
                    inserted = await _insert_candidate(session, verified, verified["title"])
                    if inserted:
                        new.append(inserted)
        await repo.log_scan(session, "epic", "ok", len(candidates), len(new), None,
                            int((time.monotonic() - started) * 1000))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Epic scan failed")
        await repo.log_scan(session, "epic", "error", 0, 0, str(exc), int((time.monotonic() - started) * 1000))
    return new


async def _steam_appids_for(itad: ITADClient, itad_ids: list[str]) -> dict[str, int]:
    """ITAD UUID -> Steam appid via POST /lookup/shop/61/id/v1.

    Returns {uuid: appid} for rows like {"uuid": ["app/123", ...]}.
    """
    out: dict[str, int] = {}
    if not itad_ids:
        return out
    mapping = await itad.lookup_shop_ids(61, itad_ids)
    for uuid, shop_ids in mapping.items():
        for sid in shop_ids or []:
            if isinstance(sid, str) and sid.startswith("app/") and sid[4:].isdigit():
                out[uuid] = int(sid[4:])
                break
    return out


async def _verify_giveaway_candidate(itad: ITADClient, cand: dict, region: str) -> dict | None:
    """Verify one ITAD-giveaway candidate with ITAD prices + history,
    and (Steam) the Steam Store API. Returns the verified candidate or None."""
    itad_id = cand.get("itad_id")
    if not itad_id:
        return None
    shop_id = 61 if cand["platform"] == "steam" else 35
    prices = await itad.prices([itad_id], country=region, shops=[shop_id])
    row = None
    if prices:
        for deal in (prices[0].get("deals") or []):
            if (deal.get("shop") or {}).get("id") == shop_id:
                row = deal
                break
        if row is None and prices[0].get("deals"):
            row = prices[0]["deals"][0]
    if not row:
        return None
    original = (row.get("regular") or {}).get("amount")
    current = (row.get("price") or {}).get("amount")
    if original is None or current is None:
        return None
    lows = await itad.history_low([itad_id], country=region)
    hist_regular = None
    if lows:
        low = lows[0].get("low") or {}
        hist_regular = (low.get("regular") or {}).get("amount")
    check = verify_free_offer(title=cand["title"], original_price=float(original),
                              current_price=float(current),
                              discount_pct=row.get("cut"),
                              history_max_price=float(hist_regular) if hist_regular else None)
    if not check.ok:
        return None
    cand = {**cand, "original_price": float(original), "current_price": float(current),
            "currency": (row.get("price") or {}).get("currency") or "USD",
            "discount_pct": int(row.get("cut") or 100),
            "free_to_keep": True, "verified": True, "verify_reason": "ok"}
    if cand["platform"] == "steam":
        appids = await _steam_appids_for(itad, [itad_id])
        appid = appids.get(itad_id)
        if not appid:
            return None
        details = await steam_src.fetch_steam_appdetails([appid], country=region)
        parsed = details.get(appid)
        if not parsed:
            return None
        cand.update({"steam_appid": appid, "store_url": parsed["store_url"],
                     "image_url": parsed.get("image_url") or cand.get("image_url"),
                     "description": parsed.get("description") or cand.get("description"),
                     "genres": parsed.get("genres") or cand.get("genres"),
                     "kind": parsed.get("kind") or cand["kind"]})
    return cand


async def scan_itad_giveaways(session: AsyncSession, itad: ITADClient,
                              region: str = "EG", platform: str | None = None) -> list[dict]:
    """ITAD /giveaways/v1 -> verified free-to-keep candidates.

    ``platform`` filters to "steam" or "gog" (None = both). Each game is
    verified with ITAD prices + history (+ Steam appdetails for Steam)
    before it can be inserted — a giveaway listing alone is not proof
    the game was ever paid for.
    """
    new: list[dict] = []
    if not itad.enabled:
        return new
    giveaways = await itad.giveaways(limit=50)
    for giveaway in giveaways:
        for game in giveaway.get("games") or []:
            cand = steam_src.itad_giveaway_game_to_candidate(giveaway, game, country=region)
            if not cand:
                continue
            if platform and cand["platform"] != platform:
                continue
            verified = await _verify_giveaway_candidate(itad, cand, region)
            if not verified:
                continue
            inserted = await _insert_candidate(session, verified, verified["title"])
            if inserted:
                new.append(inserted)
    return new


async def scan_steam(session: AsyncSession, itad: ITADClient, region: str = "EG") -> list[dict]:
    started = time.monotonic()
    new: list[dict] = []
    if not itad.enabled:
        await repo.log_scan(session, "steam", "error", 0, 0,
                            "ITAD_API_KEY missing — Steam needs ITAD history from day one",
                            int((time.monotonic() - started) * 1000))
        return new
    try:
        # 1) ITAD deals, 100% off on Steam (POST /deals/v2, cut filter).
        deals = await itad.deals(country=region, limit=100, shops=[61], cut_min=100)
        cands = []
        for deal in deals:
            cand = steam_src.itad_deal_to_candidate(deal, country=region)
            if cand and cand.get("verified"):
                cands.append(cand)
        # 2) Batch history proof: history-low regular price > 0.
        ids = [c["itad_id"] for c in cands if c.get("itad_id")]
        hist_regular: dict[str, float] = {}
        for row in await itad.history_low(ids, country=region):
            low = row.get("low") or {}
            amount = (low.get("regular") or {}).get("amount")
            if amount is not None:
                hist_regular[row["id"]] = float(amount)
        # 3) Batch Steam appid lookup + Store API verification.
        appids = await _steam_appids_for(itad, ids)
        details = await steam_src.fetch_steam_appdetails(
            sorted(set(appids.values())), country=region) if appids else {}
        checked = 0
        for cand in cands:
            if hist_regular.get(cand["itad_id"], 0) <= 0:
                continue
            appid = appids.get(cand["itad_id"])
            if not appid or appid not in details:
                continue  # store-page check is mandatory; retry next scan
            parsed = details[appid]
            check = verify_free_offer(title=cand["title"],
                                      original_price=parsed["original_price"],
                                      current_price=parsed["current_price"],
                                      discount_pct=parsed["discount_pct"],
                                      history_max_price=hist_regular[cand["itad_id"]])
            if not check.ok:
                continue
            cand.update({"steam_appid": appid, "store_url": parsed["store_url"],
                         "image_url": parsed.get("image_url"),
                         "description": parsed.get("description"),
                         "genres": parsed.get("genres"),
                         "kind": parsed.get("kind") or cand["kind"],
                         "original_price": parsed["original_price"],
                         "current_price": parsed["current_price"],
                         "currency": parsed.get("currency") or cand["currency"],
                         "discount_pct": parsed["discount_pct"]})
            checked += 1
            inserted = await _insert_candidate(session, cand, cand["title"])
            if inserted:
                new.append(inserted)
        # 4) ITAD giveaways on Steam (second discovery source).
        new += await scan_itad_giveaways(session, itad, region, platform="steam")
        await repo.log_scan(session, "steam", "ok", len(deals) + checked, len(new), None,
                            int((time.monotonic() - started) * 1000))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Steam scan failed")
        await repo.log_scan(session, "steam", "error", 0, 0, str(exc), int((time.monotonic() - started) * 1000))
    return new


async def scan_gog(session: AsyncSession, itad: ITADClient, region: str = "EG") -> list[dict]:
    started = time.monotonic()
    new: list[dict] = []
    try:
        data = await gog_src.fetch_gog_giveaway()
        cand = gog_src.parse_gog_giveaway(data, country=region)
        found = 1 if cand else 0
        if cand and cand.get("verified"):
            inserted = await _insert_candidate(session, cand, cand["title"])
            if inserted:
                new.append(inserted)
        # ITAD giveaways on GOG (second discovery source, verified
        # with ITAD prices + history before inserting).
        new += await scan_itad_giveaways(session, itad, region, platform="gog")
        await repo.log_scan(session, "gog", "ok", found, len(new), None,
                            int((time.monotonic() - started) * 1000))
    except Exception as exc:  # noqa: BLE001
        logger.exception("GOG scan failed")
        await repo.log_scan(session, "gog", "error", 0, 0, str(exc), int((time.monotonic() - started) * 1000))
    return new


async def expire_offers(session: AsyncSession) -> int:
    """Mark past-end offers as expired. Returns count changed."""
    from sqlalchemy import select

    from ..database.models import Offer

    now = datetime.now(timezone.utc)
    q = select(Offer).where(
        Offer.status == "active",
        Offer.ends_at.is_not(None),
        Offer.ends_at <= now)
    rows = list((await session.execute(q)).scalars().all())
    for row in rows:
        row.status = "expired"
    if rows:
        await session.commit()
    return len(rows)
