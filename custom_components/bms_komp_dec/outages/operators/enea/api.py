"""Client for the outage pages of Enea Operator.

Each district's planned outages and failures are read from the pages for
printing them, the lightest Enea offers. Which district a place is in is
found with the search behind the site's address field, which can be
limited to a district.

The site keeps in its session which list was viewed last, and the page for
printing shows that one: after failures, failures again. Every request is
therefore made in a session of its own.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from http import HTTPStatus
import json
import secrets
from typing import Any, Final

from aiohttp import ClientError, ClientSession

from ...const import HTTP_TIMEOUT, TIMEZONE, USER_AGENT
from ...models import OutageKind
from .. import OperatorBlockedError, OperatorError
from .const import PRINT_URL, SEARCH_URL
from .models import EneaList, parse_page

_REFUSED: Final = frozenset(
    {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS}
)
_NOTHING_FOUND: Final = "0"
_SESSION_COOKIE: Final = "PHPSESSID"
_PROBE_DISTRICT: Final = 7
_MAINTENANCE_MARKS: Final = (
    b"<title>Strona zablokowana</title>",
    b"<h3>PRACE SERWISOWE</h3>",
)
"""Either tells the page shown, with HTTP 200, in place of the whole site."""


class EneaError(OperatorError):
    """Base class for errors talking to Enea Operator's service."""


class EneaConnectionError(EneaError):
    """The service could not be reached."""


class EneaBlockedError(EneaError, OperatorBlockedError):
    """The request was refused, most likely by bot protection."""


class EneaResponseError(EneaError):
    """The service answered with something other than expected."""


class EneaClient:
    """Read Enea Operator's outages."""

    def __init__(
        self,
        session: ClientSession,
        *,
        user_agent: str = USER_AGENT,
        timeout: float = HTTP_TIMEOUT,
    ) -> None:
        """Initialize the client with a shared aiohttp session."""
        self._session = session
        self._headers = {"User-Agent": user_agent}
        self._timeout = timeout

    async def async_check(self) -> None:
        """Raise if the failures of a district cannot be read."""
        await self.async_get_outages(_PROBE_DISTRICT, OutageKind.FAILURE)

    async def async_get_outages(self, district: int, kind: OutageKind) -> EneaList:
        """Return a district's planned outages or its failures."""
        params = {"rejon": str(district)}
        if kind is OutageKind.FAILURE:
            params["page"] = "awarie"
        page = (await self._async_get(PRINT_URL, params)).decode(errors="replace")
        return parse_page(page, kind, datetime.now(TIMEZONE))

    async def async_search(self, term: str, district: int | None = None) -> list[str]:
        """Return the planned outages whose text names ``term``, as Enea labels them.

        A label reads ``"Area, 2026-12-02: text"``.
        """
        params = {
            "oddzial": "",
            "rejon": str(district) if district is not None else "",
            "unpl_date_from": "",
            "term": term,
        }
        body = await self._async_get(SEARCH_URL, params)
        try:
            found: Any = json.loads(body)
        except ValueError as err:
            raise EneaResponseError("the search returned invalid JSON") from err
        if not isinstance(found, list):
            raise EneaResponseError("unexpected answer of the search")
        return [
            item["label"]
            for item in found
            if isinstance(item, dict)
            and isinstance(item.get("label"), str)
            and str(item.get("id")) != _NOTHING_FOUND
        ]

    async def _async_get(self, url: str, params: dict[str, str]) -> bytes:
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(
                    url,
                    params=params,
                    headers=self._headers,
                    cookies={_SESSION_COOKIE: secrets.token_hex(16)},
                ) as response,
            ):
                status = response.status
                body = await response.read() if status < HTTPStatus.BAD_REQUEST else b""
        except TimeoutError as err:
            raise EneaConnectionError("the service did not answer") from err
        except ClientError as err:
            raise EneaConnectionError(str(err) or repr(err)) from err
        if status in _REFUSED:
            raise EneaBlockedError(f"the service refused the request (HTTP {status})")
        if status >= HTTPStatus.BAD_REQUEST:
            raise EneaConnectionError(f"the service answered HTTP {status}")
        if any(mark in body for mark in _MAINTENANCE_MARKS):
            raise EneaConnectionError("the service shows its maintenance page")
        return body
