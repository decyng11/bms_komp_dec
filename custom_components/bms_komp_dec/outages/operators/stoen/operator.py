"""Stoen Operator as an operator: Warsaw's outages, by street and house.

Stoen serves the capital only, so its outages are all in one locality and
name streets alone. Every outage is read, shared by every location, and
related to a location by its streets and houses; a failure whose outline
covers the location's address point is uncertain where its houses do not
name it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from aiohttp import ClientSession

from ...matching import Location, MatchedOutage, Proximity, relate_listing, same_street
from ...models import Outage, OutageAddress
from .. import Area, AreaKind, Coverage, Operator, Report, Watch
from .api import StoenClient
from .const import LIST_CACHE_TTL, MAP_URL, OUTAGES_PAGE_URL, WARSAW_ID
from .models import StoenList, StoenOutage

_MIN_OUTLINE_POINTS = 3


class ListCache:
    """Share Stoen's outages between locations."""

    def __init__(self, client: StoenClient) -> None:
        """Initialize an empty cache."""
        self.client = client
        self._list: StoenList | None = None
        self._lock = asyncio.Lock()

    async def async_get(self) -> StoenList:
        """Return the outages, fresh or cached."""
        async with self._lock:
            known = self._list
            if known is None or datetime.now(UTC) - known.fetched_at >= LIST_CACHE_TTL:
                known = self._list = await self.client.async_get_outages()
            return known


def in_warsaw(location: Location) -> bool:
    """Return whether the location is in the capital, which Stoen serves."""
    return location.city_id == WARSAW_ID


def _inside(outline: tuple[tuple[float, float], ...], location: Location) -> bool:
    """Return whether the location's address point lies within an outline."""
    if (
        len(outline) < _MIN_OUTLINE_POINTS
        or location.latitude is None
        or location.longitude is None
    ):
        return False
    y, x = location.latitude, location.longitude
    inside = False
    for (y1, x1), (y2, x2) in zip(outline, outline[1:] + outline[:1], strict=True):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def classify_outage(outage: StoenOutage, location: Location) -> Proximity | None:
    """Relate an outage to a location; ``None`` outside Warsaw."""
    if not in_warsaw(location):
        return None
    found = [
        relate_listing(
            street.numbers,
            location,
            street_named=True,
            on_watched_street=same_street(street.name, location.street),
            plot_named=False,
        )
        for street in outage.streets
    ]
    if _inside(outage.outline, location):
        found.append(Proximity.UNCERTAIN)
    return min(
        found, key=lambda proximity: proximity.rank, default=Proximity.SAME_LOCALITY
    )


class Stoen(Operator):
    """Stoen Operator: Warsaw."""

    key = "stoen"
    name = "Stoen Operator"
    outages_page = OUTAGES_PAGE_URL

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator and the shared list."""
        super().__init__(session, user_agent)
        self.client = StoenClient(session, user_agent=user_agent)
        self.list = ListCache(self.client)

    async def async_check(self) -> None:
        """Make sure the portal answers."""
        await self.client.async_check()

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether Stoen serves the location: the capital, and only it."""
        return in_warsaw(location)

    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Watch a location in Warsaw."""
        return CityWatch(self, location)


class CityWatch(Watch):
    """A location matched against all of Stoen's outages."""

    def __init__(self, operator: Stoen, location: Location) -> None:
        """Watch a location; nothing needs remembering."""
        self._operator = operator
        self._location = location

    @property
    def state(self) -> dict[str, Any]:
        """Return nothing: every update reads everything again."""
        return {}

    async def async_update(self) -> Report:
        """Read Stoen's outages and relate them to the location."""
        location = self._location
        found = await self._operator.list.async_get()
        matched = [
            MatchedOutage(_to_outage(outage), proximity)
            for outage in found.outages
            if (proximity := classify_outage(outage, location)) is not None
        ]
        matched.sort(key=lambda item: (item.proximity.rank, item.outage.start))
        return Report(
            outages=tuple(matched),
            fetched_at=found.fetched_at,
            skipped=found.skipped,
            published=len(found.outages),
            area=Area(location.city, AreaKind.COMMUNE) if in_warsaw(location) else None,
            page=_page(location),
            coverage=Coverage.SERVED if in_warsaw(location) else Coverage.NOT_SERVED,
        )


def _page(location: Location) -> str:
    """Return Stoen's map at the location, if it is known where it is."""
    if location.latitude is None or location.longitude is None:
        return OUTAGES_PAGE_URL
    return f"{MAP_URL}/{location.longitude}/{location.latitude}"


def _to_outage(outage: StoenOutage) -> Outage:
    return Outage(
        id=outage.id,
        uuid=None,
        kind=outage.kind,
        type_code=outage.kind.value,
        region_id="",
        region_name=None,
        description=outage.description,
        windows=outage.windows,
        revoked=False,
        revocation_reason=None,
        addresses=tuple(
            OutageAddress(
                city="Warszawa",
                city_id=WARSAW_ID,
                street=street.name,
                street_id=None,
                commune="Warszawa",
                commune_id=None,
                county=None,
                voivodeship=None,
                house_numbers=street.numbers,
            )
            for street in outage.streets
        ),
        area=outage.outline,
        created_at=None,
        updated_at=None,
    )
