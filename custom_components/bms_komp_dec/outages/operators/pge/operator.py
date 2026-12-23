"""PGE Dystrybucja as an operator: its feed, by region, matched by TERYT code."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from aiohttp import ClientSession

from ...matching import Location
from .. import Area, AreaKind, Coverage, Operator, Report, Watch
from .api import OutageFeed, PgeDystrybucjaClient
from .const import (
    FEED_CACHE_TTL,
    OUTAGES_PAGE_URL,
    REGION_CHECK_INTERVAL,
    UNKNOWN_REGION_MAX_UPDATE_INTERVAL,
    UNKNOWN_REGION_UPDATE_INTERVAL,
)
from .districts import DISTRICTS
from .matching import match_outages
from .regions import detect_region, region_name


class RegionFeedCache:
    """Share downloads of the feed between locations in the same region."""

    def __init__(self, client: PgeDystrybucjaClient) -> None:
        """Initialize an empty cache."""
        self.client = client
        self._feeds: dict[str | None, OutageFeed] = {}
        self._locks: defaultdict[str | None, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def async_get(self, region_id: str | None) -> OutageFeed:
        """Return a region's feed, or the national one for ``None``.

        A cached copy younger than the server-side cache is reused.
        """
        async with self._locks[region_id]:
            feed = self._feeds.get(region_id)
            if feed is None or datetime.now(UTC) - feed.fetched_at >= FEED_CACHE_TTL:
                feed = await self.client.async_get_outages(region_id)
                self._feeds[region_id] = feed
            return feed


class PgeDystrybucja(Operator):
    """PGE Dystrybucja: eastern and central Poland."""

    key = "pge"
    name = "PGE Dystrybucja"
    outages_page = OUTAGES_PAGE_URL

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator and the cache of its region feeds."""
        super().__init__(session, user_agent)
        self.feeds = RegionFeedCache(
            PgeDystrybucjaClient(session, user_agent=user_agent)
        )

    async def async_check(self) -> None:
        """Make sure the feed answers."""
        await self.feeds.client.async_check()

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether PGE counts the location's locality among its own."""
        if location.city_id is None:
            return None
        name, code = location.city, location.city_id
        if district := next((d for d in DISTRICTS if d.city_id == code), None):
            name, code = district.city, district.parent_id
        return code in await self.feeds.client.async_find_localities(name)

    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Watch a location in the region learned for it."""
        return RegionWatch(self.feeds, location, state)


class RegionWatch(Watch):
    """A location in one of PGE's regions, learned from the outages around it.

    There is no published list of regions. Until the region is known the
    national feed is read, less and less often, and the region found is
    verified against it once a day.
    """

    def __init__(
        self, feeds: RegionFeedCache, location: Location, state: Mapping[str, Any]
    ) -> None:
        """Resume watching from the region kept, if any."""
        self._feeds = feeds
        self._location = location
        self.region_id: str | None = state.get("region_id")
        self.region_name: str | None = state.get("region_name")
        checked_at = state.get("region_checked_at")
        self._checked_at = datetime.fromisoformat(checked_at) if checked_at else None
        self._unknown_interval = UNKNOWN_REGION_UPDATE_INTERVAL

    @property
    def state(self) -> dict[str, Any]:
        """Return the region and when it was last verified."""
        return {
            "region_id": self.region_id,
            "region_name": self.region_name,
            "region_checked_at": (
                self._checked_at.isoformat() if self._checked_at else None
            ),
        }

    async def async_update(self) -> Report:
        """Read the region's feed, learning or verifying the region first."""
        now = datetime.now(UTC)
        next_update: timedelta | None = None
        if (
            self.region_id is not None
            and self._checked_at is not None
            and now - self._checked_at < REGION_CHECK_INTERVAL
        ):
            feed = await self._feeds.async_get(self.region_id)
        else:
            feed = await self._feeds.async_get(None)
            self._checked_at = now
            if (region_id := detect_region(feed.outages, self._location)) is not None:
                self.region_id = region_id
                self.region_name = region_name(feed.outages, region_id) or region_id
                self._unknown_interval = UNKNOWN_REGION_UPDATE_INTERVAL
            elif self.region_id is None:
                # Nothing published anywhere near: possibly outside PGE's area.
                # Each check downloads the whole country, so back off.
                next_update = self._unknown_interval
                self._unknown_interval = min(
                    self._unknown_interval * 2, UNKNOWN_REGION_MAX_UPDATE_INTERVAL
                )
        return Report(
            outages=tuple(match_outages(feed.outages, self._location)),
            fetched_at=feed.fetched_at,
            skipped=feed.skipped,
            published=len(feed.outages),
            area=Area(self.region_name, AreaKind.REGION) if self.region_name else None,
            coverage=Coverage.SERVED if self.region_id else Coverage.UNKNOWN,
            next_update=next_update,
        )
