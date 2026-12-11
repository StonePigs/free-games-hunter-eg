"""Expiry alerts: 24h / 6h / 1h before an offer ends.

Skipped for users who already claimed the offer (UserClaim) and for users
who were already notified for that (offer, kind) pair (NotificationLog).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ..bot.i18n import t
from ..database import repositories as repo
from ..database.models import Offer, User, UserClaim, UserPref
from ..utils.formatting import offer_card_text
from .notifications import BroadcastQueue

logger = logging.getLogger(__name__)
WINDOWS = (("24h", 24, "alert_24h_sent"), ("6h", 6, "alert_6h_sent"), ("1h", 1, "alert_1h_sent"))


async def check_expiry_alerts(session_factory, bot) -> int:
    """Send due expiry alerts. Returns number of messages sent."""
    sent = 0
    queue = BroadcastQueue(bot)
    now = datetime.now(timezone.utc)
    async with session_factory() as session:
        offers = list((await session.execute(
            select(Offer).where(Offer.status == "active", Offer.ends_at.is_not(None),
                                Offer.ends_at > now,
                                Offer.ends_at <= now + timedelta(hours=25))
        )).scalars().all())
        users = list((await session.execute(
            select(User).where(User.subscribed.is_(True), User.is_banned.is_(False))
        )).scalars().all())
        for offer in offers:
            remaining_h = (offer.ends_at - now).total_seconds() / 3600
            for kind, hours, flag in WINDOWS:
                if remaining_h > hours or getattr(offer, flag):
                    continue
                # Offer is inside this window and the flag is not set yet
                claimed_ids = {r[0] for r in (await session.execute(
                    select(UserClaim.user_id).where(UserClaim.offer_id == offer.id))).all()}
                for user in users:
                    if user.id in claimed_ids:
                        continue
                    if await repo.already_notified(session, user.id, offer.id, kind):
                        continue
                    pref = await session.get(UserPref, user.id)
                    lang = (pref.language if pref else None) or user.language or "ar"
                    header = {"24h": "alert_24h", "6h": "alert_6h", "1h": "alert_1h"}[kind]
                    text = (f"⏰ <b>{t(header, lang)}!</b>\n\n"
                            + offer_card_text({"title": offer.title, "platform": offer.platform,
                                               "original_price": offer.original_price, "currency": offer.currency,
                                               "discount_pct": offer.discount_pct, "ends_at": offer.ends_at,
                                               "description": offer.description,
                                               "genres": [g for g in (offer.genres or '').split(',') if g],
                                               "store_url": offer.store_url, "kind": offer.kind,
                                               "free_to_keep": offer.free_to_keep}, lang))
                    if await queue.send_one(user.id, text):
                        await repo.mark_notified(session, user.id, offer.id, kind)
                        sent += 1
                setattr(offer, flag, True)
        await session.commit()
    return sent
