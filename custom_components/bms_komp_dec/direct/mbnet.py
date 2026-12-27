"""Własny klient sieciowy dla falowników z „map” (maps.py): Modbus TCP, Modbus RTU przez TCP oraz GoodWe po UDP (Wi-Fi, port 8899).

Różnice wobec klienta loggera: numer urządzenia można podać osobno dla każdego zapytania (np. licznik ma inny numer niż falownik),
odpowiedź jest składana z kawałków i sprawdzana (numer transakcji, urządzenie, funkcja, długość, CRC), a błąd Modbus wraca jako wyjątek
z nazwą, więc warstwa wyżej może pominąć rejestr, którego dany model nie ma."""
from __future__ import annotations

import asyncio
import struct

from logging import getLogger
from typing import Any

from .pysolarman.umodbus.client.serial.redundancy_check import get_crc
from .pysolarman.umodbus.exceptions import error_code_to_exception_map, ModbusError, ServerDeviceBusyError

_LOGGER = getLogger(__name__)

TCP, RTU, UDP = "modbus_tcp", "modbus_rtu", "goodwe_udp"
CONNECT_S = 6.0
REPLY_S = 5.0
ATTEMPTS = 3


class BadReply(ConnectionError):
    """Odpowiedź uszkodzona albo nie na nasze pytanie."""


def request_pdu(code: int, address: int, count: int | None = None, data: Any = None) -> bytes:
    if code in (3, 4):
        return struct.pack(">BHH", code, address, count or 1)
    values = [int(v) & 0xFFFF for v in (data if isinstance(data, (list, tuple)) else [data])]
    if code == 6:
        return struct.pack(">BHH", 6, address, values[0])
    if code == 16:
        return struct.pack(">BHHB", 16, address, len(values), 2 * len(values)) + struct.pack(f">{len(values)}H", *values)
    raise ValueError(f"Nieobsługiwana funkcja Modbus {code}")


def parse_pdu(req: bytes, pdu: bytes) -> list[int] | int:
    """Lista rejestrów dla odczytu, liczba zapisanych rejestrów dla zapisu."""
    if len(pdu) >= 2 and pdu[0] == req[0] | 0x80:
        raise error_code_to_exception_map.get(pdu[1], ModbusError)()
    if not pdu or pdu[0] != req[0]:
        raise BadReply("odpowiedź z inną funkcją")
    if req[0] in (3, 4):
        n = struct.unpack(">H", req[3:5])[0]
        if len(pdu) < 2 + 2 * n or pdu[1] != 2 * n:
            raise BadReply("zła długość odpowiedzi")
        return list(struct.unpack(f">{n}H", pdu[2:2 + 2 * n]))
    if pdu[1:5] != req[1:5]:
        raise BadReply("potwierdzenie innego zapisu")
    return 1 if req[0] == 6 else struct.unpack(">H", req[3:5])[0]


def _reply_len(head: bytes) -> int | None:
    """Długość ramki RTU (adres + PDU + CRC) po pierwszych bajtach; None = trzeba więcej danych."""
    if len(head) < 3:
        return None
    return 5 if head[1] & 0x80 else 5 + head[2] if head[1] in (3, 4) else 8


class _Udp(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data, addr) -> None:
        self.queue.put_nowait(data)

    def error_received(self, exc) -> None:
        _LOGGER.debug("UDP: %s", exc)


class NetClient:
    """Interfejs jak klient loggera (`execute`, `close`, `serial`, `host`), z dodatkowym `unit`."""

    def __init__(self, host: str, port: int, transport: str = TCP, slave: int = 1, wait: float = 0.0, gap: float = 0.0):
        self.host, self.port, self.transport, self.slave = host, int(port), transport, slave
        self.wait, self.gap = wait, gap          # przerwa po połączeniu i między zapytaniami (niektóre moduły jej wymagają)
        self.serial = 0
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._udp: tuple[asyncio.DatagramTransport, _Udp] | None = None
        self._tid = 0
        self._last = 0.0

    async def execute(self, code: int, address: int, unit: int | None = None, count: int | None = None, data: Any = None):
        req, unit = request_pdu(code, address, count, data), self.slave if unit is None else unit
        async with self._lock:
            for attempt in range(ATTEMPTS):
                try:
                    if (d := self.gap - (asyncio.get_running_loop().time() - self._last)) > 0:
                        await asyncio.sleep(d)
                    pdu = await asyncio.wait_for(self._exchange(unit, req), REPLY_S + CONNECT_S + self.wait)
                    return parse_pdu(req, pdu)
                except ServerDeviceBusyError:
                    if attempt == ATTEMPTS - 1:
                        raise
                    await asyncio.sleep(1.0)
                except ModbusError:
                    raise                          # falownik odpowiedział „nie”: ponowienie nic nie da
                except (OSError, asyncio.IncompleteReadError, TimeoutError) as err:
                    await self._drop()
                    if attempt == ATTEMPTS - 1:
                        raise TimeoutError(f"{self.host}:{self.port} nie odpowiada ({type(err).__name__})") from err
                    await asyncio.sleep(0.3 * (attempt + 1))
                finally:
                    self._last = asyncio.get_running_loop().time()

    async def _exchange(self, unit: int, req: bytes) -> bytes:
        if self.transport == UDP:
            return await self._exchange_udp(unit, req)
        if self._writer is None or self._writer.is_closing():
            self._reader, self._writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), CONNECT_S)
            if self.wait:
                await asyncio.sleep(self.wait)
        if self.transport == RTU:
            adu = bytes([unit]) + req
            self._writer.write(adu + get_crc(adu))
            await self._writer.drain()
            head = await asyncio.wait_for(self._reader.readexactly(3), REPLY_S)
            frame = head + await asyncio.wait_for(self._reader.readexactly(_reply_len(head) - 3), REPLY_S)
            return self._check_rtu(unit, frame)
        self._tid = self._tid % 0xFFFF + 1
        self._writer.write(struct.pack(">HHHB", self._tid, 0, len(req) + 1, unit) + req)
        await self._writer.drain()
        end = asyncio.get_running_loop().time() + REPLY_S
        while True:
            left = end - asyncio.get_running_loop().time()
            tid, proto, length = struct.unpack(">HHH", await asyncio.wait_for(self._reader.readexactly(6), max(left, 0.01)))
            if proto != 0 or not 2 <= length <= 256:
                raise BadReply("to nie jest Modbus TCP")
            body = await asyncio.wait_for(self._reader.readexactly(length), REPLY_S)
            if tid == self._tid:                    # spóźnione odpowiedzi na wcześniejsze pytania pomijamy
                return body[1:]

    async def _exchange_udp(self, unit: int, req: bytes) -> bytes:
        if self._udp is None or self._udp[0].is_closing():
            self._udp = await asyncio.get_running_loop().create_datagram_endpoint(_Udp, remote_addr=(self.host, self.port))
        transport, proto = self._udp
        while not proto.queue.empty():              # spóźnione odpowiedzi
            proto.queue.get_nowait()
        adu = bytes([unit]) + req
        transport.sendto(adu + get_crc(adu))
        buf, end = b"", asyncio.get_running_loop().time() + 2.0
        while True:
            buf += await asyncio.wait_for(proto.queue.get(), max(end - asyncio.get_running_loop().time(), 0.01))
            if not buf.startswith(b"\xaa\x55"):
                raise BadReply("to nie jest odpowiedź GoodWe")
            need = _reply_len(buf[2:])
            if need is not None and len(buf) >= need + 2:
                return self._check_rtu(unit, buf[2:2 + need])

    @staticmethod
    def _check_rtu(unit: int, frame: bytes) -> bytes:
        if get_crc(frame[:-2]) != frame[-2:]:
            raise BadReply("błędna suma kontrolna")
        if frame[0] != unit:
            raise BadReply("odpowiedź innego urządzenia")
        return frame[1:-2]

    async def _drop(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 2.0)
            except (OSError, TimeoutError):
                pass
        if self._udp is not None:
            self._udp[0].close()
            self._udp = None

    async def close(self) -> None:
        async with self._lock:
            await self._drop()
