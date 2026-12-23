"""Distribution system operators (OSD), one package per company.

Each package reads what its operator publishes and relates it to a watched
location. The rest of the integration talks to operators only through
:class:`Operator` and :class:`Watch`, and knows nothing of their feeds,
regions or texts. Nothing here depends on Home Assistant.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, ClassVar

from aiohttp import ClientSession

from ..matching import Location, MatchedOutage


class OperatorError(Exception):
    """The operator's outage service could not be used."""


class OperatorBlockedError(OperatorError):
    """The operator's service refused the request, most likely by bot protection."""


class Coverage(StrEnum):
    """Whether an operator delivers electricity to a location."""

    SERVED = "served"
    UNKNOWN = "unknown"
    """The operator cannot tell yet, e.g. before it learns the location's area."""

    NOT_SERVED = "not_served"


class AreaKind(StrEnum):
    """What an operator's areas are."""

    REGION = "region"
    COMMUNE = "commune"


@dataclass(frozen=True, slots=True)
class Area:
    """The operator's area serving a location."""

    name: str
    kind: AreaKind


@dataclass(frozen=True, slots=True)
class Report:
    """What one update found for a watched location."""

    outages: tuple[MatchedOutage, ...]
    """Every outage related to the location, whatever its proximity."""

    fetched_at: datetime
    skipped: int
    """Published outages that could not be interpreted."""

    published: int
    """Outages read to find these."""

    area: Area | None = None
    page: str | None = None
    """The operator's outages page with the location filled in, where it can be."""

    coverage: Coverage = Coverage.SERVED

    next_update: timedelta | None = None
    """When to update next, if not at the usual interval."""


class Watch(ABC):
    """One location watched at one operator."""

    @abstractmethod
    async def async_update(self) -> Report:
        """Fetch the outages and relate them to the location.

        Raises :class:`OperatorError` when the service cannot be used.
        """

    @property
    @abstractmethod
    def state(self) -> dict[str, Any]:
        """Return what to keep across restarts, as JSON."""


class Operator(ABC):
    """A distribution system operator and its outage service."""

    key: ClassVar[str]
    """Stored in the config entry, e.g. ``"pge"``."""

    name: ClassVar[str]
    outages_page: ClassVar[str]
    """Where people read the operator's outages."""

    def __init__(self, session: ClientSession, user_agent: str) -> None:
        """Initialize the operator with a shared aiohttp session."""
        self.session = session
        self.user_agent = user_agent

    @abstractmethod
    async def async_check(self) -> None:
        """Raise :class:`OperatorError` if the service cannot be used now."""

    async def async_serves(self, location: Location) -> bool | None:
        """Tell whether the operator serves the location, or None if unsure.

        Only suggests the operator to the user, who chooses.
        """
        return None

    @abstractmethod
    def watch(self, location: Location, state: Mapping[str, Any]) -> Watch:
        """Start watching a location, resuming from what was kept."""
