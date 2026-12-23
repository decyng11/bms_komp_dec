"""Enea Operator as an operator: outages by district, found by text.

A location's district is found once: the district whose planned outages
name the locality, or else its commune, as Enea's search tells, or else whose
failures name the locality. Then the district's planned outages and failures
are read, shared by every location in it, and each outage's hand-written
text is searched for the location.

A failure gives only its expected end; it starts, as far as the integration
knows, when it was first seen, which each location remembers, and lasts until
Enea marks it removed.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, datetime
import re
from typing import Any, Final

from aiohttp import ClientSession

from ...const import TIMEZONE
from ...handwritten import classify_message
from ...matching import Location, MatchedOutage
from ...models import Outage, OutageKind, TimeWindow
from .. import Area, AreaKind, Coverage, Operator, Report, Watch
from .api import EneaClient
from .const import (
    DISTRICTS,
    LIST_CACHE_TTL,
    OUTAGES_PAGE_URL,
    SITE_URL,
    UNKNOWN_DISTRICT_MAX_UPDATE_INTERVAL,
    UNKNOWN_DISTRICT_UPDATE_INTERVAL,
)
from .models import EneaList, EneaOutage

_LABEL: Final = re.compile(
    r"^(?P<area>.*?),\s*\d{4}-\d{2}-\d{2}:\s*(?P<text>.*)$", re.DOTALL
)


def _label_parts(label: str) -> tuple[str, str]:
    found = _LABEL.match(label)
    return (found["area"], found["text"]) if found else ("", label)


class DistrictCache:
    """Share a district's planned outages and failures between its locations."""

    def __init__(self, client: EneaClient) -> None:
        """Initialize an empty cache."""
        self.client = client
        self._lists: dict[tuple[int, OutageKind], EneaList] = {}
        self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def async_get(self, district: int) -> tuple[EneaList, EneaList]:
        """Return a district's planned outages and failures, fresh or cached."""
        return (
            await self.async_get_list(district, OutageKind.PLANNED),
            await self.async_get_list(district, OutageKind.FAILURE),
        )

    async def async_get_list(self, district: int, kind: OutageKind) -> EneaList:
        """Return a district's planned outages or failures, fresh or cached."""
        async with self._locks[district]:
            known = self._lists.get((district, kind))
            if known is None or datetime.now(UTC) - known.fetched_at >= LIST_CACHE_TTL:
                known = await self.client.async_get_outages(district, kind)
                self._lists[district, kind] = known
            return known


class Enea(Operator):
    """Enea Operator: western Poland."""

    key = "enea"
    name = "Enea Operator"
    outages_page = OUTAGES_PAGE_URL

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator and the cache of its districts."""
        super().__init__(session, user_agent)
        self.client = EneaClient(session, user_agent=user_agent)
        self.districts = DistrictCache(self.client)

    async def async_check(self) -> None:
        """Make sure the service answers."""
        await self.client.async_check()

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether Enea serves the location, if a planned outage shows it.

        Enea publishes no register of its area: a planned outage that names
        the place shows it is served; otherwise it is not known.
        """
        labels = await self.client.async_search(location.city)
        named = any(
            classify_message(_label_parts(label)[1], location) is not None
            for label in labels
        )
        return True if named else None

    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Watch a location in its district."""
        return DistrictWatch(self, location, state)


class DistrictWatch(Watch):
    """A location watched through the outages of its district."""

    def __init__(
        self, operator: Enea, location: Location, state: Mapping[str, Any]
    ) -> None:
        """Resume from the district found and the failures seen, if any."""
        self._operator = operator
        self._location = location
        district = state.get("district")
        self._district = district if district in DISTRICTS else None
        seen = state.get("failures_seen")
        self._failures_seen: dict[str, str] = (
            {key: value for key, value in seen.items() if isinstance(value, str)}
            if isinstance(seen, dict)
            else {}
        )
        self._unknown_interval = UNKNOWN_DISTRICT_UPDATE_INTERVAL

    @property
    def state(self) -> dict[str, Any]:
        """Return the district and when each current failure was first seen."""
        return {"district": self._district, "failures_seen": self._failures_seen}

    async def async_update(self) -> Report:
        """Read the district's outages and relate them to the location."""
        district = self._district or await self._async_find_district()
        now = datetime.now(TIMEZONE).replace(microsecond=0)
        if district is None:
            next_update = self._unknown_interval
            self._unknown_interval = min(
                next_update * 2, UNKNOWN_DISTRICT_MAX_UPDATE_INTERVAL
            )
            return Report(
                outages=(),
                fetched_at=now,
                skipped=0,
                published=0,
                coverage=Coverage.UNKNOWN,
                next_update=next_update,
            )
        planned, failures = await self._operator.districts.async_get(district)
        matched = [
            MatchedOutage(_to_outage(outage, outage.windows, district), proximity)
            for outage in planned.outages
            if (proximity := classify_message(outage.message, self._location))
            is not None
        ]
        seen: dict[str, str] = {}
        for outage in failures.outages:
            if outage.removed:
                continue
            start = datetime.fromisoformat(
                self._failures_seen.get(outage.id, now.isoformat())
            )
            seen[outage.id] = start.isoformat()
            proximity = classify_message(outage.message, self._location)
            if proximity is None:
                continue
            # Still listed past its expected end, it goes on: until when is not
            # known.
            end = outage.expected_end
            window = TimeWindow(start, end if end is not None and end > now else None)
            matched.append(
                MatchedOutage(_to_outage(outage, (window,), district), proximity)
            )
        self._failures_seen = seen
        matched.sort(key=lambda item: (item.proximity.rank, item.outage.start))
        return Report(
            outages=tuple(matched),
            fetched_at=min(planned.fetched_at, failures.fetched_at),
            skipped=planned.skipped + failures.skipped,
            published=len(planned.outages) + len(failures.outages),
            area=Area(DISTRICTS[district], AreaKind.REGION),
            page=f"{SITE_URL}/index.php?rejon={district}",
            coverage=Coverage.SERVED,
        )

    async def _async_find_district(self) -> int | None:
        """Find the district whose outages name the place."""
        district = await self._async_search_district()
        if district is None:
            district = await self._async_scan_failures()
        self._district = district
        return district

    async def _async_search_district(self) -> int | None:
        """Find the district whose planned outages name the place, by search."""
        location = self._location
        client = self._operator.client
        for term in dict.fromkeys(filter(None, (location.city, location.commune))):
            if not any(
                self._names(label, term) for label in await client.async_search(term)
            ):
                continue
            for district in DISTRICTS:
                labels = await client.async_search(term, district)
                if any(self._names(label, term) for label in labels):
                    return district
        return None

    async def _async_scan_failures(self) -> int | None:
        """Find the district whose failures name the locality."""
        for district in DISTRICTS:
            failures = await self._operator.districts.async_get_list(
                district, OutageKind.FAILURE
            )
            if any(
                classify_message(outage.message, self._location) is not None
                for outage in failures.outages
            ):
                return district
        return None

    def _names(self, label: str, term: str) -> bool:
        """Return whether a planned outage names the locality, or its commune."""
        area, text = _label_parts(label)
        if term == self._location.city:
            return classify_message(text, self._location) is not None
        return term.casefold() in f"{area} {text}".casefold()


def _to_outage(
    outage: EneaOutage, windows: tuple[TimeWindow, ...], district: int
) -> Outage:
    return Outage(
        id=outage.id,
        uuid=outage.id,
        kind=outage.kind,
        type_code=outage.kind.value,
        region_id=str(district),
        region_name=outage.area or None,
        description=outage.message,
        windows=windows,
        revoked=outage.cancelled,
        revocation_reason=None,
        addresses=(),
        area=(),
        created_at=None,
        updated_at=None,
    )
