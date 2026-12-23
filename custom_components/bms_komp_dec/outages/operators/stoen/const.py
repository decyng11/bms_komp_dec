"""Constants of Stoen Operator."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

SITE_URL: Final = "https://awaria.stoen.pl"
API_URL: Final = f"{SITE_URL}/public/api"
PLANNED_URL: Final = f"{API_URL}/planned-outage/search/compressed-report"
FAILURES_URLS: Final = (
    f"{API_URL}/call-net/failures-lv",
    f"{API_URL}/call-net/failures-hv",
)
EXTENSIVE_FAILURES_URL: Final = f"{API_URL}/call-net/failures-extensive"
CONFIG_URL: Final = f"{API_URL}/config/get/all"
OUTAGES_PAGE_URL: Final = f"{SITE_URL}/public/planned"
MAP_URL: Final = f"{SITE_URL}/public"

LIST_CACHE_TTL: Final = timedelta(minutes=4)
PAGE_SIZE: Final = 500

WARSAW_ID: Final = "0918123"
"""Stoen serves the capital: its TERYT SIMC code, as other Warszawas exist."""
