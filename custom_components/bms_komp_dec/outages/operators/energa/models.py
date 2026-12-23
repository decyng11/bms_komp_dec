"""Energa Operator's outages, as its service publishes them."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
import logging
import re
from typing import Any, Final

from ...const import TIMEZONE
from ...models import InvalidOutageError, OutageKind, TimeWindow
from .messages import EnergaPlace, parse_message

_LOGGER = logging.getLogger(__name__)

_KINDS: Final = {1: OutageKind.FAILURE, 2: OutageKind.PLANNED}
_COMMUNE_KIND: Final = re.compile(
    r"\s+(?:gmina (?:miejska|wiejska)"
    r"|obszar wiejski w gminie miejsko-wiejskiej"
    r"|miasto w gminie miejsko-wiejskiej)$"
)


@dataclass(frozen=True, slots=True)
class EnergaOutage:
    """One outage: its time, its commune and the places written in its text."""

    id: str
    kind: OutageKind
    type_code: object
    windows: tuple[TimeWindow, ...]
    message: str
    counties: frozenset[str]
    """TERYT codes of the counties, e.g. ``"0415"``."""

    communes: frozenset[str]
    """Names of the communes, without their kind, e.g. ``"Zławieś Wielka"``."""

    region_id: str
    region_name: str | None
    places: tuple[EnergaPlace, ...]


@dataclass(frozen=True, slots=True)
class EnergaFeed:
    """Every outage Energa publishes, as read at one moment."""

    outages: tuple[EnergaOutage, ...]
    skipped: int
    fetched_at: datetime
    version: str | None
    """The address of this version of the list, which changes with it."""


def commune_name(area: str) -> str:
    """Return a commune's name from Energa's ``"Toruń gmina miejska"``."""
    return _COMMUNE_KIND.sub("", " ".join(area.split()))


def _time(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise InvalidOutageError(f"expected a timestamp, got {value!r}")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as err:
        raise InvalidOutageError(f"unrecognized timestamp {value!r}") from err
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(TIMEZONE)


def _windows(data: Mapping[str, Any]) -> tuple[TimeWindow, ...]:
    hours = data.get("hours")
    if isinstance(hours, list) and hours:
        spans = [
            (item.get("fromDate"), item.get("toDate"))
            for item in hours
            if isinstance(item, Mapping)
        ]
    else:
        spans = [(data.get("startDate"), data.get("endDate"))]
    windows = [
        TimeWindow(_time(start), _time(end) if end else None) for start, end in spans
    ]
    if not windows:
        raise InvalidOutageError("no time given")
    return tuple(sorted(windows, key=lambda window: window.start))


def _kind(code: object) -> OutageKind:
    return (
        _KINDS.get(code, OutageKind.UNKNOWN)
        if isinstance(code, int)
        else OutageKind.UNKNOWN
    )


def parse_shutdown(data: object) -> EnergaOutage:
    """Read one outage of the list."""
    if not isinstance(data, Mapping):
        raise InvalidOutageError(f"expected an object, got {type(data).__name__}")
    guid = data.get("guid")
    message = data.get("message")
    if not isinstance(guid, str) or not guid or not isinstance(message, str):
        raise InvalidOutageError("an outage without its id or text")
    counties = data.get("counties") or []
    areas = data.get("areas") or []
    if not isinstance(counties, list) or not isinstance(areas, list):
        raise InvalidOutageError("unexpected counties or areas")
    region_name = data.get("regionName")
    return EnergaOutage(
        id=guid,
        kind=_kind(data.get("shutdownType")),
        type_code=data.get("shutdownType"),
        windows=_windows(data),
        message=" ".join(message.split()),
        counties=frozenset(
            f"{county:04d}" for county in counties if isinstance(county, int)
        ),
        communes=frozenset(
            commune_name(area) for area in areas if isinstance(area, str)
        ),
        region_id=str(data.get("regionId") or ""),
        region_name=region_name if isinstance(region_name, str) else None,
        places=parse_message(message),
    )


def parse_feed(
    document: object, fetched_at: datetime, version: str | None
) -> EnergaFeed:
    """Read the list, leaving out outages that cannot be interpreted."""
    try:
        shutdowns = document["document"]["payload"]["shutdowns"]  # type: ignore[index]
    except (KeyError, TypeError) as err:
        raise InvalidOutageError("no list of outages in the answer") from err
    if not isinstance(shutdowns, list):
        raise InvalidOutageError("no list of outages in the answer")
    outages, skipped = _parse_all(shutdowns)
    return EnergaFeed(outages, skipped, fetched_at, version)


def _parse_all(items: Iterable[object]) -> tuple[tuple[EnergaOutage, ...], int]:
    outages: list[EnergaOutage] = []
    skipped = 0
    for item in items:
        try:
            outages.append(parse_shutdown(item))
        except InvalidOutageError as err:
            skipped += 1
            _LOGGER.debug("Skipping outage: %s", err)
    outages.sort(key=lambda outage: outage.windows[0].start)
    return tuple(outages), skipped
