"""How an outage relates to a watched location, for every operator.

Each operator decides the relation from what it publishes; the scale and the
location are shared, and so is what the options report.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Final

from .house_numbers import HouseNumbers, NumberMatch
from .models import Outage


class Proximity(StrEnum):
    """How an outage relates to a location, from most to least specific."""

    ADDRESS = "address"
    """The house number is listed or falls into a listed range."""

    STREET = "street"
    """The whole street is affected."""

    LOCALITY = "locality"
    """The whole locality is affected."""

    UNCERTAIN = "uncertain"
    """Listed in a way that cannot be interpreted reliably (prose instead of
    numbers, or house numbers given without the street)."""

    SAME_STREET = "same_street"
    """Other house numbers on the same street."""

    SAME_LOCALITY = "same_locality"
    """Other streets of the same locality."""

    SAME_COMMUNE = "same_commune"
    """Other localities of the same commune (gmina)."""

    @property
    def affects_location(self) -> bool:
        """Return whether the location itself is (or may be) without power."""
        return self in _AFFECTING

    @property
    def rank(self) -> int:
        """Return the position in specificity order; lower is more specific."""
        return _ORDER.index(self)


_ORDER = tuple(Proximity)
_AFFECTING = frozenset(
    {Proximity.ADDRESS, Proximity.STREET, Proximity.LOCALITY, Proximity.UNCERTAIN}
)


class Scope(StrEnum):
    """How far from the location outages are reported."""

    ADDRESS = "address"
    STREET = "street"
    LOCALITY = "locality"
    COMMUNE = "commune"


_SCOPE_REACH = {
    Scope.ADDRESS: (),
    Scope.STREET: (Proximity.SAME_STREET,),
    Scope.LOCALITY: (Proximity.SAME_STREET, Proximity.SAME_LOCALITY),
    Scope.COMMUNE: (
        Proximity.SAME_STREET,
        Proximity.SAME_LOCALITY,
        Proximity.SAME_COMMUNE,
    ),
}


def reported_proximities(
    scope: Scope, *, include_uncertain: bool
) -> frozenset[Proximity]:
    """Return the proximities worth reporting for a scope."""
    reported = {Proximity.ADDRESS, Proximity.STREET, Proximity.LOCALITY}
    if include_uncertain:
        reported.add(Proximity.UNCERTAIN)
    reported.update(_SCOPE_REACH[scope])
    return frozenset(reported)


@dataclass(frozen=True, slots=True)
class Location:
    """A place to watch, identified by TERYT codes."""

    city: str
    city_id: str | None
    commune_id: str | None = None
    street: str | None = None
    street_id: str | None = None
    house_number: str | None = None
    plot: str | None = None
    """The number of the plot under the house, or of a plot watched without
    an address, e.g. ``"24/35"``."""

    plot_id: str | None = None
    """The plot's full identifier, with its precinct: ``"141207_5.0015.83"``."""

    commune: str | None = None
    """The commune's name, e.g. ``"Halinów"``."""

    latitude: float | None = None
    longitude: float | None = None
    """Where the address point is; never sent to an operator."""


ON_STREET = {
    NumberMatch.LISTED: Proximity.ADDRESS,
    NumberMatch.ALL: Proximity.STREET,
    NumberMatch.UNKNOWN: Proximity.UNCERTAIN,
    NumberMatch.NOT_LISTED: Proximity.SAME_STREET,
}


_NAME_PREFIX: Final = re.compile(
    r"^(?:ul|ulica|al|aleja|aleje|pl|plac|os|osiedle|skwer|rondo|bulwar|obręb)\.?$"
)


def _words(name: str | None) -> list[str]:
    words = (name or "").casefold().replace("-", " ").split()
    while words and _NAME_PREFIX.match(words[0]):
        words.pop(0)
    return words


def same_name(first: str | None, second: str | None) -> bool:
    """Compare names of localities or communes, as written by different sources."""
    return bool(first and second) and _words(first) == _words(second)


def same_street(first: str | None, second: str | None) -> bool:
    """Compare street names, one perhaps without the first name or title.

    An operator may write ``Józefa Piłsudskiego`` or ``al. Piłsudskiego``
    where the address register has ``Piłsudskiego``, or the other way round.
    """
    one, other = _words(first), _words(second)
    if not one or not other:
        return False
    shorter, longer = sorted((one, other), key=len)
    return longer[-len(shorter) :] == shorter


_LOCALITY_WIDE = {
    NumberMatch.ALL: Proximity.LOCALITY,
    NumberMatch.UNKNOWN: Proximity.UNCERTAIN,
    NumberMatch.NOT_LISTED: Proximity.SAME_LOCALITY,
}
_PLOT_ON_A_STREET = {
    NumberMatch.ALL: Proximity.UNCERTAIN,
    NumberMatch.UNKNOWN: Proximity.UNCERTAIN,
    NumberMatch.NOT_LISTED: Proximity.SAME_LOCALITY,
}


def relate_listing(
    numbers: HouseNumbers,
    location: Location,
    *,
    street_named: bool,
    on_watched_street: bool,
    plot_named: bool,
) -> Proximity:
    """Relate what an outage lists in the watched locality to the location.

    ``numbers`` are listed on a street when ``street_named``, else in the
    locality itself; ``plot_named`` tells whether they name the location's
    plot, which each operator writes its own way.
    """
    if location.house_number is None and location.plot is None:
        return _relate_to_area(
            numbers,
            location,
            street_named=street_named,
            on_watched_street=on_watched_street,
        )
    found = NumberMatch.LISTED if plot_named else numbers.match(location.house_number)
    if location.house_number is None:
        # A plot watched without an address: its street is not known, so a
        # whole street may be its own.
        if found is NumberMatch.LISTED:
            return Proximity.ADDRESS
        return (_PLOT_ON_A_STREET if street_named else _LOCALITY_WIDE)[found]
    if not street_named:
        if found is NumberMatch.LISTED:
            # Numbers without a street are only certain where there are no
            # streets at all, or for the plot under the house.
            certain = location.street is None or plot_named
            return Proximity.ADDRESS if certain else Proximity.UNCERTAIN
        return _LOCALITY_WIDE[found]
    return ON_STREET[found] if on_watched_street else Proximity.SAME_LOCALITY


def _relate_to_area(
    numbers: HouseNumbers,
    location: Location,
    *,
    street_named: bool,
    on_watched_street: bool,
) -> Proximity:
    """Relate a listing to a whole street or locality watched.

    Without a house number the watched place is the whole street or locality,
    so an outage of any house in it affects the place itself, as ``address``.
    An outage of all of it keeps ``street`` or ``locality``, which say so.
    """
    whole = numbers.match(None) is NumberMatch.ALL
    if not street_named:
        if whole:
            return Proximity.LOCALITY
        # Houses named without a street are in the watched locality for
        # sure, but on the watched street only perhaps.
        return Proximity.ADDRESS if location.street is None else Proximity.UNCERTAIN
    if location.street is None or on_watched_street:
        return Proximity.STREET if whole else Proximity.ADDRESS
    return Proximity.SAME_LOCALITY


@dataclass(frozen=True, slots=True)
class MatchedOutage:
    """An outage together with how it relates to the watched location."""

    outage: Outage
    proximity: Proximity
