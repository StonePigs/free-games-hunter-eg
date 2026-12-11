"""Daily digest — one ordered post per day to the channel.

Ordered by ending time, soonest first ("ترتيب سليم"). Posted in the
channel language at the admin-configured digest_time (Cairo). Skipped
when the digest is disabled in channel settings or when there are no
active offers — never post an empty digest.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..database import repositories as repo
from ..utils.time_utils import format_countdown
from .channel_settings import get_channel_settings

logger = logging.getLogger(__name__)


def build_digest_text(offers: list, lang: str = "en", channel: str = "") -> str:
    """offers: Offer rows (or dicts) — sorted by ends_at, soonest first."""
    from ..bot.i18n import t

    def _ends(o):
        return getattr(o, "ends_at", None) or (o.get("ends_at") if isinstance(o, dict) else None)

    def _title(o):
        return getattr(o, "title", None) or (o.get("title") if isinstance(o, dict) else "")

    def _platform(o):
        return (getattr(o, "platform", None) or (o.get("platform") if isinstance(o, dict) else "") or "").upper()

    def _url(o):
        return getattr(o, "store_url", None) or (o.get("store_url") if isinstance(o, dict) else "") or ""

    ordered = sorted(offers, key=lambda o: (_ends(o) is None, _ends(o) or datetime.max.replace(tzinfo=timezone.utc)))
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [t("digest_title", lang, date=date), ""]
    for i, offer in enumerate(ordered, 1):
        ends = _ends(offer)
        left = format_countdown(ends) if isinstance(ends, datetime) else "—"
        lines.append(t("digest_line", lang, i=i, title=_title(offer),
                       platform=_platform(offer), left=left))
        url = _url(offer)
        if url:
            lines.append(f"🔗 {url}")
    lines.append(t("digest_footer", lang))
    return "\n".join(lines)


async def send_digest(bot, session_factory, settings) -> bool:
    """Post today's digest to the channel. Returns True if posted."""
    async with session_factory() as session:
        cfg = await get_channel_settings(session)
        if not cfg["digest"]:
            logger.info("Digest skipped (disabled in channel settings)")
            return False
        offers = await repo.active_offers(session, limit=10)
    if not offers:
        logger.info("Digest skipped (no active offers)")
        return False
    text = build_digest_text(offers, cfg["lang"], settings.CHANNEL_USERNAME or "")
    if not settings.channel_chat_id:
        logger.warning("Digest skipped (no channel configured)")
        return False
    try:
        await bot.send_message(settings.channel_chat_id, text)
        logger.info("Digest posted (%d offers, lang=%s)", len(offers), cfg["lang"])
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Digest post failed: %s", exc)
        return False
