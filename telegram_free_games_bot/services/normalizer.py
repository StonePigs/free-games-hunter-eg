"""Title / genre normalisation — the same game must match across stores."""
from __future__ import annotations

import re
import unicodedata

GENRES = ["Action", "Adventure", "RPG", "Story Rich", "Indie", "Strategy",
          "Horror", "Simulation", "Multiplayer"]
# Lower-case source tags → canonical genre
GENRE_ALIASES = {
    "action": "Action", "adventure": "Adventure", "rpg": "RPG",
    "role-playing": "RPG", "role playing": "RPG", "story rich": "Story Rich",
    "story": "Story Rich", "indie": "Indie", "strategy": "Strategy",
    "horror": "Horror", "simulation": "Simulation", "sim": "Simulation",
    "multiplayer": "Multiplayer", "multi-player": "Multiplayer",
    "co-op": "Multiplayer", "coop": "Multiplayer",
}


def normalize_title(title: str) -> str:
    text = unicodedata.normalize("NFKD", title or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    # Drop common edition suffixes that break cross-store matching
    for suffix in (" deluxe edition", " standard edition", " definitive edition",
                   " game of the year edition", " goty edition"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text


def canonical_genres(raw: list[str] | str | None) -> list[str]:
    if not raw:
        return []
    items = raw if isinstance(raw, list) else [raw]
    out: list[str] = []
    for item in items:
        key = str(item).strip().lower()
        canon = GENRE_ALIASES.get(key)
        if canon and canon not in out:
            out.append(canon)
    return out
