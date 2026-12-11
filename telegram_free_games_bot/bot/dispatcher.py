"""Build the aiogram Dispatcher with all routers + middlewares."""
from __future__ import annotations

from aiogram import Dispatcher

from ..config import Settings
from ..utils.cache import TTLCache
from .handlers import admin, callbacks, common, deals, offers, search, settings, wishlist
from .middlewares.rate_limit import RateLimitMiddleware
from .middlewares.subscription import SubscriptionMiddleware


def build_dispatcher(cfg: Settings, session_factory) -> Dispatcher:
    dp = Dispatcher()
    dp["settings"] = cfg
    dp["session_factory"] = session_factory
    dp["cache"] = TTLCache(default_ttl=600)
    dp["lang"] = cfg.DEFAULT_LANGUAGE
    dp.message.middleware(SubscriptionMiddleware(cfg.channel_chat_id, cfg.admin_ids,
                                                 teaser_enabled=cfg.TEASER_ENABLED))
    dp.message.middleware(RateLimitMiddleware())
    dp.include_router(common.router)
    dp.include_router(offers.router)
    dp.include_router(search.router)
    dp.include_router(deals.router)
    dp.include_router(wishlist.router)
    dp.include_router(settings.router)
    dp.include_router(admin.router)
    dp.include_router(callbacks.router)
    return dp
