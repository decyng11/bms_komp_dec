"""Find the plot of land under an address, with GUGiK's ULDK service.

Operators sometimes name the plots (działki ewidencyjne) an outage affects
instead of house numbers. Knowing the plot under the address point lets such
an outage be matched. The plot is looked up once, from the coordinates the
geocoder gave. A plot without an address is found by its identifier, or by
its precinct (obręb) and number.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Final

from aiohttp import ClientError, ClientSession

from .const import PLOT_SERVICE_URL

DEFAULT_TIMEOUT: Final = 15.0
_FOUND: Final = "0"
_NOT_FOUND: Final = "brak wyników"
_SEARCH_FIELDS: Final = "id,voivodeship,county,commune,region,parcel,geom_extent"
_PLOT_ID: Final = re.compile(r"\d{6}_\d\.\d{4}(?:\.AR_\d+)?\.\S+")
_PLOT_WORD: Final = re.compile(
    r"\b(?:dz|dzia[lł]k[aię]?)\b\.?\s*(?:nr\.?\s*)?(?P<number>\d+(?:\s*/\s*\d+)?)",
    re.IGNORECASE,
)


class PlotFinderError(Exception):
    """The plot service could not be reached or gave an unusable answer."""


@dataclass(frozen=True, slots=True)
class Plot:
    """A plot of land, as the land register identifies it."""

    identifier: str
    """The commune, precinct and number, e.g. ``"141207_5.0015.83"``."""

    number: str
    """The number within its precinct, e.g. ``"83"`` or ``"24/35"``."""


@dataclass(frozen=True, slots=True)
class FoundPlot:
    """A plot found by its identifier, or by its precinct and number."""

    plot: Plot
    precinct: str
    """The precinct's name, e.g. a village, or a code such as ``"S-6"``."""

    commune: str
    county: str
    voivodeship: str
    latitude: float
    longitude: float
    """The centre of the plot's extent."""

    @property
    def commune_id(self) -> str:
        """Return the TERYT code of the commune, e.g. ``"141207"``."""
        return self.plot.identifier[:6]


def precinct_of(identifier: str) -> str | None:
    """Return the precinct of a plot identifier: ``"0015"`` of ``"…_5.0015.83"``."""
    precinct, found, _ = identifier.partition(".")[2].partition(".")
    return precinct if found else None


def plot_query(text: str) -> str | None:
    """Return what to search for if the text names a plot, else ``None``.

    A plot is given by its identifier, ``"141207_5.0015.83"``, or by its
    precinct and number, ``"Nowa Wieś, dz. 24/35"``.
    """
    text = " ".join(text.split())
    if _PLOT_ID.fullmatch(text):
        return text
    if (match := _PLOT_WORD.search(text)) is None:
        return None
    precinct = " ".join(
        f"{text[: match.start()]} {text[match.end() :]}".replace(",", " ").split()
    )
    number = "".join(match["number"].split())
    return f"{precinct} {number}" if precinct else None


class PlotFinder:
    """Look up plots of land in GUGiK's ULDK service."""

    def __init__(
        self,
        session: ClientSession,
        *,
        url: str = PLOT_SERVICE_URL,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the finder with a shared aiohttp session."""
        self._session = session
        self._url = url
        self._timeout = timeout

    async def async_find(self, latitude: float, longitude: float) -> Plot | None:
        """Return the plot under a point, or ``None`` where there is none."""
        params = {
            "request": "GetParcelByXY",
            "xy": f"{longitude},{latitude},4326",
            "result": "id,parcel",
        }
        return _read_answer(await self._async_get(params))

    async def async_search(self, query: str) -> list[FoundPlot]:
        """Find plots by identifier, or by precinct and number (see plot_query)."""
        params = {
            "request": "GetParcelByIdOrNr",
            "id": query,
            "result": _SEARCH_FIELDS,
            "srid": "4326",
        }
        status, *rows = (await self._async_get(params)).strip().splitlines() or [""]
        if status.startswith("-1") and _NOT_FOUND in status:
            return []
        if not status.strip().isdigit():
            message = f"unexpected answer from the plot service: {status[:80]!r}"
            raise PlotFinderError(message)
        return [found for row in rows if (found := _read_found(row)) is not None]

    async def _async_get(self, params: Mapping[str, str]) -> str:
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(self._url, params=params) as response,
            ):
                response.raise_for_status()
                body = await response.read()
        except TimeoutError as err:
            raise PlotFinderError("the plot service did not answer") from err
        except ClientError as err:
            raise PlotFinderError(str(err) or repr(err)) from err
        return body.decode(errors="replace")


def _read_answer(text: str) -> Plot | None:
    status, *rows = text.strip().splitlines() or [""]
    if status.startswith("-1") and _NOT_FOUND in status:
        return None
    identifier, _, number = rows[0].strip().partition("|") if rows else ("", "", "")
    if status.strip() != _FOUND or not identifier or not number:
        message = f"unexpected answer from the plot service: {status[:80]!r}"
        raise PlotFinderError(message)
    return Plot(identifier, number)


def _read_found(row: str) -> FoundPlot | None:
    parts = [part.strip() for part in row.split("|")]
    if len(parts) != len(_SEARCH_FIELDS.split(",")):
        return None
    identifier, voivodeship, county, commune, precinct, number, extent = parts
    try:
        west, south, east, north = (float(value) for value in extent.split(","))
    except ValueError:
        return None
    if not identifier or not number:
        return None
    return FoundPlot(
        plot=Plot(identifier, number),
        precinct=precinct,
        commune=commune,
        county=county.removeprefix("powiat "),
        voivodeship=voivodeship,
        latitude=(south + north) / 2,
        longitude=(west + east) / 2,
    )
