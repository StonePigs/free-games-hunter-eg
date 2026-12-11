"""Dedup key: platform + external_id + offer start. The same game on a
different platform is a different offer; the same offer re-scanned is not."""
from __future__ import annotations

from datetime import datetime


def dedup_key(platform: str, external_id: str, starts_at: datetime | str | None) -> str:
    if isinstance(starts_at, datetime):
        start = starts_at.isoformat()
    else:
        start = str(starts_at or "none")
    return f"{platform}:{external_id}:{start}"
