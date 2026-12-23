"""Interpretation of the free-text house number lists published by operators.

The feeds list affected house numbers as free text. Most of it is a plain
comma-separated list (``"33, 33b, 34"``), but a sizeable share is prose::

    1 C, 1 E, 20, 22
    1 3 19-24
    K/520, K/526 B, 16/A, 45 /4
    (posesje od nr 1 do 27 oraz posesja nr 40)
    (nr parzyste od 2 do 18
    Od 32 do końca
    (posesja nr 1 - firma KIKIN)
    Krótka 21 C, 21 A, dz.33/26 i dz.33/25
    (wieś i kolonia)

An empty list means the whole street (or locality) is affected. Parsing is
deliberately generous: every number in the text is taken to be affected, so
commentary costs at worst a false alarm, never a missed outage. Plots
(``dz. 24/35``), stations, circuits and cable joints (``ZK 1/2/2/1``) are no
house numbers but may be any house: where a list names nothing else, a house
is uncertain.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Self

_MAX_HOUSE_NUMBER = 1_000_000

_DASHES = str.maketrans(dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-"))

_LONE_LETTER = r"(?![a-ząćęłńóśźż])"

_PARITY = r"(?P<parity>(?:nie)?parzyst[a-ząćęłńóśźż]*)"
_BOUNDS = (
    r"(?:(?:nr|numery)\.?\s*:?\s*)?"
    r"(?:od\s+)?(?:(?:nr|numeru)\.?\s*)?"
    rf"(?P<first>\d+)\s?[a-z]?{_LONE_LETTER}"
    r"\s*(?:-|do\s+(?:(?:nr|numeru)\.?\s*)?)\s*"
    rf"(?P<last>\d+)\s?[a-z]?{_LONE_LETTER}"
)
# The side of the street is written either before the ranges ("nr parzyste
# od 2 do 18") or after them ("2-34 parzyste 1-15 nieparzyste").
_RANGE_PARITY_BEFORE = re.compile(rf"(?:{_PARITY}\s+)?{_BOUNDS}")
_RANGE_PARITY_AFTER = re.compile(rf"{_BOUNDS}(?:\s*\(?\s*{_PARITY})?")
# "od 32 do końca": from a number to the end of the street.
_TO_THE_END = re.compile(
    rf"(?:{_PARITY}\s+)?(?:od\s+)?(?:(?:nr|numeru)\.?\s*)?"
    rf"(?P<first>\d+)\s?[a-z]?{_LONE_LETTER}\s*do\s+ko[nń]ca"
)
_FIRST_DIGIT = re.compile(r"\d")
# A number with an optional letter suffix ("12a", "11aa", or "12 a" for the
# letters a-h only, so that conjunctions such as "1 i 1A" stay apart) and an
# optional slash part ("2/4", "45 /4", "16/A"). A number may follow a letter
# and a slash ("K/520") but not a number and a slash: that is a slash part.
_SINGLE = re.compile(
    r"(?<!\d)(?<!\d/)(?<!\d\s/)"
    r"(?P<number>\d+"
    rf"(?:[a-z]{{1,2}}{_LONE_LETTER}|\s[a-h]{_LONE_LETTER})?"
    rf"(?:\s?/\s?(?:\d+[a-z]?{_LONE_LETTER}|[a-z]{_LONE_LETTER}))?"
    r")(?!\d)"
)
# "7 M", "526 B": a capital letter written apart from its number belongs to
# it. I, W and Z are words in texts written in capitals.
_LETTER_SUFFIX = re.compile(r"(\d)\s+([A-HJ-VXYĄĆĘŁŃÓŚŹŻ])(?!\w)")
_PLOT = re.compile(
    r"\b(?:dz|dzia[lł]k\w*)\b\.?\s*(?:(?:o\s+)?(?:nr|numer\w*)\.?\s*:?\s*)?"
    r"(?P<number>\d+(?:\s*/\s*\d+)?)?"
)
_NETWORK_ELEMENT = re.compile(
    r"\b(?:stacj\w*|obw[oó]d\w*|z[lł][aą]cz\w*|zk)\b(?:\s+kablow\w*)?"
    r"\s*(?:(?:nr|numer\w*)\.?\s*:?\s*)?(?:[a-z]*\d[\w/]*)?"
)
_PARITY_ONLY = re.compile(r"\b(?P<parity>(?:nie)?parzyst[a-ząćęłńóśźż]*)")
_FILLER = re.compile(
    r"\b(?:posesj\w*|blok\w*|budyn\w*|nr|numer\w*|oraz|i|od|do|lokal\w*)\b"
)
# Punctuation, except slashes inside unparsed tokens such as "1/2/2/1".
_NON_WORD = re.compile(r"[^\w/]+|_+|(?<!\d)/|/(?!\d)")
_WHOLE = re.compile(r"(?:cał|wszystk)[a-ząćęłńóśźż]*(?:\s+[a-ząćęłńóśźż]+)?")
_LEADING_NUMBER = re.compile(r"\d+")
_WHITESPACE = re.compile(r"\s+")
_SLASH_LETTER = re.compile(r"(?<=\d)/(?=[a-z]$)")


class Parity(StrEnum):
    """Which house numbers of a range are meant."""

    ANY = "any"
    EVEN = "even"
    ODD = "odd"

    @classmethod
    def from_word(cls, word: str | None) -> Self:
        """Interpret a Polish parity word such as "parzyste" or "nieparzystych"."""
        if not word:
            return cls(cls.ANY)
        return cls(cls.ODD) if word.startswith("nie") else cls(cls.EVEN)

    def admits(self, number: int) -> bool:
        """Return whether ``number`` has this parity."""
        if self is Parity.ANY:
            return True
        return (number % 2 == 0) is (self is Parity.EVEN)


class NumberMatch(StrEnum):
    """How a house number relates to a published list."""

    LISTED = "listed"
    """The number is listed explicitly or falls into a listed range."""

    NOT_LISTED = "not_listed"
    """The list names house numbers and this one is not among them."""

    ALL = "all"
    """No house numbers are listed: the whole street or locality is affected."""

    UNKNOWN = "unknown"
    """The list cannot tell: it is prose without numbers (most likely all), or
    it names only plots or network elements, which may be any house."""


@dataclass(frozen=True, slots=True)
class HouseNumberRange:
    """An inclusive range of house numbers, optionally one side of the street."""

    first: int
    last: int
    parity: Parity = Parity.ANY

    def __contains__(self, number: object) -> bool:
        """Return whether ``number`` (the numeric part of an address) is covered."""
        if not isinstance(number, int):
            return False
        return self.first <= number <= self.last and self.parity.admits(number)


def normalize_house_number(value: str) -> str:
    """Normalize a house number for comparison.

    ``"12 A"`` and ``"12/A"`` both become ``"12a"``; ``"2 / 4"`` becomes ``"2/4"``.
    """
    return _SLASH_LETTER.sub("", _WHITESPACE.sub("", value).casefold())


def _range_pattern(text: str) -> re.Pattern[str]:
    parity = _PARITY_ONLY.search(text)
    digit = _FIRST_DIGIT.search(text)
    if parity and digit and digit.start() < parity.start():
        return _RANGE_PARITY_AFTER
    return _RANGE_PARITY_BEFORE


def _numeric_part(value: str) -> int | None:
    match = _LEADING_NUMBER.match(value)
    return int(match.group()) if match else None


@dataclass(frozen=True, slots=True)
class HouseNumbers:
    """The house numbers an outage affects on one street or in one locality."""

    raw: str
    numbers: frozenset[str]
    """Explicitly listed numbers, normalized with :func:`normalize_house_number`."""

    ranges: tuple[HouseNumberRange, ...]
    plots: frozenset[str]
    """Numbers of the plots named, e.g. ``"24/35"``; a plot may hold any house."""

    vague: bool
    """Stations, circuits, cable joints or unnumbered plots were named."""

    remainder: str
    """Text left after extracting numbers and filler words, for diagnostics."""

    @classmethod
    def parse(cls, raw: str | None) -> Self:
        """Interpret a published list of house numbers."""
        raw = (raw or "").strip()
        text = _LETTER_SUFFIX.sub(r"\1\2", raw).casefold().translate(_DASHES)
        ranges: list[HouseNumberRange] = []
        plots: set[str] = set()
        elements = [match.group() for match in _NETWORK_ELEMENT.finditer(text)]
        text = _NETWORK_ELEMENT.sub(" ", text)

        def take_plot(match: re.Match[str]) -> str:
            if match["number"]:
                plots.add(normalize_house_number(match["number"]))
            else:
                elements.append(match.group())
            return " "

        text = _PLOT.sub(take_plot, text)

        def take_range(match: re.Match[str]) -> str:
            first, last = int(match["first"]), int(match["last"])
            if first > last:
                first, last = last, first
            ranges.append(
                HouseNumberRange(first, last, Parity.from_word(match["parity"]))
            )
            return " "

        def take_open_range(match: re.Match[str]) -> str:
            ranges.append(
                HouseNumberRange(
                    int(match["first"]),
                    _MAX_HOUSE_NUMBER,
                    Parity.from_word(match["parity"]),
                )
            )
            return " "

        text = _TO_THE_END.sub(take_open_range, text)
        text = _range_pattern(text).sub(take_range, text)
        numbers = frozenset(
            normalize_house_number(match["number"]) for match in _SINGLE.finditer(text)
        )
        text = _SINGLE.sub(" ", text)

        # "strona parzysta" / "nr nieparzyste" without bounds: one whole side.
        def take_side(match: re.Match[str]) -> str:
            ranges.append(
                HouseNumberRange(
                    0, _MAX_HOUSE_NUMBER, Parity.from_word(match["parity"])
                )
            )
            return " "

        text = _PARITY_ONLY.sub(take_side, text)
        remainder = " ".join(_NON_WORD.sub(" ", _FILLER.sub(" ", text)).split())
        if not numbers and not ranges and _WHOLE.fullmatch(remainder):
            remainder = ""  # "cała", "całość", "wszystkie numery": everything
        if elements:
            remainder = " ".join([remainder, *elements]).strip()
        return cls(
            raw=raw,
            numbers=numbers,
            ranges=tuple(ranges),
            plots=frozenset(plots),
            vague=bool(elements),
            remainder=remainder,
        )

    @property
    def is_unrestricted(self) -> bool:
        """Return whether no house numbers are given, i.e. everything is affected."""
        return not (self.numbers or self.ranges or self.plots or self.vague)

    def names_plot(self, plot: str | None) -> bool:
        """Return whether the plot, e.g. ``"24/35"``, is named."""
        return plot is not None and normalize_house_number(plot) in self.plots

    def match(self, house_number: str | None, plot: str | None = None) -> NumberMatch:
        """Check whether a house number, or the plot under it, is affected.

        Without a house number (a street- or locality-wide configuration) a
        list that names specific numbers yields ``NOT_LISTED``: only part of
        the street is affected.
        """
        if self.is_unrestricted:
            return NumberMatch.UNKNOWN if self.remainder else NumberMatch.ALL
        if self.names_plot(plot):
            return NumberMatch.LISTED
        if house_number is None:
            return NumberMatch.NOT_LISTED
        normalized = normalize_house_number(house_number)
        numeric = _numeric_part(normalized)
        if normalized in self.numbers or (
            numeric is not None and any(numeric in r for r in self.ranges)
        ):
            return NumberMatch.LISTED
        if not self.numbers and not self.ranges:
            return NumberMatch.UNKNOWN
        return NumberMatch.NOT_LISTED
