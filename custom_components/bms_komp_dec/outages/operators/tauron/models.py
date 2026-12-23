"""Data model of the TAURON Dystrybucja outage service.

The service is the JSON API behind tauron-dystrybucja.pl/wylaczenia. It is
not documented. Its register of localities and streets covers the whole
country and carries their TERYT codes (SIMC, ULIC) next to TAURON's own
identifiers (GAID), which the outage search takes.

An outage comes as one item per time window: an outage with two windows is
two items with the same id. Times are in UTC. Where TAURON knows the houses
an outage affects, it lists their address points; the text of the outage
names the places either way.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
import logging
from typing import Any, Final, Self

from ...const import TIMEZONE
from ...models import InvalidOutageError, OutageKind, TimeWindow

_LOGGER = logging.getLogger(__name__)

NOT_SERVED: Final = 0
"""The area TAURON gives a place outside its distribution area."""

_KIND_BY_CODE: Final[dict[object, OutageKind]] = {
    1: OutageKind.PLANNED,
    2: OutageKind.FAILURE,
}


def parse_time(value: object) -> datetime | None:
    """Parse a timestamp of the service, such as ``2026-11-30T06:00:00Z``."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise InvalidOutageError(f"expected a timestamp, got {value!r}")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as err:
        raise InvalidOutageError(f"unrecognized timestamp {value!r}") from err
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(TIMEZONE)


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _code(value: object, width: int) -> str | None:
    """Normalize a TERYT code, which may come zero-padded or not."""
    text = _text(value)
    return text.zfill(width) if text and text.isdigit() else text


def _id(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return None


def _ids(value: object) -> frozenset[int]:
    if not isinstance(value, list):
        return frozenset()
    return frozenset(found for item in value if (found := _id(item)) is not None)


def _required_id(data: Mapping[str, Any], key: str) -> int:
    found = _id(data.get(key))
    if found is None:
        raise ValueError(f"{key} missing or not a number: {data.get(key)!r}")
    return found


@dataclass(frozen=True, slots=True)
class TauronCity:
    """A locality in TAURON's register."""

    gaid: int
    simc: str | None
    name: str
    commune: str | None
    county: str | None
    voivodeship: str | None
    commune_gaid: int
    county_gaid: int
    voivodeship_gaid: int

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Self:
        """Build from an answer of ``enum/geo/city``."""
        name = _text(data.get("Name"))
        if name is None:
            raise ValueError("locality without a name")
        return cls(
            gaid=_required_id(data, "GAID"),
            simc=_code(data.get("GUS"), 7),
            name=name,
            commune=_text(data.get("CommuneName")),
            county=_text(data.get("DistrictName")),
            voivodeship=_text(data.get("ProvinceName")),
            commune_gaid=_required_id(data, "OwnerGAID"),
            county_gaid=_required_id(data, "DistrictGAID"),
            voivodeship_gaid=_required_id(data, "ProvinceGAID"),
        )


@dataclass(frozen=True, slots=True)
class TauronStreet:
    """A street of a locality in TAURON's register."""

    gaid: int
    ulic: str | None
    name: str
    """The main part of the name, e.g. ``"Okrzei"``."""

    full_name: str
    """The name as written, e.g. ``"ul. Stefana Okrzei"``."""

    city_gaid: int

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Self:
        """Build from an answer of ``enum/geo/street``."""
        name = _text(data.get("Name"))
        if name is None:
            raise ValueError("street without a name")
        return cls(
            gaid=_required_id(data, "GAID"),
            ulic=_code(data.get("StreetGUS"), 5),
            name=name,
            full_name=_text(data.get("FullName")) or name,
            city_gaid=_required_id(data, "OwnerGAID"),
        )


@dataclass(frozen=True, slots=True)
class TauronOutage:
    """One published outage, planned or a failure, with all its windows."""

    id: str
    kind: OutageKind
    type_code: object
    windows: tuple[TimeWindow, ...]
    """Non-empty and sorted by start."""

    message: str
    """The affected places as free text, e.g. ``"Gliwice: Okrzei 6, 6 A."``."""

    active: bool
    address_point_ids: frozenset[int]
    """TAURON's ids of the affected houses; empty where it does not know them."""

    area_ids: frozenset[int]
    updated_at: datetime | None

    @property
    def start(self) -> datetime:
        """Start of the first window."""
        return self.windows[0].start

    @property
    def end(self) -> datetime | None:
        """End of the last window, if known."""
        return self.windows[-1].end

    def affects_address_point(self, address_point_id: int | None) -> bool:
        """Return whether TAURON lists the address point as affected."""
        return address_point_id is not None and (
            address_point_id in self.address_point_ids
        )

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Self:
        """Build from one item: the outage with a single window."""
        outage_id = _text(data.get("OutageId"))
        if outage_id is None:
            raise InvalidOutageError("item without an id")
        start = parse_time(data.get("StartDate"))
        if start is None:
            raise InvalidOutageError(f"outage {outage_id} without a start time")
        type_code = data.get("TypeId")
        return cls(
            id=outage_id,
            kind=_KIND_BY_CODE.get(type_code, OutageKind.UNKNOWN),
            type_code=type_code,
            windows=(TimeWindow(start, parse_time(data.get("EndDate"))),),
            message=_text(data.get("Message")) or "",
            active=data.get("IsActive") is not False,
            address_point_ids=_ids(data.get("AddressPointIds")),
            area_ids=_ids(data.get("IdsWWW")),
            updated_at=parse_time(data.get("Modified")),
        )

    def merge(self, other: Self) -> Self:
        """Combine two items of the same outage into one with both windows."""
        updated = [moment for moment in (self.updated_at, other.updated_at) if moment]
        return replace(
            self,
            windows=tuple(
                sorted({*self.windows, *other.windows}, key=lambda w: w.start)
            ),
            active=self.active or other.active,
            address_point_ids=self.address_point_ids | other.address_point_ids,
            area_ids=self.area_ids | other.area_ids,
            updated_at=max(updated, default=None),
        )


def parse_outages(items: Iterable[object]) -> tuple[tuple[TauronOutage, ...], int]:
    """Read outage items, joining the windows of each outage.

    Returns the outages sorted by start, and how many items could not be
    interpreted and were left out.
    """
    outages: dict[str, TauronOutage] = {}
    skipped = 0
    for item in items:
        try:
            outage = parse_item(item)
        except InvalidOutageError as err:
            skipped += 1
            _LOGGER.debug("Skipping outage item: %s", err)
            continue
        known = outages.get(outage.id)
        outages[outage.id] = known.merge(outage) if known else outage
    return tuple(sorted(outages.values(), key=lambda o: o.start)), skipped


def parse_item(item: object) -> TauronOutage:
    """Read one item, or raise InvalidOutageError."""
    if not isinstance(item, Mapping):
        raise InvalidOutageError(f"expected an object, got {item!r}")
    try:
        return TauronOutage.from_api(item)
    except InvalidOutageError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError) as err:
        raise InvalidOutageError(f"malformed item: {err!r}") from err


@dataclass(frozen=True, slots=True)
class TauronOutageList:
    """One answer of the outage search, for an address or a commune.

    The answer also says whether the address itself is affected
    (``OutageListType``), but that misses outages which list the address
    point, so it is not read.
    """

    outages: tuple[TauronOutage, ...]
    skipped: int
    """Items that could not be interpreted and were left out."""

    area_ids: frozenset[int]
    """TAURON's areas the place belongs to; only :data:`NOT_SERVED` outside."""

    address_point_id: int | None
    """TAURON's id of the address searched for, if it knows the house."""

    fetched_at: datetime

    @property
    def in_service_area(self) -> bool:
        """Return whether TAURON Dystrybucja serves the place."""
        return bool(self.area_ids - {NOT_SERVED})

    @classmethod
    def from_api(cls, data: Mapping[str, Any], fetched_at: datetime) -> Self:
        """Build from an answer of ``outages/address`` or ``outages/area``."""
        items = data.get("OutageItems") or []
        if not isinstance(items, list):
            raise TypeError(f"expected a list of items, got {type(items).__name__}")
        outages, skipped = parse_outages(items)
        point = data.get("AddressPoint")
        return cls(
            outages=outages,
            skipped=skipped,
            area_ids=_ids(data.get("IdsWWW")),
            address_point_id=(
                _id(point.get("AddressPointId")) if isinstance(point, Mapping) else None
            ),
            fetched_at=fetched_at,
        )
