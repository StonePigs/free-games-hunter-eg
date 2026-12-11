"""Region mapping.

One region per user; the scheduled scan always runs on the DEFAULT region
(Egypt). A user switching region triggers a LIVE per-game check for that
game/region only — never a full 8-region scan every 10-15 minutes
(Phase 0 decision: that would multiply store traffic by 8x).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RegionInfo:
    code: str
    name_ar: str
    name_en: str
    steam_cc: str          # Steam Store API `cc`
    epic_country: str      # Epic freeGamesPromotions `country`
    gog_country: str       # GOG countryCode
    gog_currency: str      # GOG currencyCode
    currency: str          # display currency code
    currency_symbol: str
    locale: str            # Epic/GOG locale


REGIONS: dict[str, RegionInfo] = {
    "EG": RegionInfo("EG", "مصر", "Egypt", "eg", "EG", "EG", "EGP", "EGP", "ج.م", "en-US"),
    "SA": RegionInfo("SA", "السعودية", "Saudi Arabia", "sa", "SA", "SA", "SAR", "SAR", "ر.س", "en-US"),
    "AE": RegionInfo("AE", "الإمارات", "UAE", "ae", "AE", "AE", "AED", "AED", "د.إ", "en-US"),
    "US": RegionInfo("US", "أمريكا", "United States", "us", "US", "US", "USD", "USD", "$", "en-US"),
    "TR": RegionInfo("TR", "تركيا", "Türkiye", "tr", "TR", "TR", "TRY", "TRY", "₺", "en-US"),
    "GB": RegionInfo("GB", "بريطانيا", "United Kingdom", "uk", "GB", "GB", "GBP", "GBP", "£", "en-GB"),
    "DE": RegionInfo("DE", "ألمانيا", "Germany", "de", "DE", "DE", "EUR", "EUR", "€", "de"),
    "FR": RegionInfo("FR", "فرنسا", "France", "fr", "FR", "FR", "EUR", "EUR", "€", "fr"),
}

DEFAULT_REGION = "EG"


def get_region(code: str) -> RegionInfo:
    return REGIONS.get(code.strip().upper(), REGIONS[DEFAULT_REGION])
