"""Finding a watched place in an outage text written by hand.

The dispatchers of TAURON Dystrybucja and Enea Operator write the affected
places by hand, each region in its own way::

    Wyrzyki Dolne: Lipowa Od 2 do 20 oraz od 1 do 11, Polna 138.
    Wyrzyki Dolne ul. Krótka 15-19 i 14-18a, ul. Długa 27A, dz. nr 573/1.
    Brzozowo ulica Szkolna, Leśna
    Kępa Wielka od nr 27 do 48, 60A, od nr 62 do 72.
    Wyrzyki Górne: Polna, Krótka, Brzozowo: Szkolna.
    Kępa PODLESIE
    MIEJSCOWOŚCI KĘPA ULICE LEŚNA, POLNA

Rather than turn every text into a list of addresses, a text is searched
for one place: its locality, then its street, then the house numbers
written after the street. Plots, estates, hamlets and prose make the
result uncertain: a missed outage is worse than a false alarm.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
import re
from typing import Final
import unicodedata

from .house_numbers import HouseNumbers, NumberMatch
from .matching import ON_STREET, Location, Proximity

_SEPARATORS: Final = r"[\s\-\u2010-\u2015.]+"
_STREET_PREFIX: Final = re.compile(r"^(?:ul|al|pl|os)\.?\s+", re.IGNORECASE)
_TOKEN: Final = re.compile(r"\d+|[^\W\d_]+|[^\w\s]")
_NOT_A_NAME: Final = re.compile(
    r"od|do|nr|numer\w*|oraz|i|parzyst\w*|nieparzyst\w*|dz|dzialk\w*|konca"
    r"|posesj\w*|budyn\w*|blok\w*|lokal\w*|ul|ulic\w*|al|alej\w*|pl|plac"
    r"|miejscowos\w*|w|we|z|ze|na|przy"
)
_AREA: Final = re.compile(
    r"(?<![a-z])(?:osiedl\w*|os|przysiol\w*|koloni\w*|kierun\w*|okolic\w*"
    r"|czesc\w*|rejon\w*)(?![a-z])"
)
_TOWARDS: Final = re.compile(r"kierun\w*\W*$")
_STREET_KEYWORD: Final = re.compile(
    r"\b(?:ul|ulic\w*|al|alej\w*|pl|plac|miejscowo[sś]\w*|w|we)\b\.?:?", re.IGNORECASE
)
_CONNECTORS: Final = frozenset({"nad", "pod", "w", "z", "na", "przy", "i"})
_STREET_WORDS: Final = frozenset({"ul", "ulica", "ulice", "ulicy"})
_BEFORE_NAME: Final = re.compile(r"ul|ulic\w*|al|alej\w*|pl|plac")
# Names that start with a number: a day of a month, a year, an anniversary, a
# military unit ("3 Maja", "40 Lecia", "1 Pułku"), or an ordinal ("3-go Maja",
# "550-lecia").
_AFTER_NUMBER: Final = re.compile(
    r"stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|wrzesnia"
    r"|pazdziernika|listopada|grudnia|roku|lecia|lecie|pulku|dywizji|armii"
    r"|brygady|batalionu"
)
_ORDINAL: Final = re.compile(r"go|ego|ej|szy|gi|ci|ty|lecia|lecie")

_MAX_SUFFIX_LETTERS: Final = 2
_MAX_ABBREVIATION: Final = 3
_MIN_SURNAME: Final = 4
_SHORT_WORD: Final = 4


@cache
def _fold_char(char: str) -> str:
    folded = char.casefold().replace("ł", "l")
    return unicodedata.normalize("NFKD", folded)[:1] or char


def _fold(text: str) -> str:
    """Casefold and drop diacritics, one character for one."""
    return "".join(_fold_char(char) for char in text)


def _words(name: str) -> list[str]:
    return [word for word in re.split(_SEPARATORS, _fold(name)) if word]


def _pattern(name: str) -> re.Pattern[str] | None:
    if not (words := _words(name)):
        return None
    body = _SEPARATORS.join(re.escape(word) for word in words)
    return re.compile(rf"(?<![0-9a-z]){body}(?![0-9a-z])")


def _inflected_pattern(name: str) -> re.Pattern[str] | None:
    """Match a locality declined after "w": "w Nowym Targu" for "Nowy Targ"."""
    if not (words := _words(name)):
        return None
    stems = [
        re.escape(word[: max(3, len(word) - (2 if len(word) > _SHORT_WORD else 1))])
        + "[a-z]{0,4}"
        for word in words
    ]
    body = _SEPARATORS.join(stems)
    return re.compile(rf"(?<![0-9a-z])we?\s+{body}(?![0-9a-z])")


def _is_name(word: str) -> bool:
    return word[:1].isupper() and not _NOT_A_NAME.fullmatch(_fold(word))


def _numbered_name(tokens: list[re.Match[str]], index: int) -> bool:
    """Return whether the number at ``index`` surely begins a name."""
    after = [_fold(token.group()) for token in tokens[index + 1 : index + 3]]
    if after and _AFTER_NUMBER.fullmatch(after[0]):
        return True
    return after[:1] == ["-"] and len(after) > 1 and bool(_ORDINAL.fullmatch(after[1]))


def _locality_at(tokens: list[re.Match[str]], index: int) -> bool:
    """Return whether the name at ``index`` is a locality: "Kukki:", "Kukki ul."."""
    words = [token.group() for token in tokens[index:]]
    at = 0
    while (
        at < len(words)
        and words[at][:1].isupper()
        and not _BEFORE_NAME.fullmatch(_fold(words[at]))
    ):
        at += 1
    if words[at : at + 1] == [","]:
        at += 1
    return at < len(words) and (
        words[at] == ":" or bool(_BEFORE_NAME.fullmatch(_fold(words[at])))
    )


def _name_starts(text: str, start: int, end: int) -> tuple[int, ...]:
    """Return where the next street or locality name begins, or ``end``.

    A number before a name may begin it, as in "Lipowa 2, 3 Maja 5", or be
    the last house before the next place, as in "Lipowa 2, 74 Kukki 12".
    Where the text does not tell which, both places are returned.
    """
    # Whether a name is a locality may show only after it: "74 Kukki ul.".
    ahead = list(_TOKEN.finditer(text, start))
    tokens = [token for token in ahead if token.end() <= end]
    previous = ""
    for index, token in enumerate(tokens):
        value = token.group()
        if value.isdigit():
            if previous == "keyword" or _numbered_name(tokens, index):
                return (token.start(),)
            following = tokens[index + 1] if index + 1 < len(tokens) else None
            if (
                previous == "separator"
                and following is not None
                and len(following.group()) > _MAX_SUFFIX_LETTERS
                and _is_name(following.group())
                and "\n" not in text[token.end() : following.start()]
                and not _locality_at(ahead, index + 1)
            ):
                return (token.start(), following.start())
            previous = "digit"
        elif value[0].isalpha():
            suffix = (
                len(value) <= _MAX_SUFFIX_LETTERS
                and value.isupper()
                and previous == "digit"
            )
            if _is_name(value) and not suffix:
                return (token.start(),)
            previous = "keyword" if _BEFORE_NAME.fullmatch(_fold(value)) else "word"
        elif value in ",;:":
            previous = "separator"
    return (end,)


def _either(readings: Iterable[Proximity]) -> Proximity:
    """Combine the ways a text can be read.

    Where they disagree whether the location is affected, it is uncertain;
    otherwise the vaguest holds, as it is true of each.
    """
    found = set(readings)
    if len({proximity.affects_location for proximity in found}) > 1:
        return Proximity.UNCERTAIN
    return max(found, key=lambda proximity: proximity.rank)


def _house_numbers(text: str) -> HouseNumbers:
    return HouseNumbers.parse(_STREET_KEYWORD.sub(" ", text))


def _headings(text: str) -> list[int]:
    """Return where localities written as ``"Name:"`` begin."""
    found: list[int] = []
    for match in re.finditer(r"(?:^|(?<=[,;.\n]))[ \t]*([^,;.:\n]+?)[ \t]*:", text):
        words = match.group(1).split()
        while words and _fold(words[-1]) in _STREET_WORDS:
            words.pop()
        if (
            words
            and words[0][:1].isupper()
            and all(
                not any(char.isdigit() for char in word)
                and (word[:1].isupper() or word in _CONNECTORS)
                for word in words
            )
        ):
            found.append(match.start(1))
    return found


def _follows_a_place(tokens: list[re.Match[str]], index: int) -> bool:
    """Return whether a name may begin after the token at ``index``.

    Not after a word, as in "os. Leśne ul. Polna" or "ul. Krótka, ulica Polna",
    but after a house number's letter, as in "Lipowa 5c Kukki ul. Polna".
    """
    if index < 0:
        return True
    value = tokens[index].group()
    before = tokens[index - 1] if index > 0 else None
    if value == ".":
        return before is None or not (
            before.group().isalpha() and len(before.group()) <= _MAX_ABBREVIATION
        )
    if value[0].isalpha():
        return (
            before is not None
            and before.group().isdigit()
            and before.end() == tokens[index].start()
        )
    return True


def _localities_before_streets(text: str) -> list[tuple[int, int]]:
    """Return localities written before their streets: "Kukki ul. Polna".

    Each is given by where its name begins and where the text about the place
    before it ends: after the name, which may run into the street before it,
    as in "Lipowa Kukki ul. Polna". "Kukki, ulica Polna" is a locality too,
    but "Krótka, ul. Polna" may be one street after another.
    """
    tokens = list(_TOKEN.finditer(text))
    found: list[tuple[int, int]] = []
    for index, token in enumerate(tokens):
        keyword = _fold(token.group())
        if keyword not in _STREET_WORDS:
            continue
        last = index - 1
        if keyword != "ul" and last >= 0 and tokens[last].group() == ",":
            last -= 1
        first = last
        while first >= 0 and (
            _is_name(tokens[first].group())
            or (
                tokens[first].group() in _CONNECTORS
                and first > 0
                and _is_name(tokens[first - 1].group())
            )
        ):
            first -= 1
        if first < last and _follows_a_place(tokens, first):
            found.append((tokens[first + 1].start(), tokens[last].end()))
    return found


def _place_ends(text: str) -> list[tuple[int, int]]:
    """Return where each locality's name begins, and the text before it ends."""
    return [
        *((start, start) for start in _headings(text)),
        *_localities_before_streets(text),
    ]


def _on_street(numbers: HouseNumbers, location: Location) -> Proximity:
    if location.house_number is None:
        whole = numbers.match(None) is NumberMatch.ALL
        return Proximity.STREET if whole else Proximity.ADDRESS
    return ON_STREET[numbers.match(location.house_number, location.plot)]


@dataclass(frozen=True, slots=True)
class _Rest:
    """What a text says about a locality besides the watched street."""

    numbers: HouseNumbers
    """Numbers written right after the locality, before any name."""

    names_follow: bool
    """Streets, hamlets or other places are named."""

    area: bool
    """Estates, hamlets, parts or surroundings are spoken of."""

    @property
    def lists_houses(self) -> bool:
        """Return whether house numbers or plots are given."""
        numbers = self.numbers
        return bool(numbers.numbers or numbers.ranges or numbers.plots)

    @property
    def bare(self) -> bool:
        """Return whether the locality is named and nothing else."""
        return (
            self.numbers.is_unrestricted
            and not self.numbers.remainder
            and not (self.area or self.names_follow)
        )


def _on_watched_plot(rest: _Rest, numbers: HouseNumbers, plot: str) -> Proximity:
    """Relate a locality's text to a plot watched without an address.

    The plot's street is not known: only numbers that leave it out make an
    outage elsewhere in the locality.
    """
    if numbers.names_plot(plot):
        return Proximity.ADDRESS
    if rest.bare:
        return Proximity.LOCALITY
    specific = numbers.numbers or numbers.ranges or numbers.plots
    return (
        Proximity.SAME_LOCALITY if specific and not rest.area else Proximity.UNCERTAIN
    )


def _elsewhere(rest: _Rest, location: Location) -> Proximity:
    """Relate a locality whose text does not name the watched street."""
    if location.street is None and location.house_number is None:
        return Proximity.LOCALITY if rest.bare else Proximity.ADDRESS
    if rest.bare:
        return Proximity.LOCALITY
    # A plot is named within its precinct, which streets do not divide.
    if location.street is not None and not rest.numbers.names_plot(location.plot):
        named = rest.names_follow and not (rest.lists_houses or rest.area)
        return Proximity.SAME_LOCALITY if named else Proximity.UNCERTAIN
    match rest.numbers.match(location.house_number, location.plot):
        case NumberMatch.LISTED:
            return Proximity.ADDRESS
        case NumberMatch.NOT_LISTED if not (rest.area or rest.names_follow):
            return Proximity.SAME_LOCALITY
    return Proximity.UNCERTAIN


@dataclass(frozen=True, slots=True)
class _Search:
    """A text and what to look for in it."""

    text: str
    folded: str
    location: Location
    streets: tuple[list[re.Pattern[str]], list[re.Pattern[str]]]
    """Patterns of the watched street, then fallbacks by its surname."""

    def in_locality(self, start: int, end: int) -> Proximity:
        """Relate the part of the text about the watched locality."""
        text = self.text
        if self.location.street is not None:
            for patterns in self.streets:
                found = [
                    _either(
                        _on_street(
                            _house_numbers(text[match.end() : stop]), self.location
                        )
                        for stop in _name_starts(text, match.end(), end)
                    )
                    for pattern in patterns
                    for match in pattern.finditer(self.folded, start, end)
                ]
                if found:
                    return min(found, key=lambda proximity: proximity.rank)
        return _either(
            self._elsewhere(start, stop, end) for stop in _name_starts(text, start, end)
        )

    def _elsewhere(self, start: int, stop: int, end: int) -> Proximity:
        """Relate a locality whose own house numbers end at ``stop``."""
        text = self.text
        rest = _Rest(
            numbers=_house_numbers(text[start:stop]),
            names_follow=stop < end,
            area=_AREA.search(self.folded, start, end) is not None,
        )
        plot = self.location.plot
        if plot is not None and self.location.house_number is None:
            return _on_watched_plot(rest, _house_numbers(text[start:end]), plot)
        return _elsewhere(rest, self.location)


def _street_patterns(
    location: Location, street_names: Iterable[str]
) -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
    names = [
        _STREET_PREFIX.sub("", name.strip())
        for name in (location.street or "", *street_names)
        if name.strip()
    ]
    full = [pattern for name in names if (pattern := _pattern(name))]
    surnames = {name.split()[-1] for name in names if len(name.split()) > 1}
    fallback = [
        pattern
        for word in surnames
        if len(word) >= _MIN_SURNAME and (pattern := _pattern(word))
    ]
    return full, fallback


def classify_message(
    message: str, location: Location, street_names: Iterable[str] = ()
) -> Proximity | None:
    """Relate the text of an outage to a location.

    ``street_names`` are other names of the watched street, such as the one
    in TAURON's register. Returns ``None`` when the locality is not named.
    """
    locality = _pattern(location.city)
    inflected = _inflected_pattern(location.city)
    if locality is None or inflected is None:
        return None
    search = _Search(
        message, _fold(message), location, _street_patterns(location, street_names)
    )
    ends = _place_ends(message)
    named = [
        match
        for match in locality.finditer(search.folded)
        if not _TOWARDS.search(search.folded, 0, match.start())
    ]
    found = [
        search.in_locality(
            match.end(),
            min(
                (end for start, end in ends if start >= match.end()),
                default=len(message),
            ),
        )
        for match in named or inflected.finditer(search.folded)
    ]
    return min(found, key=lambda proximity: proximity.rank, default=None)
