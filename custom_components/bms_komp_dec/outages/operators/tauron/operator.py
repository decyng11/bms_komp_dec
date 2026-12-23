"""TAURON Dystrybucja as an operator: outages by commune, found by text.

A location is looked up in TAURON's register once, by its TERYT codes, and
so is its address point where it has a street and a house number. Then the
outages of its commune are read, shared by every location in it, and each
is related to the location by its address points first and its text then.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import urlencode

from aiohttp import ClientSession

from ...const import TIMEZONE
from ...handwritten import classify_message
from ...matching import Location, MatchedOutage, Proximity
from ...models import Outage
from .. import Area, AreaKind, Coverage, Operator, Report, Watch
from .api import TauronClient, TauronNotFoundError
from .const import OUTAGES_PAGE_URL
from .models import TauronCity, TauronOutage, TauronOutageList, TauronStreet

# Ongoing outages may have started a day before; the longest look-ahead
# option is 60 days.
SEARCH_BEHIND: Final = timedelta(days=1)
SEARCH_AHEAD: Final = timedelta(days=60)
COMMUNE_CACHE_TTL: Final = timedelta(minutes=4)

type CommuneKey = tuple[int, int, int]


def _commune_key(city: TauronCity) -> CommuneKey:
    return (city.voivodeship_gaid, city.county_gaid, city.commune_gaid)


def classify_outage(
    outage: TauronOutage,
    location: Location,
    *,
    address_point_id: int | None = None,
    street_names: Iterable[str] = (),
) -> Proximity | None:
    """Relate an outage to a location, by its address point or its text."""
    if outage.affects_address_point(address_point_id):
        return Proximity.ADDRESS
    return classify_message(outage.message, location, street_names)


class CommuneFeedCache:
    """Share downloads of a commune's outages between its locations."""

    def __init__(self, client: TauronClient) -> None:
        """Initialize an empty cache."""
        self.client = client
        self._lists: dict[CommuneKey, TauronOutageList] = {}
        self._locks: defaultdict[CommuneKey, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def async_get(self, city: TauronCity) -> TauronOutageList:
        """Return the outages of a locality's commune, fresh or cached."""
        key = _commune_key(city)
        async with self._locks[key]:
            found = self._lists.get(key)
            now = datetime.now(UTC)
            if found is None or now - found.fetched_at >= COMMUNE_CACHE_TTL:
                found = await self.client.async_get_commune_outages(
                    city, start=now - SEARCH_BEHIND, end=now + SEARCH_AHEAD
                )
                self._lists[key] = found
            return found


class Tauron(Operator):
    """TAURON Dystrybucja: southern Poland."""

    key = "tauron"
    name = "TAURON Dystrybucja"
    outages_page = OUTAGES_PAGE_URL

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator and the cache of its commune lists."""
        super().__init__(session, user_agent)
        self.client = TauronClient(session, user_agent=user_agent)
        self.communes = CommuneFeedCache(self.client)

    async def async_check(self) -> None:
        """Make sure the service answers."""
        await self.client.async_check()

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether TAURON serves the location: its service knows for sure."""
        if location.city_id is None:
            return None
        try:
            city = await self.client.async_get_city(location.city, location.city_id)
        except TauronNotFoundError:
            return False
        return (await self.communes.async_get(city)).in_service_area

    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Watch a location in its commune."""
        return AddressWatch(self, location, state)


class AddressWatch(Watch):
    """A location found in TAURON's register, watched through its commune."""

    def __init__(
        self, operator: Tauron, location: Location, state: Mapping[str, Any]
    ) -> None:
        """Resume from what was found in the register, if anything."""
        self._operator = operator
        self._location = location
        self._city: TauronCity | None = None
        self._street: TauronStreet | None = None
        self._address_point_id: int | None = None
        try:
            if city := state.get("city"):
                self._city = TauronCity(**city)
            if street := state.get("street"):
                self._street = TauronStreet(**street)
            self._address_point_id = state.get("address_point_id")
        except TypeError:
            self._city = self._street = self._address_point_id = None

    @property
    def state(self) -> dict[str, Any]:
        """Return what was found in the register."""
        return {
            "city": asdict(self._city) if self._city else None,
            "street": asdict(self._street) if self._street else None,
            "address_point_id": self._address_point_id,
        }

    async def async_update(self) -> Report:
        """Read the commune's outages and relate them to the location."""
        city = self._city or await self._async_find()
        if city is None:
            return Report(
                outages=(),
                fetched_at=datetime.now(TIMEZONE),
                skipped=0,
                published=0,
                coverage=Coverage.NOT_SERVED,
            )
        found = await self._operator.communes.async_get(city)
        street_names = (
            (self._street.name, self._street.full_name) if self._street else ()
        )
        matched = [
            MatchedOutage(
                _to_outage(outage),
                classify_outage(
                    outage,
                    self._location,
                    address_point_id=self._address_point_id,
                    street_names=street_names,
                )
                or Proximity.SAME_COMMUNE,
            )
            for outage in found.outages
        ]
        matched.sort(key=lambda item: (item.proximity.rank, item.outage.start))
        return Report(
            outages=tuple(matched),
            fetched_at=found.fetched_at,
            skipped=found.skipped,
            published=len(found.outages),
            area=Area(city.commune, AreaKind.COMMUNE) if city.commune else None,
            page=_page(city),
            coverage=Coverage.SERVED if found.in_service_area else Coverage.NOT_SERVED,
        )

    async def _async_find(self) -> TauronCity | None:
        """Look the location up in the register; None if it is not there."""
        location = self._location
        client = self._operator.client
        if location.city_id is None:
            return None
        try:
            city = await client.async_get_city(location.city, location.city_id)
        except TauronNotFoundError:
            return None
        street: TauronStreet | None = None
        point: int | None = None
        if location.street and location.street_id:
            try:
                street = await client.async_get_street(
                    city, location.street, location.street_id
                )
            except TauronNotFoundError:
                street = None
        if street is not None and location.house_number:
            now = datetime.now(UTC)
            answer = await client.async_get_address_outages(
                city, street, location.house_number, start=now, end=now
            )
            point = answer.address_point_id
        self._city, self._street, self._address_point_id = city, street, point
        return city


def _page(city: TauronCity) -> str:
    """Return TAURON's outages page with the locality filled in.

    The page takes a locality, but not a street or a house number.
    """
    return f"{OUTAGES_PAGE_URL}?{urlencode({'city': city.name, 'gaid': city.gaid})}"


def _to_outage(outage: TauronOutage) -> Outage:
    return Outage(
        id=outage.id,
        uuid=outage.id,
        kind=outage.kind,
        type_code=outage.type_code,
        region_id=",".join(str(area) for area in sorted(outage.area_ids)),
        region_name=None,
        description=outage.message,
        windows=outage.windows,
        revoked=not outage.active,
        revocation_reason=None,
        addresses=(),
        area=(),
        created_at=None,
        updated_at=outage.updated_at,
    )
