"""Zastępniki dwóch zależności aiobmsble (plik EMS komp-dec, nie część oryginału).

Integracja nie może wymagać pakietów z pip: nieudana instalacja zatrzymałaby cały EMS, także bez baterii BMS.
Home Assistant ma `bleak` i `bleak-retry-connector`; w wersji samodzielnej bywa sam `bleak` z Debiana.
"""

import asyncio
import contextlib
from collections.abc import Callable


def _table(poly: int, bits: int) -> list[int]:
    out = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = (c >> 1) ^ poly if c & 1 else c >> 1
        out.append(c)
    return out


_MODBUS = _table(0xA001, 16)
_MAXIM = _table(0x8C, 8)


def _modbus(data) -> int:
    crc = 0xFFFF
    for b in bytes(data):
        crc = (crc >> 8) ^ _MODBUS[(crc ^ b) & 0xFF]
    return crc


def _maxim(data) -> int:
    crc = 0
    for b in bytes(data):
        crc = _MAXIM[crc ^ b]
    return crc


def _xmodem(data) -> int:
    crc = 0
    for b in bytes(data):
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def mkPredefinedCrcFun(name: str) -> Callable[..., int]:  # noqa: N802 — nazwa jak w crcmod
    return {"modbus": _modbus, "xmodem": _xmodem, "crc-8-maxim": _maxim}[name]


try:
    from bleak_retry_connector import (  # noqa: F401
        BLEAK_TIMEOUT,
        MAX_CONNECT_ATTEMPTS,
        close_stale_connections,
        establish_connection,
    )
except ImportError:
    from bleak.exc import BleakDeviceNotFoundError, BleakError

    BLEAK_TIMEOUT = 20.0
    MAX_CONNECT_ATTEMPTS = 3

    async def close_stale_connections(device, only_other_adapters: bool = False) -> None:  # noqa: ARG001
        """BlueZ sam zamyka połączenie po rozłączeniu klienta — tu nie ma nic do zrobienia."""

    async def establish_connection(client_class, device, name, disconnected_callback=None, max_attempts: int = MAX_CONNECT_ATTEMPTS, **kwargs):
        last: Exception | None = None
        for attempt in range(max_attempts):
            client = client_class(device, disconnected_callback=disconnected_callback, timeout=BLEAK_TIMEOUT, **kwargs)
            try:
                await client.connect()
                return client
            except BleakDeviceNotFoundError:
                raise
            except (BleakError, TimeoutError, EOFError) as err:
                last = err
                with contextlib.suppress(Exception):
                    await client.disconnect()
                await asyncio.sleep(0.5 * (attempt + 1))
        raise last if last else BleakError(f"brak połączenia z {name}")
