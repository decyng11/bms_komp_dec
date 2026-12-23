"""Reading PGE Dystrybucja's outage feed into the shared model.

Each entry of the feed names the affected localities and streets with their
TERYT codes, and the affected houses as free text. Times are naive local
timestamps such as ``2026-11-30 07:52:48``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final

from ...const import TIMEZONE
from ...house_numbers import HouseNumbers
from ...models import InvalidOutageError, Outage, OutageAddress, OutageKind, TimeWindow

_TIME_FORMAT: Final = "%Y-%m-%d %H:%M:%S"

_KIND_BY_CODE: Final[dict[object, OutageKind]] = {
    1: OutageKind.FAILURE,
    2: OutageKind.PLANNED,
}


def parse_time(value: object) -> datetime | None:
    """Parse a naive local timestamp of the feed into an aware datetime."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise InvalidOutageError(f"expected a timestamp, got {value!r}")
    try:
        return datetime.strptime(value, _TIME_FORMAT).replace(tzinfo=TIMEZONE)
    except ValueError as err:
        raise InvalidOutageError(f"unrecognized timestamp {value!r}") from err


def kind_from_code(code: object) -> OutageKind:
    """Map the numeric ``type`` of the feed."""
    return _KIND_BY_CODE.get(code, OutageKind.UNKNOWN)


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _code(value: object, width: int) -> str | None:
    """Normalize a TERYT code, which may come zero-padded or not."""
    text = _text(value)
    return text.zfill(width) if text and text.isdigit() else text


def parse_address(data: Mapping[str, Any]) -> OutageAddress:
    """Read one element of an entry's ``addresses``."""
    teryt = data.get("teryt") or {}
    city = _text(teryt.get("cityName"))
    if city is None:
        raise InvalidOutageError("address without a locality")
    return OutageAddress(
        city=city,
        city_id=_code(teryt.get("citySym"), 7),
        street=_text(teryt.get("streetName")),
        street_id=_code(teryt.get("streetSymUl"), 5),
        commune=_text(teryt.get("communeName")),
        commune_id=_code(teryt.get("communeCode"), 6),
        county=_text(teryt.get("countyName")),
        voivodeship=_text(teryt.get("voivodeshipName")),
        house_numbers=HouseNumbers.parse(data.get("numbers")),
    )


def parse_outage(data: Mapping[str, Any]) -> Outage:
    """Read one entry of the feed."""
    try:
        outage_id = str(int(data["id"]))
    except (KeyError, TypeError, ValueError) as err:
        raise InvalidOutageError("entry without a numeric id") from err
    region_id = _text(data.get("regionIdentifier"))
    if region_id is None:
        raise InvalidOutageError(f"entry {outage_id} without a region")

    windows = _parse_windows(data)
    if not windows:
        raise InvalidOutageError(f"entry {outage_id} without a start time")

    return Outage(
        id=outage_id,
        uuid=_text(data.get("uuid")),
        kind=kind_from_code(data.get("type")),
        type_code=data.get("type"),
        region_id=region_id,
        region_name=_text(data.get("regionName")),
        description=_text(data.get("description")) or "",
        windows=windows,
        revoked=bool(data.get("revoked")),
        revocation_reason=_text(data.get("revokedDescription")),
        addresses=tuple(
            parse_address(address) for address in data.get("addresses") or ()
        ),
        area=tuple(_parse_area(data.get("coordinates"))),
        created_at=parse_time(data.get("createdAt")),
        updated_at=parse_time(data.get("updatedAt")),
    )


def parse_entry(entry: object) -> Outage:
    """Read one entry of the feed, or raise InvalidOutageError."""
    if not isinstance(entry, Mapping):
        raise InvalidOutageError(f"expected an object, got {entry!r}")
    try:
        return parse_outage(entry)
    except InvalidOutageError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError) as err:
        # A change in the feed's format must cost one entry, not the update.
        raise InvalidOutageError(f"malformed entry: {err!r}") from err


def _parse_windows(data: Mapping[str, Any]) -> tuple[TimeWindow, ...]:
    ranges = data.get("dateRanges") or [
        {"startAt": data.get("startAt"), "stopAt": data.get("stopAt")}
    ]
    windows: list[TimeWindow] = []
    for item in ranges:
        start = parse_time(item.get("startAt"))
        if start is not None:
            windows.append(TimeWindow(start, parse_time(item.get("stopAt"))))
    return tuple(sorted(windows, key=lambda window: window.start))


def _parse_area(points: object) -> list[tuple[float, float]]:
    if not isinstance(points, list):
        return []
    area: list[tuple[float, float]] = []
    for point in points:
        try:
            area.append((float(point["latitude"]), float(point["longitude"])))
        except (KeyError, TypeError, ValueError):
            continue
    return area
