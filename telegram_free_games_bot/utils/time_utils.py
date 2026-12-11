"""Time helpers — all user-facing times are Africa/Cairo unless stated."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def format_countdown(end: datetime | None, now: datetime | None = None) -> str:
    """'باقي 2 يوم و 5 ساعة' / '2d 5h left' — caller picks language via prefix."""
    if end is None:
        return "—"
    now = now or datetime.now(timezone.utc)
    delta = end - now
    total = int(delta.total_seconds())
    if total <= 0:
        return "ended"
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def format_end_time(end: datetime | None) -> str:
    if end is None:
        return "—"
    return end.astimezone(CAIRO).strftime("%Y-%m-%d %H:%M") + " (Cairo)"
