"""Application settings (Pydantic v2 / pydantic-settings).

Secrets come only from environment / .env — never hardcode a token here.
The bot refuses to start the Telegram polling loop without BOT_TOKEN and
prints a clear message instead of crashing with a cryptic error.
"""
from __future__ import annotations

import os
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    BOT_TOKEN: str = ""
    ITAD_API_KEY: str = ""
    ADMIN_IDS: str = ""
    CHANNEL_USERNAME: str = "@FreeGamesHunterEG"
    CHANNEL_ID: str = ""
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/bot.db"
    DEFAULT_REGION: str = "EG"
    DEFAULT_LANGUAGE: str = "ar"
    TEASER_ENABLED: bool = False
    DIGEST_TIME: str = "19:00"
    LOG_LEVEL: str = "INFO"

    # Scan intervals (minutes) — defaults; admin can change them live from
    # the admin panel and they are stored in admin_config, not here.
    EPIC_SCAN_MINUTES: int = 10
    STEAM_SCAN_MINUTES: int = 15
    GOG_SCAN_MINUTES: int = 15

    @field_validator("DEFAULT_REGION")
    @classmethod
    def _region_upper(cls, v: str) -> str:
        return v.strip().upper()

    @property
    def admin_ids(self) -> set[int]:
        out: set[int] = set()
        for part in self.ADMIN_IDS.split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
        return out

    @property
    def channel_chat_id(self) -> str:
        """CHANNEL_ID if set, else the public @username (both work for Telegram API)."""
        return self.CHANNEL_ID.strip() or self.CHANNEL_USERNAME.strip()

    def require_token(self) -> str:
        if not self.BOT_TOKEN.strip():
            raise RuntimeError(
                "BOT_TOKEN is missing. Copy .env.example to .env and set BOT_TOKEN "
                "(from @BotFather). The bot will not start without it."
            )
        return self.BOT_TOKEN


@lru_cache
def get_settings() -> Settings:
    return Settings()
