"""The outage model shared by every distribution system operator.

Each operator's module reads its own publications into these classes;
matching, the coordinator and the entities only know these.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .house_numbers import HouseNumbers


class InvalidOutageError(ValueError):
    """A published outage lacks data needed to interpret it."""


class OutageKind(StrEnum):
    """What caused an outage."""

    PLANNED = "planned"
    FAILURE = "failure"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """One continuous period without power."""

    start: datetime
    end: datetime | None
    """Expected end; for failures an estimate that may move."""

    def contains(self, moment: datetime) -> bool:
        """Return whether ``moment`` falls into this window."""
        return self.start <= moment and (self.end is None or moment < self.end)

    def has_ended(self, moment: datetime) -> bool:
        """Return whether the window is over at ``moment``."""
        return self.end is not None and self.end <= moment


@dataclass(frozen=True, slots=True)
class OutageAddress:
    """A street, or a whole locality, affected by an outage."""

    city: str
    city_id: str | None
    """TERYT SIMC identifier of the locality."""

    street: str | None
    street_id: str | None
    """TERYT ULIC identifier; it names a street *name*, so it is only unique
    together with :attr:`city_id`."""

    commune: str | None
    commune_id: str | None
    county: str | None
    voivodeship: str | None
    house_numbers: HouseNumbers


@dataclass(frozen=True, slots=True)
class Outage:
    """One published outage, planned or a failure."""

    id: str
    """The operator's identifier, unique among its outages."""

    uuid: str | None
    kind: OutageKind
    type_code: object
    region_id: str
    region_name: str | None
    description: str
    windows: tuple[TimeWindow, ...]
    """Non-empty and sorted by start."""

    revoked: bool
    revocation_reason: str | None
    addresses: tuple[OutageAddress, ...]
    area: tuple[tuple[float, float], ...]
    """Rough outline as ``(latitude, longitude)`` pairs; not reliable enough
    to decide whether an address is affected."""

    created_at: datetime | None
    updated_at: datetime | None

    @property
    def start(self) -> datetime:
        """Start of the first window."""
        return self.windows[0].start

    @property
    def end(self) -> datetime | None:
        """End of the last window, if known."""
        return self.windows[-1].end

    def is_active(self, moment: datetime) -> bool:
        """Return whether power is off at ``moment`` because of this outage."""
        return not self.revoked and any(w.contains(moment) for w in self.windows)

    def has_ended(self, moment: datetime) -> bool:
        """Return whether all windows are over at ``moment``."""
        return all(window.has_ended(moment) for window in self.windows)

    def current_or_next_window(self, moment: datetime) -> TimeWindow | None:
        """Return the window in progress at ``moment``, else the next one."""
        return next((w for w in self.windows if not w.has_ended(moment)), None)
