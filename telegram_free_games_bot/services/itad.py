"""IsThereAnyDeal API v2.11.0 client (free key).

Rewritten 2026-12-11 against the official docs (docs.isthereanydeal.com)
and the OpenAPI spec (github.com/IsThereAnyDeal/API, dist/openapi.json).
The previous version guessed several endpoints wrong — this one follows
the spec exactly:

* Auth: ``ITAD-API-Key`` header (or ``?key=``). Rate limit for verified
  accounts: 1000 requests / 5 min; 429 carries a ``Retry-After`` header.
* ``GET /games/lookup/v1?appid=…`` -> ``{found, game: {id, …}}`` (NOT ``{id}``).
* ``GET /games/search/v1?title=…&results=…`` -> bare list (this one was right).
* ``POST /games/prices/v3`` with a JSON body list of game UUIDs
  (query: country, shops; NO ``currency`` param — currency follows country).
  Returns ``[{id, historyLow, deals: [{shop, price, regular, cut, …}]}]``.
* ``POST /games/overview/v2`` body list -> ``{prices: […], bundles: […]}``.
* ``POST /games/historylow/v1`` body list -> ``[{id, low: {shop, price,
  regular, cut, timestamp}}]``.
* ``POST /games/storelow/v2`` body list, query shops -> ``[{id, lows: […]}]``.
* ``GET /games/history/v2?id=<uuid>&country=EG&shops=61`` -> history log
  ``[{timestamp, shop, deal: {price, regular, cut}}]``; by default only
  the last 3 months, so callers pass ``since`` to prove "was ever paid".
* ``GET|POST /deals/v2`` -> ``{nextOffset, hasMore, list: […]}`` (NOT a
  bare list). Deals rows are ``{id, slug, title, type,
  deal: {shop: {id, name}, price: {amount}, regular: {amount}, cut,
  expiry, timestamp, …}}``. Filter 100% off via POST body
  ``filter: {cut: {min: 100, max: 100}}`` and ``shops: [61, 35]``.
* ``GET /giveaways/v1`` -> bare list of giveaways
  ``{id, title, shop: {id, name}, publish, expiry,
  games: [{id, slug, title, type, …}]}`` — the best discovery source
  for free-to-keep games; the bot did not use it before.
* ``GET /games/giveaways/v1?id=<uuid>`` -> giveaways containing a game.
* ``GET /service/shops/map/v1`` -> ``[{id, title}]`` to resolve shop
  names to IDs at runtime instead of inventing them.

Shop IDs confirmed in the docs: Steam = 61, GOG = 35 (deals examples
say "Only Steam (61) and GOG (35)"). Epic's ITAD shop ID is NOT in the
docs — never hardcode it; resolve it from the shop map by name.
"""
from __future__ import annotations

import logging

import httpx

from .http import fetch_json, fetch_json_post, make_client

logger = logging.getLogger(__name__)
BASE = "https://api.isthereanydeal.com"

STEAM_SHOP_ID = 61  # documented in the ITAD docs (deals examples)
GOG_SHOP_ID = 35    # documented in the ITAD docs (deals examples)


class ITADClient:
    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None):
        self.api_key = api_key
        self._client = client
        self._shop_map: dict[str, int] | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.api_key.strip())

    def _headers(self) -> dict:
        return {"ITAD-API-Key": self.api_key} if self.api_key else {}

    async def _get(self, path: str, params: dict | None = None):
        client = self._client or make_client()
        try:
            return await fetch_json(client, BASE + path, params=params, headers=self._headers())
        finally:
            if self._client is None:
                await client.aclose()

    async def _post(self, path: str, body, params: dict | None = None):
        client = self._client or make_client()
        try:
            return await fetch_json_post(client, BASE + path, body,
                                         params=params, headers=self._headers())
        finally:
            if self._client is None:
                await client.aclose()

    # -- lookup / search -------------------------------------------------
    async def lookup_by_steam_appid(self, appid: int) -> str | None:
        """Steam appid -> ITAD game UUID.

        GET /games/lookup/v1?appid=<n> returns {"found": bool,
        "game": {"id": <uuid>, ...}} — the old code read data["id"],
        which never exists.
        """
        if not self.enabled:
            return None
        data = await self._get("/games/lookup/v1", {"appid": appid})
        if isinstance(data, dict) and data.get("found"):
            game = data.get("game") or {}
            return game.get("id")
        return None

    async def lookup_by_title(self, title: str) -> str | None:
        if not self.enabled:
            return None
        data = await self._get("/games/lookup/v1", {"title": title})
        if isinstance(data, dict) and data.get("found"):
            return (data.get("game") or {}).get("id")
        return None

    async def search(self, title: str, limit: int = 10) -> list[dict]:
        if not self.enabled:
            return []
        data = await self._get("/games/search/v1", {"title": title, "results": limit})
        return data if isinstance(data, list) else []

    async def game_info(self, itad_id: str) -> dict | None:
        """GET /games/info/v2?id=<uuid> -> tags, appid, reviews, type."""
        if not self.enabled:
            return None
        data = await self._get("/games/info/v2", {"id": itad_id})
        return data if isinstance(data, dict) else None

    async def lookup_shop_ids(self, shop_id: int, itad_ids: list[str]) -> dict:
        """POST /lookup/shop/{shopId}/id/v1 with a body list of ITAD UUIDs.

        Returns {uuid: ["app/123", "sub/456", ...]} — the way to get a
        Steam appid (or GOG product id) back from an ITAD id.
        """
        if not self.enabled or not itad_ids:
            return {}
        data = await self._post(f"/lookup/shop/{shop_id}/id/v1", list(itad_ids))
        return data if isinstance(data, dict) else {}

    async def shop_map(self) -> dict[str, int]:
        """GET /service/shops/map/v1 -> {shop title lowercased: id}."""
        if self._shop_map is not None:
            return self._shop_map
        if not self.enabled:
            return {}
        data = await self._get("/service/shops/map/v1")
        mapping: dict[str, int] = {}
        if isinstance(data, list):
            for row in data:
                if isinstance(row, dict) and row.get("title"):
                    mapping[str(row["title"]).lower()] = int(row["id"])
        self._shop_map = mapping
        return mapping

    # -- prices / history ------------------------------------------------
    async def prices(self, itad_ids: list[str], country: str = "EG",
                     shops: list[int] | None = None) -> list[dict]:
        """POST /games/prices/v3 — body is the list of UUIDs.

        The old code did GET with ``?id=a,b&currency=EGP``; the spec has
        no ``id`` query param and no ``currency`` param.
        """
        if not self.enabled or not itad_ids:
            return []
        params: dict = {"country": country}
        if shops:
            params["shops"] = ",".join(str(s) for s in shops)
        data = await self._post("/games/prices/v3", list(itad_ids), params=params)
        return data if isinstance(data, list) else []

    async def overview(self, itad_ids: list[str], country: str = "EG",
                       shops: list[int] | None = None) -> dict:
        """POST /games/overview/v2 -> {prices: [...], bundles: [...]}."""
        if not self.enabled or not itad_ids:
            return {}
        params: dict = {"country": country}
        if shops:
            params["shops"] = ",".join(str(s) for s in shops)
        data = await self._post("/games/overview/v2", list(itad_ids), params=params)
        return data if isinstance(data, dict) else {}

    async def history_low(self, itad_ids: list[str], country: str = "EG") -> list[dict]:
        """POST /games/historylow/v1 -> [{id, low: {shop, price, regular,
        cut, timestamp}}]. ``low.regular.amount > 0`` proves was-paid."""
        if not self.enabled or not itad_ids:
            return []
        data = await self._post("/games/historylow/v1", list(itad_ids),
                                params={"country": country})
        return data if isinstance(data, list) else []

    async def store_low(self, itad_ids: list[str], country: str = "EG",
                        shops: list[int] | None = None) -> list[dict]:
        """POST /games/storelow/v2 -> [{id, lows: [{shop, price, regular,
        cut, timestamp}]}]."""
        if not self.enabled or not itad_ids:
            return []
        params: dict = {"country": country}
        if shops:
            params["shops"] = ",".join(str(s) for s in shops)
        data = await self._post("/games/storelow/v2", list(itad_ids), params=params)
        return data if isinstance(data, list) else []

    async def history_log(self, itad_id: str, country: str = "EG",
                          shops: list[int] | None = None,
                          since: str | None = None) -> list[dict]:
        """GET /games/history/v2?id=<uuid> -> [{timestamp, shop,
        deal: {price, regular, cut}}]. Default window is only 3 months;
        pass ``since`` (e.g. "2015-01-01T00:00:00Z") for full history."""
        if not self.enabled:
            return []
        params: dict = {"id": itad_id, "country": country}
        if shops:
            params["shops"] = ",".join(str(s) for s in shops)
        if since:
            params["since"] = since
        data = await self._get("/games/history/v2", params=params)
        return data if isinstance(data, list) else []

    async def history_max_regular(self, itad_id: str, shop_id: int = STEAM_SHOP_ID,
                                  country: str = "EG") -> float | None:
        """Highest recorded *regular* (original) price for a game on a
        shop, or None if unknown. Regular > 0 proves it was paid before.
        Uses the full history log (since 2015), not the 3-month default."""
        rows = await self.history_log(itad_id, country=country, shops=[shop_id],
                                      since="2015-01-01T00:00:00Z")
        regulars = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            deal = row.get("deal") or {}
            regular = deal.get("regular") or {}
            amount = regular.get("amount")
            if isinstance(amount, (int, float)):
                regulars.append(float(amount))
        return max(regulars) if regulars else None

    async def history_max_price(self, itad_id: str, shop: int | str = STEAM_SHOP_ID,
                                country: str = "EG") -> float | None:
        """Backwards-compatible wrapper: ``shop`` may be a shop id (61)
        or a name ("steam"); names are resolved via the shop map."""
        shop_id = shop
        if isinstance(shop, str):
            mapping = await self.shop_map()
            shop_id = mapping.get(shop.lower(), STEAM_SHOP_ID)
        return await self.history_max_regular(itad_id, int(shop_id), country)

    # -- deals / giveaways ----------------------------------------------
    async def deals(self, country: str = "EG", limit: int = 100, offset: int = 0,
                    shops: list[int] | None = None, cut_min: int = 100) -> list[dict]:
        """POST /deals/v2 with a JSON body.

        The old code did GET and expected a bare list; the spec returns
        ``{nextOffset, hasMore, list: [...]}``. The 100%-off filter is
        sent as ``filter: {cut: {min: 100, max: 100}}``.
        """
        if not self.enabled:
            return []
        body: dict = {"country": country, "limit": limit, "offset": offset,
                      "filter": {"cut": {"min": cut_min, "max": 100}}}
        if shops:
            body["shops"] = list(shops)
        data = await self._post("/deals/v2", body)
        if isinstance(data, dict):
            items = data.get("list")
            return items if isinstance(items, list) else []
        return data if isinstance(data, list) else []

    async def giveaways(self, limit: int = 50, offset: int = 0) -> list[dict]:
        """GET /giveaways/v1 -> bare list of giveaways with publish/expiry
        and the games they contain. The primary free-to-keep discovery."""
        if not self.enabled:
            return []
        data = await self._get("/giveaways/v1",
                               {"limit": limit, "offset": offset, "expired": False})
        return data if isinstance(data, list) else []

    async def giveaways_for_game(self, itad_id: str) -> list[dict]:
        """GET /games/giveaways/v1?id=<uuid>."""
        if not self.enabled:
            return []
        data = await self._get("/games/giveaways/v1", {"id": itad_id, "expired": False})
        return data if isinstance(data, list) else []
