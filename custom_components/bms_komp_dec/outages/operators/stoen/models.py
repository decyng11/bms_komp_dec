"""Stoen Operator's outages, as its public API publishes them.

Planned outages list their streets and the houses on each as text
(``"4 - 10A, 15"``). Failures, on low- and high-voltage lines, list their
houses one by one and outline the area they cover; extensive failures only
outline it. Times are written in Warsaw's time, without a time zone.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any, Final

from ...const import TIMEZONE
from ...house_numbers import HouseNumbers
from ...models import InvalidOutageError, OutageKind, TimeWindow

_LOGGER = logging.getLogger(__name__)
_FAILURE: Final = "FAILURE"


@dataclass(frozen=True, slots=True)
class StoenStreet:
    """A street of an outage and the houses affected on it."""

    name: str
    numbers: HouseNumbers


@dataclass(frozen=True, slots=True)
class StoenOutage:
    """One outage in Warsaw."""

    id: str
    kind: OutageKind
    windows: tuple[TimeWindow, ...]
    streets: tuple[StoenStreet, ...]
    outline: tuple[tuple[float, float], ...]
    """The area it covers as ``(latitude, longitude)`` points, if given."""

    description: str


@dataclass(frozen=True, slots=True)
class StoenList:
    """Every outage Stoen publishes, as read at one moment."""

    outages: tuple[StoenOutage, ...]
    skipped: int
    fetched_at: datetime


def _time(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise InvalidOutageError(f"expected a time, got {value!r}")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as err:
        raise InvalidOutageError(f"unrecognized time {value!r}") from err
    if moment.tzinfo is None:
        return moment.replace(tzinfo=TIMEZONE)
    return moment.astimezone(TIMEZONE)


def _text(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _objects(value: object) -> list[Mapping[str, Any]]:
    """Return the objects in a list; none if it is not a list."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _outline(points: object) -> tuple[tuple[float, float], ...]:
    outline = []
    for point in _objects(points):
        latitude, longitude = point.get("lat"), point.get("lng")
        if isinstance(latitude, int | float) and isinstance(longitude, int | float):
            outline.append((float(latitude), float(longitude)))
    return tuple(outline)


def _id(data: Mapping[str, Any], *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, int | str) and str(value):
            return str(value)
    raise InvalidOutageError("an outage without its id")


def parse_planned(data: object) -> StoenOutage:
    """Read one planned outage."""
    if not isinstance(data, Mapping):
        raise InvalidOutageError(f"expected an object, got {type(data).__name__}")
    start, end = _time(data.get("outageStart")), _time(data.get("outageEnd"))
    if start is None:
        raise InvalidOutageError("a planned outage without its start")
    streets = tuple(
        StoenStreet(name, HouseNumbers.parse(_text(address.get("houseNumbers"))))
        for address in _objects(data.get("addresses"))
        if (name := _text(address.get("streetName")).removeprefix("ul.").strip())
    )
    return StoenOutage(
        id=f"planned-{_id(data, 'id')}",
        kind=OutageKind.PLANNED,
        windows=(TimeWindow(start, end),),
        streets=streets,
        outline=(),
        description=_text(data.get("comment")),
    )


def parse_failure(data: object, fetched_at: datetime) -> StoenOutage | None:
    """Read one failure; ``None`` for the planned outages listed with them.

    A failure without its start started, as far as is known, when read.
    """
    if not isinstance(data, Mapping):
        raise InvalidOutageError(f"expected an object, got {type(data).__name__}")
    kind = data.get("type")
    if kind is not None and kind != _FAILURE:
        return None
    start = _time(data.get("outageStart")) or fetched_at
    end = _time(data.get("outageEnd"))
    if end is None:
        try:
            end = _time(data.get("repairTime"))
        except InvalidOutageError:
            end = None
    houses: dict[str, list[str]] = {}
    for address in _objects(data.get("addressList") or data.get("addresses")):
        name = " ".join(
            filter(
                None,
                (_text(address.get("streetType")), _text(address.get("streetName"))),
            )
        )
        number = _text(address.get("residenceNumber") or address.get("houseNumbers"))
        if name:
            houses.setdefault(name, []).append(number)
    return StoenOutage(
        id=f"failure-{_id(data, 'reportId', 'id')}",
        kind=OutageKind.FAILURE,
        windows=(TimeWindow(start, end if end is not None and end > start else None),),
        streets=tuple(
            StoenStreet(name, HouseNumbers.parse(", ".join(filter(None, numbers))))
            for name, numbers in houses.items()
        ),
        outline=_outline(data.get("area") or data.get("points")),
        description=_text(data.get("description") or data.get("comment")),
    )


def parse_lists(
    planned: Iterable[object], failures: Iterable[object], fetched_at: datetime
) -> StoenList:
    """Read the planned outages and the failures, leaving out unreadable ones."""
    outages: dict[str, StoenOutage] = {}
    skipped = 0
    for item in planned:
        try:
            outage = parse_planned(item)
        except InvalidOutageError as err:
            skipped += 1
            _LOGGER.debug("Skipping planned outage: %s", err)
            continue
        outages[outage.id] = outage
    for item in failures:
        try:
            failure = parse_failure(item, fetched_at)
        except InvalidOutageError as err:
            skipped += 1
            _LOGGER.debug("Skipping failure: %s", err)
            continue
        if failure is not None:
            outages[failure.id] = failure
    ordered = sorted(outages.values(), key=lambda outage: outage.windows[0].start)
    return StoenList(tuple(ordered), skipped, fetched_at)
