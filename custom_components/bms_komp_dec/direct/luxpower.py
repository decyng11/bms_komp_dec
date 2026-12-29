"""Moduł Wi-Fi / LAN falowników LuxPower i EG4 (port TCP 8000): rejestry Modbus we własnej ramce producenta.

Każda ramka niesie numer seryjny modułu i falownika (po 10 znaków). Moduł sam dosyła też odczyty, o które pytała chmura producenta,
dlatego odpowiedź dopasowujemy po funkcji i rejestrze, a resztę pomijamy. Budowa ramek: LuxPython i lxp_modbus (MIT)."""
from __future__ import annotations

import asyncio
import re
import struct

from typing import Any

from .mbnet import BadReply
from .pysolarman.umodbus.client.serial.redundancy_check import get_crc
from .pysolarman.umodbus.exceptions import ModbusError, error_code_to_exception_map

TRANSPORT = "luxpower"
CONNECT_S, REPLY_S = 6.0, 6.0
HEAD = b"\xa1\x1a"
DATA = 194


def serials(text: Any) -> tuple[bytes, bytes]:
    """„BA12345678 1234567890” → (numer modułu, numer falownika)."""
    parts = re.findall(r"[0-9A-Za-z]+", str(text or ""))
    if len(parts) != 2 or any(len(p) != 10 for p in parts):
        raise ValueError("Wpisz dwa numery seryjne po 10 znaków: najpierw modułu Wi-Fi (z jego naklejki), potem falownika.")
    return parts[0].upper().encode(), parts[1].upper().encode()


class LuxClient:
    def __init__(self, host: str, port: int, numbers: Any, gap: float = 0.2):
        self.host, self.port, self.gap, self.serial = host, port, gap, 0
        self.dongle, self.inverter = serials(numbers)
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._buf = bytearray()

    def _frame(self, code: int, address: int, value: int) -> bytes:
        body = bytes([0, code]) + self.inverter + struct.pack("<HH", address, value)
        return HEAD + struct.pack("<HHBB", 1, 32, 1, DATA) + self.dongle + struct.pack("<H", 18) + body + get_crc(body)

    async def _next(self) -> bytes:
        while True:
            at = self._buf.find(HEAD)
            if at < 0:
                del self._buf[:max(0, len(self._buf) - 1)]
            else:
                del self._buf[:at]
                if len(self._buf) >= 6:
                    n = struct.unpack("<H", self._buf[4:6])[0] + 6
                    if not 14 <= n <= 1024:
                        del self._buf[:2]
                        continue
                    if len(self._buf) >= n:
                        out = bytes(self._buf[:n])
                        del self._buf[:n]
                        return out
            data = await self._reader.read(1024)
            if not data:
                raise ConnectionError("moduł zamknął połączenie")
            self._buf += data

    async def _exchange(self, code: int, address: int, value: int) -> list[int]:
        if self._writer is None or self._writer.is_closing():
            self._buf.clear()
            self._reader, self._writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), CONNECT_S)
        self._writer.write(self._frame(code, address, value))
        await self._writer.drain()
        async with asyncio.timeout(REPLY_S):
            while True:
                f = await self._next()
                if f[7] != DATA or len(f) < 37:
                    continue
                body = f[20:-2]
                if get_crc(body) != f[-2:]:
                    raise BadReply("błędna suma kontrolna")
                if body[2:12] != self.inverter:
                    continue
                reg = struct.unpack("<H", body[12:14])[0]
                if reg != address or body[1] & 0x7F != code:
                    continue                    # odpowiedź dla chmury producenta
                if body[1] & 0x80:
                    raise error_code_to_exception_map.get(body[14], ModbusError)()
                if code == 6:
                    if struct.unpack("<H", body[14:16])[0] != value:
                        raise BadReply("falownik potwierdził inną wartość")
                    return [value]
                raw = body[15:15 + body[14]] if body[14] == len(body) - 15 else body[14:]
                if len(raw) != 2 * value:
                    continue                    # ten sam początek, ale inna liczba rejestrów: też nie nasze pytanie
                return list(struct.unpack(f"<{value}H", raw))

    async def _try(self, code: int, address: int, value: int) -> list[int]:
        for attempt in range(3):
            try:
                return await self._exchange(code, address, value)
            except ModbusError:
                raise
            except (OSError, TimeoutError) as err:
                await self._drop()
                if attempt == 2:
                    raise TimeoutError(f"{self.host}:{self.port} nie odpowiada. Sprawdź adres i oba numery seryjne") from err
                await asyncio.sleep(0.3 * (attempt + 1))
            finally:
                await asyncio.sleep(self.gap)
        raise TimeoutError

    async def execute(self, code: int, address: int, unit: int | None = None, count: int | None = None, data: Any = None):
        async with self._lock:
            if code in (3, 4):
                return await self._try(code, address, count or 1)
            values = [int(v) & 0xFFFF for v in (data if isinstance(data, (list, tuple)) else [data])]
            for k, v in enumerate(values):
                await self._try(6, address + k, v)
            return len(values)

    async def _drop(self) -> None:
        w, self._reader, self._writer = self._writer, None, None
        self._buf.clear()
        if w is not None:
            w.close()
            try:
                await asyncio.wait_for(w.wait_closed(), 2.0)
            except (OSError, TimeoutError):
                pass

    async def close(self) -> None:
        async with self._lock:
            await self._drop()
