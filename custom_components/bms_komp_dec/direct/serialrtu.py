"""Falownik po kablu USB-RS485: Modbus RTU na porcie szeregowym (termios), bez dodatkowych bibliotek.

Ten sam interfejs co klient loggera (`Solarman`): `execute`, `close`, `serial`, `host`. Ramki składamy z kawałków (przy 9600 b/s
odpowiedź przychodzi po kilka bajtów), sprawdzamy adres, funkcję, długość i CRC, a śmieci oraz echo własnego zapytania pomijamy.
Port jest otwierany na wyłączność (blokada pliku), a po wyjęciu kabla otwierany od nowa przy następnym zapytaniu."""
from __future__ import annotations

import asyncio
import os

from logging import getLogger
from typing import Any

from .port import BY_ID, SerialPortError, _open, list_ports, port_key, valid_port  # noqa: F401 — używane też z tego modułu
from .pysolarman.umodbus.client.serial import rtu
from .pysolarman.umodbus.client.serial.redundancy_check import get_crc
from .pysolarman.umodbus.exceptions import ModbusError
from .pysolarman.umodbus.functions import FUNCTION_CODES, expected_response_pdu_size_from_request_pdu

_LOGGER = getLogger(__name__)

TRANSPORT = "serial"
BAUDS = (9600, 19200, 38400, 57600, 115200, 4800, 2400)
SCAN_BAUDS = (9600, 115200, 19200, 38400, 57600, 4800)
SCAN_SLAVES = tuple(range(1, 11))
QUIET_S = 0.02            # cisza na magistrali przed zapytaniem (norma: 3,5 znaku, przy 9600 b/s ok. 4 ms)
REPLY_S = 1.0             # ile czekamy na początek odpowiedzi
ATTEMPTS = 3


def find_frame(buf: bytes, slave: int, code: int, size: int, count: int | None = None) -> bytes | None:
    """Pierwsza kompletna, poprawna odpowiedź (z CRC) w buforze albo None. `size` = pełna długość poprawnej ramki."""
    for i in range(max(0, len(buf) - 4)):
        if buf[i] != slave:
            continue
        if buf[i + 1] == code:
            if count is not None and buf[i + 2] != (count & 0xFF):
                continue                                   # echo zapytania albo cudza ramka
            n = size
        elif buf[i + 1] == (code | 0x80):
            n = 5
        else:
            continue
        frame = bytes(buf[i:i + n])
        if len(frame) == n and get_crc(frame[:-2]) == frame[-2:]:
            return frame
    return None


class SerialRtu:
    transport = TRANSPORT
    serial = 0              # kabel nie ma numeru seryjnego loggera

    def __init__(self, host: str, baud: int, slave: int, reply_s: float = REPLY_S, attempts: int = ATTEMPTS):
        self.host, self.baud, self.slave = host, int(baud), int(slave)
        self.reply_s, self.attempts = reply_s, attempts
        self._fd: int | None = None
        self._buf = bytearray()
        self._data = asyncio.Event()
        self._broken: Exception | None = None
        self._last = 0.0
        self._lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._fd is not None

    def _on_readable(self) -> None:
        try:
            data = os.read(self._fd, 4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as err:                              # wyjęty kabel: EIO
            data, self._broken = b"", err
        if data:
            self._buf += data
            self._last = asyncio.get_running_loop().time()
        else:
            self._broken = self._broken or ConnectionError("port zamknięty")
            asyncio.get_running_loop().remove_reader(self._fd)      # inaczej pętla wywoływałaby odczyt bez końca
        self._data.set()

    async def _connect(self) -> None:
        if self._fd is None:
            loop = asyncio.get_running_loop()
            self._fd = await loop.run_in_executor(None, _open, self.host, self.baud)
            self._broken = None
            self._buf.clear()
            loop.add_reader(self._fd, self._on_readable)

    def _disconnect(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            asyncio.get_running_loop().remove_reader(fd)
            try:
                os.close(fd)                                # zwalnia też blokadę portu
            except OSError:
                pass

    async def _send(self, req: bytes) -> None:
        loop, end = asyncio.get_running_loop(), 0
        limit = loop.time() + 2.0
        while end < len(req):
            try:
                end += os.write(self._fd, req[end:])
            except BlockingIOError:
                if loop.time() > limit:
                    raise TimeoutError(f"Port {self.host} nie przyjmuje danych") from None
                await asyncio.sleep(0.005)

    async def _transact(self, req: bytes, size: int, count: int | None) -> bytes:
        loop = asyncio.get_running_loop()
        await self._connect()
        while (wait := self._last + QUIET_S - loop.time()) > 0:     # dokończ odbiór spóźnionych bajtów
            await asyncio.sleep(wait)
        self._buf.clear()
        await self._send(req)
        end = loop.time() + self.reply_s + (len(req) + size) * 10 / self.baud * 1.5
        while True:
            self._data.clear()
            if (frame := find_frame(self._buf, self.slave, req[1], size, count)) is not None:
                return frame
            if self._broken:
                raise ConnectionError(f"Kabel {self.host} odłączony: {self._broken}")
            left = end - loop.time()
            if left <= 0:
                raise TimeoutError(f"Brak odpowiedzi falownika na {self.host} ({self.baud} b/s, numer {self.slave}, odebrano {len(self._buf)} B)")
            try:
                await asyncio.wait_for(self._data.wait(), left)
            except TimeoutError:
                pass

    async def execute(self, code: int, address: int, **kwargs) -> Any:
        if code not in FUNCTION_CODES:
            raise ValueError(f"Nieprawidłowy kod funkcji Modbus {code:02}")
        req = rtu.function_code_to_function_map[code](self.slave, address, **kwargs)
        pdu = expected_response_pdu_size_from_request_pdu(req[1:-2])
        count = pdu - 2 if code in (1, 2, 3, 4) else None
        async with self._lock:
            for n in range(self.attempts):
                try:
                    return rtu.parse_response_adu(await self._transact(req, pdu + 3, count), req)
                except ModbusError:
                    raise                                   # falownik odpowiedział odmową: ponawianie nic nie da
                except (TimeoutError, OSError) as err:
                    if not isinstance(err, TimeoutError):
                        self._disconnect()                  # wyjęty kabel albo błąd portu: przy następnej próbie otwórz od nowa
                    if n + 1 >= self.attempts or isinstance(err, SerialPortError):
                        raise
                    _LOGGER.debug("[%s] próba %s nieudana: %r", self.host, n + 1, err)

    async def close(self) -> None:
        async with self._lock:
            self._disconnect()


async def _alive(client: SerialRtu) -> bool:
    try:
        await client.execute(3, 0, count=1)
        return True
    except ModbusError:
        return True                                         # inna marka: rejestru 0 nie ma, ale urządzenie odpowiada
    except TimeoutError:
        return False


async def probe(path: str, baud: int = 0, slave: int = 1) -> dict[str, int] | None:
    """Szuka falownika na kablu (tylko odczyt jednego rejestru): podany numer i prędkość, a gdy cisza, pozostałe prędkości i numery.

    Zwraca {"baud", "slave"} albo None. `baud` 0 = wykryj. SerialPortError, gdy portu nie da się otworzyć."""
    first = [baud] if baud else list(SCAN_BAUDS)
    tries = [(b, slave) for b in first]
    tries += [(b, s) for b in (first if baud else SCAN_BAUDS[:1]) for s in SCAN_SLAVES if s != slave]
    tries += [(b, s) for b in ([] if baud else SCAN_BAUDS[1:]) for s in SCAN_SLAVES[:4] if s != slave]
    for b, s in tries:
        client = SerialRtu(path, b, s, reply_s=0.35, attempts=2 if (b, s) == tries[0] else 1)
        try:
            if await _alive(client):
                return {"baud": b, "slave": s}
        finally:
            await client.close()
    return None
