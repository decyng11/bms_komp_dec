"""Enea Operator's outages, as its pages for printing list them.

Each outage is a block: its area, its time written out and, in a comment,
written for machines (``2026-12-01 08:30 - 2026-12-01 15:30``, or for a
failure ``2026-12-01 do godziny 13:00``, its expected end), the places in
words and, in another comment, its id. A cancelled outage and a removed
failure stay listed, marked as such.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import html
import logging
import re
from typing import Final

from ...const import TIMEZONE
from ...models import InvalidOutageError, OutageKind, TimeWindow

_LOGGER = logging.getLogger(__name__)

_BLOCK: Final = '<div class="unpl block info">'
_TITLE: Final = re.compile(r'<h4 class="title_">(?P<title>.*?)</h4>', re.DOTALL)
_DESCRIPTION: Final = re.compile(r'<p class="description">(?P<text>.*?)</p>', re.DOTALL)
_COMMENT: Final = re.compile(r"<!--(?P<comment>.*?)-->", re.DOTALL)
_ID: Final = re.compile(r"^\s*(?P<id>[0-9a-fA-F-]{36})\s*$")
_SPAN: Final = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}) - (\d{4}-\d{2}-\d{2} \d{2}:\d{2})"
)
_UNTIL: Final = re.compile(r"(\d{4}-\d{2}-\d{2}) do godziny (\d{2}:\d{2})")
_TAG: Final = re.compile(r"<[^>]+>")
_CANCELLED: Final = "WYŁĄCZENIE ODWOŁANE"
_REMOVED: Final = "awaria usunięta"


@dataclass(frozen=True, slots=True)
class EneaOutage:
    """One outage of a district."""

    id: str
    kind: OutageKind
    area: str
    """Where, roughly: ``"Przeźmierowo, Tarnowo Podgórne"``."""

    message: str
    windows: tuple[TimeWindow, ...]
    """For a planned outage; a failure has only its expected end."""

    expected_end: datetime | None
    cancelled: bool
    removed: bool
    """A failure that has been fixed."""


@dataclass(frozen=True, slots=True)
class EneaList:
    """The outages of one kind in a district, as read at one moment."""

    outages: tuple[EneaOutage, ...]
    skipped: int
    fetched_at: datetime


def _text(fragment: str) -> str:
    return " ".join(html.unescape(_TAG.sub(" ", fragment)).split())


def _moment(value: str) -> datetime:
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as err:
        raise InvalidOutageError(f"unrecognized time {value!r}") from err
    return moment.replace(tzinfo=TIMEZONE)


def parse_block(block: str, kind: OutageKind) -> EneaOutage:
    """Read one outage block of a page."""
    comments = [match["comment"] for match in _COMMENT.finditer(block)]
    ids = [found["id"].lower() for c in comments if (found := _ID.match(c))]
    description = _DESCRIPTION.search(block)
    if not ids or description is None:
        raise InvalidOutageError("an outage without its id or places")
    times = " ".join(comments)
    windows = tuple(
        sorted(
            (
                TimeWindow(_moment(start), _moment(end))
                for start, end in _SPAN.findall(times)
            ),
            key=lambda window: window.start,
        )
    )
    until = _UNTIL.search(times)
    expected_end = _moment(f"{until[1]} {until[2]}") if until else None
    if not windows and expected_end is None:
        raise InvalidOutageError("an outage without its time")
    title = _TITLE.search(block)
    area = _text(title["title"]) if title else ""
    return EneaOutage(
        id=ids[0],
        kind=kind,
        area=area.removeprefix("Obszar ").removesuffix(" dzisiaj").strip(),
        message=_text(description["text"]),
        windows=windows,
        expected_end=expected_end,
        cancelled=_CANCELLED in block,
        removed=_REMOVED in block,
    )


def parse_page(page: str, kind: OutageKind, fetched_at: datetime) -> EneaList:
    """Read the outages of a page, leaving out those that cannot be read."""
    outages: list[EneaOutage] = []
    skipped = 0
    for block in page.split(_BLOCK)[1:]:
        try:
            outages.append(parse_block(block, kind))
        except InvalidOutageError as err:
            skipped += 1
            _LOGGER.debug("Skipping outage: %s", err)
    return EneaList(tuple(outages), skipped, fetched_at)
