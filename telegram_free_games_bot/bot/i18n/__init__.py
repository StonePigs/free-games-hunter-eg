"""Tiny JSON i18n loader — ar.json / en.json, fallback to Arabic."""
from __future__ import annotations

import json
import os

_LOCALES: dict[str, dict] = {}


def _load(lang: str) -> dict:
    if lang not in _LOCALES:
        path = os.path.join(os.path.dirname(__file__), "locales", f"{lang}.json")
        try:
            with open(path, encoding="utf-8") as fh:
                _LOCALES[lang] = json.load(fh)
        except FileNotFoundError:
            _LOCALES[lang] = {}
    return _LOCALES[lang]


def t(key: str, lang: str = "ar", **kwargs) -> str:
    text = _load(lang).get(key) or _load("ar").get(key) or key
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text
