"""Admin panel lives in bot/handlers/admin.py (aiogram routers);
this package re-exports it for the documented layout."""
from ..bot.handlers import admin as panel

__all__ = ["panel"]
