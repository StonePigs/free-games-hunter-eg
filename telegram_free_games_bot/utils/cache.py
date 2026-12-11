"""Tiny in-memory TTL cache — keeps /free and /search off the stores."""
from __future__ import annotations

import time
from typing import Any


class TTLCache:
    def __init__(self, default_ttl: int = 600):
        self._store: dict[str, tuple[float, Any]] = {}
        self.default_ttl = default_ttl

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if not item:
            return None
        expires, value = item
        if time.monotonic() > expires:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        self._store[key] = (time.monotonic() + (ttl or self.default_ttl), value)

    def clear(self) -> None:
        self._store.clear()
