"""Energa Operator as an operator: one list for its area, read as text.

The list is shared by every location and read again only when its version
changes. An outage concerns a location when it is in the location's county
and commune; its text then tells the place, which is related to the location
by the names of the locality and street and by the houses or plots listed.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from aiohttp import ClientSession

from ...const import TIMEZONE
from ...matching import Location, MatchedOutage, Proximity, same_name
from ...models import Outage
from .. import Area, AreaKind, Coverage, Operator, Report, Watch
from .api import EnergaClient
from .const import LIST_CACHE_TTL, OUTAGES_PAGE_URL
from .messages import relate_places
from .models import EnergaFeed, EnergaOutage


class ListCache:
    """Share the list between locations; download it only when it changes."""

    def __init__(self, client: EnergaClient) -> None:
        """Initialize an empty cache."""
        self.client = client
        self._feed: EnergaFeed | None = None
        self._checked_at: datetime | None = None
        self._lock = asyncio.Lock()

    async def async_get(self) -> EnergaFeed:
        """Return the list, fresh or cached."""
        async with self._lock:
            now = datetime.now(UTC)
            if (
                self._feed is not None
                and self._checked_at is not None
                and now - self._checked_at < LIST_CACHE_TTL
            ):
                return self._feed
            version = await self.client.async_get_version()
            if self._feed is None or version is None or version != self._feed.version:
                self._feed = await self.client.async_get_feed(version)
            self._checked_at = now
            return self._feed


def county_of(location: Location) -> str | None:
    """Return the TERYT code of the location's county, e.g. ``"0415"``."""
    return location.commune_id[:4] if location.commune_id else None


def in_commune(outage: EnergaOutage, location: Location) -> bool:
    """Return whether an outage is in the location's county and commune."""
    if county_of(location) not in outage.counties:
        return False
    return location.commune is None or any(
        same_name(commune, location.commune) for commune in outage.communes
    )


def classify_outage(outage: EnergaOutage, location: Location) -> Proximity | None:
    """Relate an outage to a location; ``None`` if outside its commune."""
    if not in_commune(outage, location):
        return None
    return relate_places(outage.places, location) or Proximity.SAME_COMMUNE


class Energa(Operator):
    """Energa Operator: northern and central Poland."""

    key = "energa"
    name = "Energa Operator"
    outages_page = OUTAGES_PAGE_URL

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator and the shared list."""
        super().__init__(session, user_agent)
        self.client = EnergaClient(session, user_agent=user_agent)
        self.list = ListCache(self.client)

    async def async_check(self) -> None:
        """Make sure the service answers."""
        await self.client.async_check()

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether Energa serves the location, if an outage shows it.

        Energa publishes no register of its area: a current outage that names
        the locality in its commune shows it is served; otherwise it is not
        known.
        """
        feed = await self.list.async_get()
        named = any(
            in_commune(outage, location)
            and any(same_name(place.locality, location.city) for place in outage.places)
            for outage in feed.outages
        )
        return True if named else None

    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Watch a location in the whole list."""
        return ListWatch(self, location, state)


class ListWatch(Watch):
    """A location matched against Energa's list by its commune and text."""

    def __init__(
        self, operator: Energa, location: Location, state: Mapping[str, Any]
    ) -> None:
        """Resume knowing whether Energa was seen in the county."""
        self._operator = operator
        self._location = location
        self._county_seen = state.get("county_seen") is True

    @property
    def state(self) -> dict[str, Any]:
        """Return whether an outage was ever seen in the location's county."""
        return {"county_seen": self._county_seen}

    async def async_update(self) -> Report:
        """Read the list and relate its outages to the location."""
        feed = await self._operator.list.async_get()
        location = self._location
        county = county_of(location)
        if any(county in outage.counties for outage in feed.outages):
            self._county_seen = True
        matched = [
            MatchedOutage(_to_outage(outage), proximity)
            for outage in feed.outages
            if (proximity := classify_outage(outage, location)) is not None
        ]
        matched.sort(key=lambda item: (item.proximity.rank, item.outage.start))
        return Report(
            outages=tuple(matched),
            fetched_at=feed.fetched_at.astimezone(TIMEZONE),
            skipped=feed.skipped,
            published=len(feed.outages),
            area=Area(location.commune, AreaKind.COMMUNE) if location.commune else None,
            page=OUTAGES_PAGE_URL,
            coverage=Coverage.SERVED if self._county_seen else Coverage.UNKNOWN,
        )


def _to_outage(outage: EnergaOutage) -> Outage:
    return Outage(
        id=outage.id,
        uuid=outage.id,
        kind=outage.kind,
        type_code=outage.type_code,
        region_id=outage.region_id,
        region_name=outage.region_name,
        description=outage.message,
        windows=outage.windows,
        revoked=False,
        revocation_reason=None,
        addresses=(),
        area=(),
        created_at=None,
        updated_at=None,
    )
