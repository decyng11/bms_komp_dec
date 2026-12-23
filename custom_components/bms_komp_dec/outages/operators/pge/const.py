"""Constants of PGE Dystrybucja."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

FEED_URL: Final = "https://power-outage.gkpge.pl/api/power-outage"
LOCALITY_SEARCH_URL: Final = "https://falcon.gkpge.pl/public/teryt-city"
OUTAGES_PAGE_URL: Final = "https://pgedystrybucja.pl/wylaczenia/planowane-wylaczenia"

# The feed is cached server-side for 300 s.
FEED_CACHE_TTL: Final = timedelta(minutes=4)
# Until the region is known the national feed (~2.3 MB) is polled: every
# 30 minutes at first, then twice as long after each miss, up to 6 hours.
UNKNOWN_REGION_UPDATE_INTERVAL: Final = timedelta(minutes=30)
UNKNOWN_REGION_MAX_UPDATE_INTERVAL: Final = timedelta(hours=6)
# How often the region is verified against the national feed.
REGION_CHECK_INTERVAL: Final = timedelta(days=1)
