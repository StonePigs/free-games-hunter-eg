"""Store search links + base-game inference for DLC offers.

A DLC's store page is the offer's own URL. Its BASE game has no stored
URL, so we never invent one: we link the platform's own search page
for the inferred base-game name (a real search URL, not a game page) —
or, better, the known offer URL when our DB already has a free offer
for that base game (checked by the caller).
"""
from __future__ import annotations

import re
from urllib.parse import quote_plus

SEARCH_URLS = {
    "steam": "https://store.steampowered.com/search/?term={q}",
    "epic": "https://www.epicgames.com/en-US/browse?q={q}",
    "gog": "https://www.gog.com/en/games?query={q}",
}

# separators between the base game and the DLC/pack part of a title
_SEP = re.compile(r"\s+(?:—|–|-)\s+|\s*:\s*")


def infer_base_game(title: str) -> str | None:
    """'World of Warships — Starter Pack: Ishizuchi' -> 'World of Warships'.
    Returns None when the title has no separable base part, so the caller
    shows the DLC note without a (possibly wrong) name."""
    text = (title or "").strip()
    if not text:
        return None
    parts = _SEP.split(text, maxsplit=1)
    base = parts[0].strip()
    if len(parts) < 2 or not base or base == text:
        return None
    return base


def platform_search_url(platform: str, query: str) -> str | None:
    template = SEARCH_URLS.get((platform or "").lower())
    if not template or not (query or "").strip():
        return None
    return template.format(q=quote_plus(query.strip()))
