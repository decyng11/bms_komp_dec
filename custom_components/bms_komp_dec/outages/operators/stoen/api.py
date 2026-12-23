"""Client for the public API of Stoen Operator's outage portal.

The portal's own pages read the same API: planned outages, searched page by
page, and the failures on low- and high-voltage lines and extensive ones,
each a list of its own. Nothing about a watched address is sent.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from http import HTTPStatus
import json
from typing import Any, Final

from aiohttp import ClientError, ClientSession

from ...const import HTTP_TIMEOUT, TIMEZONE, USER_AGENT
from .. import OperatorBlockedError, OperatorError
from .const import (
    CONFIG_URL,
    EXTENSIVE_FAILURES_URL,
    FAILURES_URLS,
    PAGE_SIZE,
    PLANNED_URL,
)
from .models import StoenList, parse_lists

_REFUSED: Final = frozenset(
    {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS}
)
_MAX_PAGES: Final = 20


class StoenError(OperatorError):
    """Base class for errors talking to Stoen Operator's portal."""


class StoenConnectionError(StoenError):
    """The portal could not be reached."""


class StoenBlockedError(StoenError, OperatorBlockedError):
    """The request was refused."""


class StoenResponseError(StoenError):
    """The portal answered with something other than expected."""


class StoenClient:
    """Read the outages of Stoen Operator's portal."""

    def __init__(
        self,
        session: ClientSession,
        *,
        user_agent: str = USER_AGENT,
        timeout: float = HTTP_TIMEOUT,
    ) -> None:
        """Initialize the client with a shared aiohttp session."""
        self._session = session
        self._headers = {"User-Agent": user_agent, "Accept": "application/json"}
        self._timeout = timeout

    async def async_check(self) -> None:
        """Raise if the portal's API cannot be read."""
        await self._async_request("get", CONFIG_URL)

    async def async_get_outages(self) -> StoenList:
        """Return every planned outage and failure."""
        planned = await self._async_get_planned()
        failures: list[Any] = []
        for url in (*FAILURES_URLS, EXTENSIVE_FAILURES_URL):
            failures += _items(await self._async_request("get", url))
        return parse_lists(planned, failures, datetime.now(TIMEZONE))

    async def _async_get_planned(self) -> list[Any]:
        planned: list[Any] = []
        for page in range(_MAX_PAGES):
            body = {
                "id": None,
                "area": None,
                "outageStart": None,
                "outageEnd": None,
                "page": {"limit": PAGE_SIZE, "offset": page * PAGE_SIZE},
            }
            found = await self._async_request("post", PLANNED_URL, body)
            if not isinstance(found, list):
                raise StoenResponseError("unexpected list of planned outages")
            planned.extend(found)
            if len(found) < PAGE_SIZE:
                break
        return planned

    async def _async_request(
        self, method: str, url: str, body: dict[str, Any] | None = None
    ) -> object:
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.request(
                    method, url, json=body, headers=self._headers
                ) as response,
            ):
                status = response.status
                data = await response.read() if status < HTTPStatus.BAD_REQUEST else b""
        except TimeoutError as err:
            raise StoenConnectionError("the portal did not answer") from err
        except ClientError as err:
            raise StoenConnectionError(str(err) or repr(err)) from err
        if status in _REFUSED:
            raise StoenBlockedError(f"the portal refused the request (HTTP {status})")
        if status >= HTTPStatus.BAD_REQUEST:
            raise StoenConnectionError(f"the portal answered HTTP {status}")
        try:
            return json.loads(data)
        except ValueError as err:
            raise StoenResponseError("the portal returned invalid JSON") from err


def _items(data: object) -> list[Any]:
    """Return the items of a list of failures."""
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise StoenResponseError("unexpected list of failures")
    return items
