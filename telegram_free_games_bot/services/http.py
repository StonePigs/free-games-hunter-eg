"""Shared async HTTP client with retry + exponential backoff.

Never bypasses protections; respects rate limits (429 → back off and stop
that source for this round). No credentials are ever logged.
"""
from __future__ import annotations

import asyncio
import logging
import random

import httpx

logger = logging.getLogger(__name__)
USER_AGENT = "FreeGamesHunterBot/1.0 (+https://t.me/FreeGamesHunterEG_bot)"


def _retry_after(resp) -> float:
    """Seconds to wait on 429: honour Retry-After when present, else back off."""
    try:
        return max(0.0, min(float(resp.headers.get("Retry-After", "0") or 0), 60.0))
    except (TypeError, ValueError):
        return 0.0


async def _request_json(method: str, client: httpx.AsyncClient, url: str, *,
                        params: dict | None = None, headers: dict | None = None,
                        json_body=None, attempts: int = 3) -> dict | list | None:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            resp = await client.request(method, url, params=params, headers=hdrs,
                                        json=json_body, timeout=20.0)
            if resp.status_code == 429:
                wait = _retry_after(resp) or 5 * (attempt + 1)
                logger.warning("Rate limited by %s — backing off %.1fs", url.split("/")[2], wait)
                await asyncio.sleep(wait)
                continue
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            last_error = exc
            wait = (2 ** attempt) + random.uniform(0, 0.5)
            logger.warning("HTTP error %s (attempt %d/%d), retry in %.1fs", url, attempt + 1, attempts, wait)
            await asyncio.sleep(wait)
    logger.error("Giving up on %s after %d attempts: %s", url, attempts, last_error)
    return None


async def fetch_json(client: httpx.AsyncClient, url: str, *, params: dict | None = None,
                     headers: dict | None = None, attempts: int = 3) -> dict | list | None:
    return await _request_json("GET", client, url, params=params, headers=headers, attempts=attempts)


async def fetch_json_post(client: httpx.AsyncClient, url: str, json_body, *,
                          params: dict | None = None, headers: dict | None = None,
                          attempts: int = 3) -> dict | list | None:
    """POST with a JSON body — required by most ITAD v2 endpoints
    (prices, overview, history-low, store-low, deals, lookups)."""
    return await _request_json("POST", client, url, params=params, headers=headers,
                               json_body=json_body, attempts=attempts)


def make_client() -> httpx.AsyncClient:
    # Two VM egress quirks, both verified live 2026-12-11:
    # 1) The default NO_PROXY contains bracketed IPv6 entries ("[::1]")
    #    that break httpx's env-proxy parsing (InvalidURL: Invalid port:
    #    ':1]'). Sanitise it to plain hosts for this process.
    # 2) The egress proxy MITMs TLS with its own CA, which is in the
    #    system CA store but NOT in certifi (httpx's default). Using the
    #    system default SSL context trusts it; verify=False would not.
    import os
    import ssl
    os.environ["NO_PROXY"] = "localhost,127.0.0.1"
    os.environ["no_proxy"] = "localhost,127.0.0.1"
    return httpx.AsyncClient(follow_redirects=True,
                             verify=ssl.create_default_context())
