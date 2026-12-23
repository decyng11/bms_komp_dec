"""Resolve a postal address to TERYT identifiers.

Uses the Universal Geocoding Service (UUG) of GUGiK, the Polish head office of
geodesy and cartography: public, keyless, and it returns the same SIMC/ULIC
codes the outage feed uses. It is only needed while setting up a location.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import csv
from dataclasses import dataclass, replace
import json
import re
from typing import Any, Final

from aiohttp import ClientError, ClientSession

from .const import GEOCODER_URL
from .matching import Location
from .operators.pge.districts import District, split_district
from .plots import FoundPlot, Plot, PlotFinder, PlotFinderError, plot_query

DEFAULT_TIMEOUT: Final = 15.0
MAX_PLOTS: Final = 10
_PLACE_PARTS: Final = 4  # "{Polska,voivodeship,county,commune}"
_FLAT: Final = re.compile(
    r"(\d\w*)\s*,?\s*(?:m|lok|lokal|mieszk|mieszkanie)\.?\s*\d+\w*$", re.IGNORECASE
)
_NUMBERED: Final = re.compile(r"^(?P<place>.*\S)\s+(?P<number>\d[^\s,]*)$")


class GeocoderError(Exception):
    """The geocoder could not be reached or gave an unusable answer."""


class TooManyPlotsError(Exception):
    """More plots match than can be offered; the identifier tells them apart."""


@dataclass(frozen=True, slots=True)
class GeocodedPlace:
    """A locality, street or address found by the geocoder."""

    city: str
    city_id: str
    commune_id: str | None
    street: str | None
    street_id: str | None
    house_number: str | None
    postal_code: str | None
    latitude: float | None
    longitude: float | None
    voivodeship: str | None
    county: str | None
    commune: str | None
    exact: bool = True
    plot: Plot | None = None
    """A plot watched without an address."""

    @property
    def name(self) -> str:
        """Return the address itself, e.g. ``"Łódź, Piotrkowska 104"``."""
        name = ", ".join(filter(None, (self.city, self.street)))
        if self.house_number:
            return f"{name} {self.house_number}"
        return f"{name}, dz. {self.plot.number}" if self.plot else name

    @property
    def label(self) -> str:
        """Describe the place unambiguously, e.g. for a selection list."""
        area = ", ".join(filter(None, (self.commune, self.county, self.voivodeship)))
        return f"{self.name} ({area})" if area else self.name

    def to_location(self) -> Location:
        """Return the place as a location to match outages against."""
        return Location(
            city=self.city,
            city_id=self.city_id,
            commune_id=self.commune_id,
            street=self.street,
            street_id=self.street_id,
            house_number=self.house_number,
            plot=self.plot.number if self.plot else None,
            plot_id=self.plot.identifier if self.plot else None,
            commune=self.commune,
            latitude=self.latitude,
            longitude=self.longitude,
        )

    @classmethod
    def for_district(cls, district: District) -> GeocodedPlace:
        """Return a whole district, which the geocoder does not know."""
        return cls(
            city=district.name,
            city_id=district.city_id,
            commune_id=district.commune_id,
            street=None,
            street_id=None,
            house_number=None,
            postal_code=None,
            latitude=None,
            longitude=None,
            voivodeship=district.voivodeship,
            county=district.city,
            commune=district.name,
        )

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> GeocodedPlace | None:
        """Build from one result of the geocoder; ``None`` if unusable."""
        city, city_id = _text(data.get("city")), _code(data.get("simc"), 7)
        if city is None or city_id is None:
            return None
        # An array as PostgreSQL writes it: names with spaces are quoted.
        units = (_text(data.get("jednostka")) or "").strip("{}")
        parts = next(csv.reader([units]), [])
        voivodeship, county, commune = (
            parts[1:] if len(parts) == _PLACE_PARTS else (None, None, None)
        )
        return cls(
            city=city,
            city_id=city_id,
            commune_id=_code(data.get("teryt"), 6),
            street=_text(data.get("street")),
            street_id=_code(data.get("ulic"), 5),
            house_number=_text(data.get("number")),
            postal_code=_text(data.get("code")),
            latitude=_float(data.get("y")),
            longitude=_float(data.get("x")),
            voivodeship=voivodeship or None,
            county=county or None,
            commune=commune or None,
            exact=_float(data.get("accuracy")) == 1,
        )


class GugikGeocoder:
    """Look up Polish addresses in the GUGiK geocoding service."""

    def __init__(
        self,
        session: ClientSession,
        *,
        url: str = GEOCODER_URL,
        timeout: float = DEFAULT_TIMEOUT,
        plots: PlotFinder | None = None,
    ) -> None:
        """Initialize the geocoder with a shared aiohttp session."""
        self._session = session
        self._url = url
        self._timeout = timeout
        self._plots = plots or PlotFinder(session)

    async def async_reverse(self, latitude: float, longitude: float) -> list[GeocodedPlace]:
        """Return the address points nearest to the coordinates."""
        found = await self._async_request(
            {"request": "GetAddressReverse", "location": f"POINT({longitude} {latitude})", "srid": "4326"}
        )
        return [place for place, _ in found]

    async def async_find(self, query: str) -> list[GeocodedPlace]:
        """Find places like :meth:`async_search`, plots, and districts of Łódź.

        The geocoder knows Łódź as a whole: a district alone is watched as
        it is, and a street in one is looked up in the city, whose addresses
        match the district's outages.
        """
        if (plot := plot_query(query)) is not None:
            return await self._async_find_plots(plot)
        places = await self.async_search(query)
        if places or (found := split_district(query)) is None:
            return places
        district, rest = found
        if not rest:
            return [GeocodedPlace.for_district(district)]
        return await self.async_search(f"{district.city}, {rest}")

    async def async_search(self, query: str) -> list[GeocodedPlace]:
        """Find places matching free text such as ``"Łódź, Piotrkowska 104"``.

        Exact matches win over similar ones. A flat number is left out, and a
        house number the register knows only within compound ones, such as 47
        in ``46/47``, brings those to choose from.
        """
        query = _FLAT.sub(r"\1", query.strip())
        places = await self._async_get(query)
        if (exact := _exact(places)) or (found := _NUMBERED.match(query)) is None:
            return exact or places
        number = found["number"]
        if "/" in number:
            building = f"{found['place']} {number.partition('/')[0]}"
            if exact := _exact(await self._async_get(building)):
                return exact
        wanted = _number_parts(number)
        compound = [
            place
            for place, item in await self._async_get_items(query, exact_number=False)
            if place.house_number
            and wanted <= _number_parts(place.house_number)
            and _float(item.get("city_accuracy")) == 1
            and _float(item.get("street_part_accuracy")) in {1, None}
        ]
        return compound or places

    async def _async_find_plots(self, query: str) -> list[GeocodedPlace]:
        """Find plots, each in the locality it belongs to."""
        try:
            found = await self._plots.async_search(query)
        except PlotFinderError as err:
            raise GeocoderError(str(err)) from err
        if len(found) > MAX_PLOTS:
            raise TooManyPlotsError(len(found))
        places = await asyncio.gather(*(self._async_place_of(plot) for plot in found))
        return [place for place in places if place is not None]

    async def _async_place_of(self, found: FoundPlot) -> GeocodedPlace | None:
        """Return a plot in its locality: its precinct's, else the nearest one.

        A village's precinct is named after it; a town's are named by codes,
        and the nearest address point tells the town.
        """
        try:
            named = await self._async_get(found.precinct)
        except GeocoderError:
            named = []
        locality = next(
            (
                place
                for place in named
                if place.exact
                and place.street is None
                and place.commune_id == found.commune_id
            ),
            None,
        )
        if locality is None:
            nearest = await self._async_request(
                {
                    "request": "GetAddressReverse",
                    "location": f"POINT({found.longitude} {found.latitude})",
                    "srid": "4326",
                }
            )
            if not nearest:
                return None
            locality = nearest[0][0]
        return replace(
            locality,
            street=None,
            street_id=None,
            house_number=None,
            postal_code=None,
            latitude=found.latitude,
            longitude=found.longitude,
            exact=True,
            plot=found.plot,
        )

    async def _async_get(self, query: str) -> list[GeocodedPlace]:
        return [place for place, _ in await self._async_get_items(query)]

    async def _async_get_items(
        self, query: str, *, exact_number: bool = True
    ) -> list[tuple[GeocodedPlace, Mapping[str, Any]]]:
        params = {"request": "GetAddress", "address": query, "srid": "4326"}
        if not exact_number:
            params["exact_number"] = "0"
        return await self._async_request(params)

    async def _async_request(
        self, params: Mapping[str, str]
    ) -> list[tuple[GeocodedPlace, Mapping[str, Any]]]:
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(self._url, params=params) as response,
            ):
                response.raise_for_status()
                body = await response.read()
        except TimeoutError as err:
            raise GeocoderError("the geocoder did not answer") from err
        except ClientError as err:
            raise GeocoderError(str(err) or repr(err)) from err
        try:
            payload = json.loads(body)
        except ValueError as err:
            raise GeocoderError("the geocoder returned invalid JSON") from err
        if not isinstance(payload, Mapping):
            raise GeocoderError("unexpected answer from the geocoder")

        results = payload.get("results") or {}
        if not isinstance(results, Mapping):
            raise GeocoderError("unexpected answer from the geocoder")
        places: list[tuple[GeocodedPlace, Mapping[str, Any]]] = []
        for key in sorted(results, key=lambda key: (len(str(key)), str(key))):
            item = results[key]
            if isinstance(item, Mapping) and (place := GeocodedPlace.from_api(item)):
                places.append((place, item))
        return places


def _exact(places: list[GeocodedPlace]) -> list[GeocodedPlace]:
    return [place for place in places if place.exact]


def _number_parts(number: str) -> frozenset[str]:
    return frozenset(part.strip().lower() for part in number.split("/"))


def _text(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _code(value: object, width: int) -> str | None:
    text = _text(value)
    return text.zfill(width) if text and text.isdigit() else text


def _float(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
