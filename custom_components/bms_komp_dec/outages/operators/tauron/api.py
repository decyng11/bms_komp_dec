"""Client for the outage service of TAURON Dystrybucja.

A place is looked up in TAURON's register by its TERYT codes, then its
outages are searched for: by address where it has a street, or by commune,
which also covers villages without streets (the address search requires a
street).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from http import HTTPStatus
import json
from typing import Any, Final

from aiohttp import ClientError, ClientSession

from ...const import HTTP_TIMEOUT, TIMEZONE, USER_AGENT
from .. import OperatorBlockedError, OperatorError
from .const import API_URL
from .models import TauronCity, TauronOutageList, TauronStreet

_REFUSED: Final = frozenset(
    {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS}
)


class TauronError(OperatorError):
    """Base class for errors talking to the TAURON Dystrybucja service."""


class TauronConnectionError(TauronError):
    """The service could not be reached."""


class TauronBlockedError(TauronError, OperatorBlockedError):
    """The request was refused, most likely by bot protection."""


class TauronResponseError(TauronError):
    """The service answered with something other than expected."""


class TauronNotFoundError(TauronError):
    """TAURON's register has no locality or street with the given code."""


# No locality has this code, so the register answers 404: the cheapest
# request that proves the service is reachable and serves JSON.
_PROBE: Final = ("Probe", "0000000")


def _timestamp(moment: datetime) -> str:
    """Format a moment as the service's own pages do: ``...T06:00:00.000Z``."""
    return moment.astimezone(UTC).isoformat(timespec="milliseconds")[:-6] + "Z"


class TauronClient:
    """Look up places and outages in the TAURON Dystrybucja service."""

    def __init__(
        self,
        session: ClientSession,
        *,
        url: str = API_URL,
        user_agent: str = USER_AGENT,
        timeout: float = HTTP_TIMEOUT,
    ) -> None:
        """Initialize the client with a shared aiohttp session."""
        self._session = session
        self._url = url
        self._headers = {"User-Agent": user_agent, "Accept": "application/json"}
        self._timeout = timeout

    async def async_check(self) -> None:
        """Raise if the service cannot be reached or answers unexpectedly."""
        try:
            await self.async_get_city(*_PROBE)
        except TauronNotFoundError:
            return

    async def async_get_city(self, name: str, simc: str) -> TauronCity:
        """Return the locality with a TERYT SIMC code, anywhere in Poland."""
        data = await self._async_get_json(
            "enum/geo/city", {"cityName": name, "citySIMC": simc}
        )
        return _build(TauronCity.from_api, data)

    async def async_get_street(
        self, city: TauronCity, name: str, ulic: str
    ) -> TauronStreet:
        """Return the street of a locality with a TERYT ULIC code."""
        data = await self._async_get_json(
            "enum/geo/street",
            {"streetName": name, "ownerGAID": str(city.gaid), "streetULIC": ulic},
        )
        return _build(TauronStreet.from_api, data)

    async def async_get_address_outages(
        self,
        city: TauronCity,
        street: TauronStreet,
        house_number: str,
        *,
        start: datetime,
        end: datetime,
    ) -> TauronOutageList:
        """Return the outages around an address between two moments."""
        return await self._async_get_outages(
            "outages/address",
            {
                "cityGAID": str(city.gaid),
                "streetGAID": str(street.gaid),
                "houseNo": house_number,
                "fromDate": _timestamp(start),
                "toDate": _timestamp(end),
            },
        )

    async def async_get_commune_outages(
        self, city: TauronCity, *, start: datetime, end: datetime
    ) -> TauronOutageList:
        """Return the outages in a locality's commune between two moments."""
        return await self._async_get_outages(
            "outages/area",
            {
                "provinceGAID": str(city.voivodeship_gaid),
                "districtGAID": str(city.county_gaid),
                "communeGAID": str(city.commune_gaid),
                "fromDate": _timestamp(start),
                "toDate": _timestamp(end),
            },
        )

    async def _async_get_outages(
        self, path: str, params: Mapping[str, str]
    ) -> TauronOutageList:
        data = await self._async_get_json(path, params)
        fetched_at = datetime.now(TIMEZONE)
        return _build(lambda item: TauronOutageList.from_api(item, fetched_at), data)

    async def _async_get_json(self, path: str, params: Mapping[str, str]) -> Any:  # noqa: ANN401
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(
                    f"{self._url}{path}", params=params, headers=self._headers
                ) as response,
            ):
                status = response.status
                content_type = response.content_type
                body = await response.read() if status < HTTPStatus.BAD_REQUEST else b""
        except TimeoutError as err:
            raise TauronConnectionError("the service did not answer") from err
        except ClientError as err:
            raise TauronConnectionError(str(err) or repr(err)) from err

        if status in _REFUSED:
            raise TauronBlockedError(f"the service refused the request (HTTP {status})")
        if status == HTTPStatus.NOT_FOUND:
            raise TauronNotFoundError(f"no such place in the register ({path})")
        if status == HTTPStatus.BAD_REQUEST:
            raise TauronResponseError(f"the service rejected the request to {path}")
        if status >= HTTPStatus.BAD_REQUEST:
            raise TauronConnectionError(f"the service answered HTTP {status}")
        if content_type == "text/html":
            raise TauronBlockedError(
                "the service answered with an HTML page (bot protection?)"
            )
        try:
            return json.loads(body)
        except ValueError as err:
            raise TauronResponseError("the service returned invalid JSON") from err


def _build[T](factory: Callable[[Mapping[str, Any]], T], data: object) -> T:
    """Build a model from an answer, or raise TauronResponseError."""
    if not isinstance(data, Mapping):
        raise TauronResponseError(f"expected an object, got {type(data).__name__}")
    try:
        return factory(data)
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        raise TauronResponseError(f"unexpected answer: {err}") from err
