"""SQLAlchemy models. SQLite first; PostgreSQL-ready via DATABASE_URL
(SQLAlchemy async — switch the URL + asyncpg driver, no model changes).
Unique constraints are the last line of defence against duplicate offers.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (BigInteger, Boolean, DateTime, Float, ForeignKey,
                        Integer, String, Text, UniqueConstraint, Index)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    language: Mapped[str] = mapped_column(String(8), default="ar")
    region: Mapped[str] = mapped_column(String(8), default="EG")
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    subscribed: Mapped[bool] = mapped_column(Boolean, default=True)
    teaser_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class UserPref(Base):
    """Notification preferences, one row per user (platforms as flags)."""
    __tablename__ = "user_prefs"
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), primary_key=True)
    notify_steam: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_epic: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_gog: Mapped[bool] = mapped_column(Boolean, default=True)
    min_discount_pct: Mapped[int] = mapped_column(Integer, default=100)
    genres: Mapped[str] = mapped_column(String(512), default="")  # comma list, "" = all
    digest_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    language: Mapped[str] = mapped_column(String(8), default="ar")
    region: Mapped[str] = mapped_column(String(8), default="EG")


class Game(Base):
    __tablename__ = "games"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    normalized_title: Mapped[str] = mapped_column(String(256), index=True)
    title: Mapped[str] = mapped_column(String(256))
    itad_id: Mapped[str | None] = mapped_column(String(64), index=True)
    genres: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint("platform", "external_id", "starts_at", name="uq_offer_platform_ext_start"),
        Index("ix_offers_status_ends", "status", "ends_at"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(Integer, ForeignKey("games.id"))
    platform: Mapped[str] = mapped_column(String(16), index=True)  # steam|epic|gog
    external_id: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(256))
    kind: Mapped[str] = mapped_column(String(16), default="game")  # game|dlc|bundle
    original_price: Mapped[float] = mapped_column(Float, default=0.0)
    current_price: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="EGP")
    discount_pct: Mapped[int] = mapped_column(Integer, default=100)
    free_to_keep: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str | None] = mapped_column(Text)
    genres: Mapped[str] = mapped_column(String(512), default="")
    image_url: Mapped[str | None] = mapped_column(String(512))
    store_url: Mapped[str] = mapped_column(String(512))
    region: Mapped[str] = mapped_column(String(8), default="EG")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|expired
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(32), default="")  # itad|epic_feed|gog_api|steam_api
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    alert_24h_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    alert_6h_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    alert_1h_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    @property
    def dedup_key(self) -> str:
        start = self.starts_at.isoformat() if self.starts_at else "none"
        return f"{self.platform}:{self.external_id}:{start}"


class NotificationLog(Base):
    __tablename__ = "notifications_log"
    __table_args__ = (UniqueConstraint("user_id", "offer_id", "kind", name="uq_notify_user_offer_kind"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    offer_id: Mapped[int] = mapped_column(Integer, ForeignKey("offers.id"))
    kind: Mapped[str] = mapped_column(String(32), default="new")  # new|24h|6h|1h|wishlist|digest
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class UserClaim(Base):
    """'خدتها' — user claimed an offer; original price feeds /mysavings."""
    __tablename__ = "user_claims"
    __table_args__ = (UniqueConstraint("user_id", "offer_id", name="uq_claim_user_offer"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    offer_id: Mapped[int] = mapped_column(Integer, ForeignKey("offers.id"))
    original_price: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="EGP")
    show_in_leaderboard: Mapped[bool] = mapped_column(Boolean, default=False)
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class WishlistItem(Base):
    __tablename__ = "wishlist_items"
    __table_args__ = (UniqueConstraint("user_id", "normalized_title", name="uq_wishlist_user_title"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    title: Mapped[str] = mapped_column(String(256))
    normalized_title: Mapped[str] = mapped_column(String(256))
    min_discount_pct: Mapped[int] = mapped_column(Integer, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ScanLog(Base):
    __tablename__ = "scan_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16))  # ok|error|disabled
    found: Mapped[int] = mapped_column(Integer, default=0)
    new_offers: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AdminConfig(Base):
    """Key/value admin settings — live, no restart needed."""
    __tablename__ = "admin_config"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(512), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    # Known keys (defaults live in database/repositories.py):
    # wishlist_limit=3, teaser_enabled=false, source_steam=true,
    # source_epic=true, source_gog=true, epic_scan_minutes=10,
    # steam_scan_minutes=15, gog_scan_minutes=15, digest_time=19:00,
    # default_region=EG, default_language=ar
