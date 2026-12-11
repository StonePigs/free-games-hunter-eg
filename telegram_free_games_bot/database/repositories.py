"""Data-access helpers (async). Pure SQLAlchemy — no Telegram code here."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (AdminConfig, Game, NotificationLog, Offer, ScanLog, User,
                     UserClaim, UserPref, WishlistItem)

DEFAULT_CONFIG = {
    "wishlist_limit": "3",
    "teaser_enabled": "false",
    "source_steam": "true",
    "source_epic": "true",
    "source_gog": "true",
    "epic_scan_minutes": "10",
    "steam_scan_minutes": "15",
    "gog_scan_minutes": "15",
    "digest_time": "19:00",
    "default_region": "EG",
    "default_language": "ar",
    # Channel control (admin panel, live): posts are English by default
    # because the channel audience is English-first (owner's choice).
    "channel_lang": "en",
    "channel_instant_posts": "true",
    "channel_digest": "true",
}

SCAN_MINIMUMS = {"epic": 5, "steam": 10, "gog": 10}
SCAN_CHOICES = (5, 10, 15, 20, 30, 60)


async def get_config(session: AsyncSession, key: str) -> str:
    row = await session.get(AdminConfig, key)
    if row is not None:
        return row.value
    return DEFAULT_CONFIG.get(key, "")


async def set_config(session: AsyncSession, key: str, value: str) -> None:
    row = await session.get(AdminConfig, key)
    if row is None:
        session.add(AdminConfig(key=key, value=value))
    else:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    await session.commit()


async def get_scan_minutes(session: AsyncSession, platform: str) -> int:
    raw = await get_config(session, f"{platform}_scan_minutes")
    try:
        minutes = int(raw)
    except ValueError:
        minutes = {"epic": 10, "steam": 15, "gog": 15}.get(platform, 15)
    minimum = SCAN_MINIMUMS.get(platform, 10)
    return max(minutes, minimum)


async def get_wishlist_limit(session: AsyncSession, is_admin: bool) -> int | None:
    """None = unlimited (admins)."""
    if is_admin:
        return None
    try:
        return int(await get_config(session, "wishlist_limit"))
    except ValueError:
        return 3


async def upsert_user(session: AsyncSession, user_id: int, username: str | None,
                      first_name: str | None, language: str = "ar") -> User:
    user = await session.get(User, user_id)
    now = datetime.now(timezone.utc)
    if user is None:
        user = User(id=user_id, username=username, first_name=first_name,
                    language=language, last_active_at=now)
        session.add(user)
        session.add(UserPref(user_id=user_id, language=language))
    else:
        user.username = username or user.username
        user.first_name = first_name or user.first_name
        user.last_active_at = now
    await session.commit()
    return user


async def get_or_create_game(session: AsyncSession, title: str, normalized: str,
                             itad_id: str | None = None, genres: str = "") -> Game:
    result = await session.execute(select(Game).where(Game.normalized_title == normalized).limit(1))
    game = result.scalar_one_or_none()
    if game is None:
        game = Game(title=title, normalized_title=normalized, itad_id=itad_id, genres=genres)
        session.add(game)
        await session.flush()
    return game


async def insert_offer_if_new(session: AsyncSession, offer: dict) -> Offer | None:
    """Dedup: (platform, external_id, starts_at) is unique. Returns None if seen."""
    result = await session.execute(
        select(Offer).where(
            Offer.platform == offer["platform"],
            Offer.external_id == offer["external_id"],
            Offer.starts_at == offer.get("starts_at"),
        ).limit(1))
    if result.scalar_one_or_none() is not None:
        return None
    row = Offer(**{k: v for k, v in offer.items() if k in Offer.__table__.columns})
    session.add(row)
    await session.flush()
    return row


async def active_offers(session: AsyncSession, platform: str | None = None,
                        region: str | None = None, limit: int = 20) -> list[Offer]:
    now = datetime.now(timezone.utc)
    q = select(Offer).where(Offer.status == "active").where(
        (Offer.ends_at.is_(None)) | (Offer.ends_at > now))
    if platform:
        q = q.where(Offer.platform == platform)
    if region:
        q = q.where(Offer.region == region)
    q = q.order_by(Offer.ends_at.asc().nulls_last(), Offer.created_at.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())


async def ending_soon(session: AsyncSession, hours: int = 24, limit: int = 20) -> list[Offer]:
    now = datetime.now(timezone.utc)
    from datetime import timedelta
    q = (select(Offer).where(Offer.status == "active")
         .where(Offer.ends_at.is_not(None))
         .where(Offer.ends_at > now)
         .where(Offer.ends_at <= now + timedelta(hours=hours))
         .order_by(Offer.ends_at.asc()).limit(limit))
    return list((await session.execute(q)).scalars().all())


async def log_scan(session: AsyncSession, platform: str, status: str, found: int,
                   new_offers: int, error: str | None, duration_ms: int) -> None:
    session.add(ScanLog(platform=platform, status=status, found=found,
                        new_offers=new_offers, error=error, duration_ms=duration_ms))
    await session.commit()


async def last_scan(session: AsyncSession, platform: str) -> ScanLog | None:
    q = select(ScanLog).where(ScanLog.platform == platform).order_by(ScanLog.scanned_at.desc()).limit(1)
    return (await session.execute(q)).scalar_one_or_none()


async def count_users(session: AsyncSession) -> dict:
    total = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    active = (await session.execute(
        select(func.count()).select_from(User).where(User.subscribed.is_(True), User.is_banned.is_(False)))).scalar_one()
    offers_total = (await session.execute(select(func.count()).select_from(Offer))).scalar_one()
    offers_active = (await session.execute(
        select(func.count()).select_from(Offer).where(Offer.status == "active"))).scalar_one()
    return {"users": total, "active_users": active, "offers": offers_total, "active_offers": offers_active}


async def savings_total(session: AsyncSession, user_id: int) -> float:
    total = (await session.execute(
        select(func.coalesce(func.sum(UserClaim.original_price), 0.0))
        .where(UserClaim.user_id == user_id))).scalar_one()
    return float(total or 0.0)


async def leaderboard(session: AsyncSession, limit: int = 10) -> list[tuple[int, float]]:
    """Anonymous by default: only users who opted in via show_in_leaderboard.
    Returns (rank-ordered) list of (user_id, total) — callers must not print
    names for non-opted-in users; this query only returns opted-in ones."""
    q = (select(UserClaim.user_id, func.sum(UserClaim.original_price).label("total"))
         .where(UserClaim.show_in_leaderboard.is_(True))
         .group_by(UserClaim.user_id).order_by(func.sum(UserClaim.original_price).desc()).limit(limit))
    rows = (await session.execute(q)).all()
    return [(int(r[0]), float(r[1])) for r in rows]


async def already_notified(session: AsyncSession, user_id: int, offer_id: int, kind: str) -> bool:
    q = select(NotificationLog).where(NotificationLog.user_id == user_id,
                                     NotificationLog.offer_id == offer_id,
                                     NotificationLog.kind == kind).limit(1)
    return (await session.execute(q)).scalar_one_or_none() is not None


async def mark_notified(session: AsyncSession, user_id: int, offer_id: int, kind: str) -> None:
    session.add(NotificationLog(user_id=user_id, offer_id=offer_id, kind=kind))
    await session.commit()
