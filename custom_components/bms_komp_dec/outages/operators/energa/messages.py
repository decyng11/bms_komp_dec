"""Where an Energa Operator outage is: its text, read place by place.

Energa writes the affected places from its records, always the same way: a
locality, then ``ulica`` or ``ulice`` and its streets, each with its houses,
or the houses right after the locality where it has no streets. Places are
separated by commas, and so are house numbers:
``Droszew ulica Kościelna 11, 14, Gałązki Wielkie 4, od 7 do 10``. A place
written without numbers is affected as a whole. Plots carry their precinct,
``0008.78/1``, and ``b.d.`` is a house without a number.

A name in a list of streets may also be the next locality, one without
streets; nothing in the text tells them apart, so it is read as either.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
import re
from typing import Final

from ...house_numbers import HouseNumbers
from ...matching import Location, Proximity, relate_listing, same_name, same_street
from ...plots import precinct_of

_ITEMS: Final = re.compile(r"\s*,\s*")
_STREETS: Final = re.compile(
    r"^(?P<locality>.+?)\s+(?P<keyword>ulica|ulice)\s+(?P<rest>.+)$"
)
_PRECINCT_PLOT: Final = re.compile(
    r"(?<![\d.])(?P<precinct>\d{4})\.(?:AR_\d+\.)?(?P<number>\d+(?:/\d+)?)"
)
_NO_NUMBER: Final = frozenset({"b.d.", "b.d", "bd"})
# "Nowy Duninów-319/8": a plot of the precinct named before the dash.
_NAMED_PRECINCT: Final = re.compile(r"(?<=[^\W\d_])-+(?=\d)")
_LEADING_MARK: Final = re.compile(r"(?<!\w)[.*-]+(?=\d)")
_JOINED_PLOT: Final = re.compile(r"\bdz\.?(?=\d)", re.IGNORECASE)
_PLOT_WORD: Final = re.compile(r"^dz\.?(?:\d|$)", re.IGNORECASE)
_NAME_WORD: Final = re.compile(r"^[^\W\d_][^\W\d_]{2,}")


@dataclass(frozen=True, slots=True)
class EnergaPlace:
    """A locality, or a street of one, and the houses affected in it."""

    locality: str
    street: str | None
    numbers: HouseNumbers
    plots: frozenset[tuple[str, str]]
    """Plots as ``(precinct, number)``, e.g. ``("0008", "78/1")``."""

    among_streets: bool = False
    """Listed among streets, so possibly a locality without streets."""


def parse_message(message: str) -> tuple[EnergaPlace, ...]:
    """Read the places of an outage from its text."""
    drafts: list[tuple[str, str | None, list[str], bool]] = []
    plural = False
    for item in _ITEMS.split(" ".join(message.split()).rstrip(" .")):
        if not item:
            continue
        if found := _STREETS.match(item):
            street, numbers = _split(found["rest"])
            drafts.append((found["locality"], street or None, [numbers], False))
            plural = found["keyword"] == "ulice"
            continue
        name, numbers = _split(item)
        if not name:
            if drafts:
                drafts[-1][2].append(numbers)
            continue
        if drafts and drafts[-1][1] is not None and plural:
            drafts.append((drafts[-1][0], name, [numbers], True))
        else:
            drafts.append((name, None, [numbers], False))
            plural = False
    return tuple(
        _place(
            locality,
            street,
            ", ".join(filter(None, numbers)),
            among_streets=among_streets,
        )
        for locality, street, numbers, among_streets in drafts
    )


def _split(item: str) -> tuple[str, str]:
    """Split ``"3 Maja 2, 4"``-like text into the name and its numbers."""
    item = _NAMED_PRECINCT.sub(" dz. ", _LEADING_MARK.sub("", item))
    words = item.split()
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else ""
        named = following[:1].isupper() and _NAME_WORD.match(following)
        if (
            word.casefold() in _NO_NUMBER
            or _PLOT_WORD.match(word)
            or (word.casefold() == "od" and following[:1].isdigit())
            or (word[:1].isdigit() and not named)
        ):
            return " ".join(words[:index]), " ".join(words[index:])
    return item.strip(), ""


def _place(
    locality: str, street: str | None, numbers: str, *, among_streets: bool
) -> EnergaPlace:
    plots = frozenset(
        (match["precinct"], match["number"])
        for match in _PRECINCT_PLOT.finditer(numbers)
    )
    # Written as plots, they are read as plots: never as house numbers.
    text = _PRECINCT_PLOT.sub(lambda match: f"dz. {match['number']}", numbers)
    text = _JOINED_PLOT.sub("dz. ", text)
    return EnergaPlace(
        locality=locality.strip(),
        street=street.strip() if street else None,
        numbers=HouseNumbers.parse(text),
        plots=plots,
        among_streets=among_streets,
    )


def relate_places(
    places: Iterable[EnergaPlace], location: Location
) -> Proximity | None:
    """Return the most specific relation of the places to the location."""
    found = [
        proximity
        for place in places
        if (proximity := relate_place(place, location)) is not None
    ]
    return min(found, key=lambda proximity: proximity.rank, default=None)


def relate_place(place: EnergaPlace, location: Location) -> Proximity | None:
    """Relate one place to the location; ``None`` if in another locality."""
    if same_name(place.locality, location.city):
        street = place.street
    elif place.among_streets and same_name(place.street, location.city):
        street = None
        place = replace(place, locality=location.city, street=None)
    else:
        return None
    return relate_listing(
        place.numbers,
        location,
        street_named=street is not None,
        on_watched_street=same_street(street, location.street),
        plot_named=_names_plot(place, location),
    )


def _names_plot(place: EnergaPlace, location: Location) -> bool:
    """Return whether the place names the location's plot, in its precinct."""
    if location.plot is None:
        return False
    precinct = precinct_of(location.plot_id) if location.plot_id else None
    if precinct is not None and place.plots:
        return (precinct, location.plot) in place.plots
    return place.numbers.names_plot(location.plot)
