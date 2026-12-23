"""Client for the outage list of Energa Operator.

Energa publishes every outage of its area in one list of about half a
megabyte, which its server neither compresses nor lets be cached. Its
outages page names the current version of the list, at an address of its
own: the page is read instead, and the list only when its version changes.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from http import HTTPStatus
import json
import re
from typing import Any, Final
from urllib.parse import urljoin

from aiohttp import ClientError, ClientSession

from ...const import HTTP_TIMEOUT, TIMEZONE, USER_AGENT
from ...models import InvalidOutageError
from .. import OperatorBlockedError, OperatorError
from .const import LIST_URL, OUTAGES_PAGE_URL, SITE_URL
from .models import EnergaFeed, parse_feed

_REFUSED: Final = frozenset(
    {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS}
)
_VERSION: Final = re.compile(
    r'data-shutdowns="(?P<path>/__system/api/document/EXTERNAL_DOCUMENT-\d+/\d+)"'
)


class EnergaError(OperatorError):
    """Base class for errors talking to Energa Operator's service."""


class EnergaConnectionError(EnergaError):
    """The service could not be reached."""


class EnergaBlockedError(EnergaError, OperatorBlockedError):
    """The request was refused, most likely by bot protection."""


class EnergaResponseError(EnergaError):
    """The service answered with something other than expected."""


class EnergaClient:
    """Read Energa Operator's list of outages."""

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
        """Raise if the outages page cannot be read."""
        await self._async_get(OUTAGES_PAGE_URL)

    async def async_get_version(self) -> str | None:
        """Return the address of the list's current version, if the page names it."""
        page = (await self._async_get(OUTAGES_PAGE_URL)).decode(errors="replace")
        found = _VERSION.search(page)
        return urljoin(SITE_URL, found["path"]) if found else None

    async def async_get_feed(self, version: str | None) -> EnergaFeed:
        """Return the list: a version of it, or the latest one."""
        body = await self._async_get(version or LIST_URL)
        try:
            data: Any = json.loads(body)
        except ValueError as err:
            raise EnergaResponseError("the service returned invalid JSON") from err
        try:
            return parse_feed(data, datetime.now(TIMEZONE), version)
        except InvalidOutageError as err:
            raise EnergaResponseError(str(err)) from err

    async def _async_get(self, url: str) -> bytes:
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(url, headers=self._headers) as response,
            ):
                status = response.status
                body = await response.read() if status < HTTPStatus.BAD_REQUEST else b""
        except TimeoutError as err:
            raise EnergaConnectionError("the service did not answer") from err
        except ClientError as err:
            raise EnergaConnectionError(str(err) or repr(err)) from err
        if status in _REFUSED:
            raise EnergaBlockedError(f"the service refused the request (HTTP {status})")
        if status >= HTTPStatus.BAD_REQUEST:
            raise EnergaConnectionError(f"the service answered HTTP {status}")
        return body
