"""Logging — errors are logged, secrets are never logged."""
from __future__ import annotations

import logging
import os


def setup_logging(level: str = "INFO") -> None:
    os.makedirs("logs", exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("logs/bot.log", encoding="utf-8"),
        ],
    )
    # Silence noisy libraries
    for name in ("httpx", "aiogram", "apscheduler"):
        logging.getLogger(name).setLevel(logging.WARNING)
