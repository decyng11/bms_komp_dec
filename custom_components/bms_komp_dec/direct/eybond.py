"""Moduł Wi-Fi z aplikacji SmartESS / WatchPower / DessMonitor (EyeBond), wprost w domowej sieci, bez chmury producenta.

Ten moduł nigdy nie przyjmuje połączeń: sam dzwoni do serwera. EMS otwiera więc port TCP i wysyła modułowi jeden pakiet UDP
„set>server=ADRES:PORT;” (port 58899), a moduł łączy się z EMS. Przyjmujemy tylko połączenia spod adresów falowników, które
użytkownik sam dodał. Moduł mówi jednym z dwóch sposobów:
  • ramki: nagłówek 8 bajtów (numer, kod urządzenia, długość, adres, funkcja), funkcja 1 = „żyję”, 4 = dane do falownika,
  • nowsze: polecenia tekstowe AT+… i czysty Modbus RTU w tym samym połączeniu.
Budowę ramek opisuje ha-dessmonitor (MIT, Andreas Glaser); patrz THIRD_PARTY_NOTICES."""
from __future__ import annotations

import asyncio
import socket
import struct
import time

from collections.abc import Callable
from logging import getLogger
from typing import Any

from .mbnet import BadReply, NetClient, _reply_len, parse_pdu, request_pdu
from .pysolarman.umodbus.client.serial.redundancy_check import get_crc
from .pysolarman.umodbus.exceptions import ModbusError

_LOGGER = getLogger(__name__)

TRANSPORT = "eybond"
UDP_PORT, TCP_PORTS = 58899, (8899, 18899, 28899)      # gdy pierwszy port zajmuje inny program, bierzemy następny
HEARTBEAT, FORWARD = 1, 4
FRAMED, PLAIN = "ramki", "tekst"
GRACE_S, AGAIN_S, DIAL_S = 4.0, 15.0, 40.0             # moduł po zerwaniu łączy się sam, a każdy pakiet UDP rozłącza go na nowo
HELLO_S, REPLY_S, BEAT_S = 4.0, 5.0, 45.0
MAX_FRAME = 4096


class ModuleError(TimeoutError):
    """Kłopot z samym modułem (nie zgłasza się, jest zajęty): opis jest gotowy dla użytkownika, a ponawianie od razu nic nie da."""


class Link:
    """Jedno połączenie od modułu."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader, self.writer = reader, writer
        self.kind: str | None = None
        self.name, self.devcode = "", 0
        self.beat = 0.0
        self.alive = True
        self._tid = 0
        self._bare = False                     # część modułów liczy w długości tylko dane, bez adresu i funkcji
        self._wait: dict[int, asyncio.Future[bytes]] = {}
        self._hello: asyncio.Future[bool] | None = None
        self._buf = bytearray()
        self._more = asyncio.Event()
        self._task = asyncio.create_task(self._pump())

    # -------------------------------------------------------------- odbiór
    async def _pump(self) -> None:
        try:
            while data := await self.reader.read(4096):
                self._buf += data
                if len(self._buf) > 4 * MAX_FRAME:
                    raise BadReply("za dużo danych naraz")
                if self.kind != PLAIN:
                    self._frames()
                self._more.set()
        except (OSError, BadReply, asyncio.IncompleteReadError) as err:
            _LOGGER.debug("EMS moduł Wi-Fi: %s", err)
        finally:
            self.close()

    def _frames(self) -> None:
        while len(self._buf) >= 8:
            if self.kind is None and self._buf.startswith(b"AT+"):
                return
            tid, dev, length, _addr, fc = struct.unpack(">HHHBB", self._buf[:8])
            if fc not in (HEARTBEAT, FORWARD) and self.kind is None:
                return                          # to nie ramki: rozstrzygnie powitanie tekstowe
            if length < 2:
                self._bare = True
            size = 8 + (length if self._bare else length - 2)
            if size > MAX_FRAME:
                raise BadReply("zła długość ramki")
            if len(self._buf) < size:
                return
            body = bytes(self._buf[8:size])
            del self._buf[:size]
            if fc == HEARTBEAT:
                self.name = body.split(b"\0")[0].decode("ascii", "replace").strip()
                self.devcode = dev or self.devcode
                if self._hello and not self._hello.done():
                    self._hello.set_result(True)
            elif fc == FORWARD and (f := self._wait.pop(tid, None)) and not f.done():
                f.set_result(body)

    # -------------------------------------------------------------- powitanie
    def _send(self, dev: int, addr: int, fc: int, body: bytes) -> int:
        self._tid = self._tid % 0xFFFF + 1
        self.writer.write(struct.pack(">HHHBB", self._tid, dev, len(body) + 2, addr, fc) + body)
        return self._tid

    def _beat(self) -> None:
        t = time.gmtime()
        self._send(0, 1, HEARTBEAT, bytes([t.tm_year - 2000, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, min(t.tm_sec, 59)]) + struct.pack(">H", 60))
        self.beat = time.monotonic()

    async def hello(self) -> None:
        """Ustala sposób rozmowy. Najpierw ramki, a gdy moduł milczy, polecenie tekstowe (samo pytanie o numer modułu)."""
        self._hello = asyncio.get_running_loop().create_future()
        self._beat()
        await self.writer.drain()
        try:
            await asyncio.wait_for(self._hello, HELLO_S)
            self.kind = FRAMED
            return
        except TimeoutError:
            pass
        self.kind = PLAIN
        self._buf.clear()
        self.writer.write(b"AT+DTUPN?\r\n")
        await self.writer.drain()
        got = await self._collect(lambda b: b.find(b"\n") + 1 or None, HELLO_S)
        if not got.startswith(b"AT+"):
            raise BadReply("moduł połączył się, ale nie odpowiada na powitanie")
        self.name = got.decode("ascii", "replace").partition(":")[2].strip()

    async def _collect(self, need: Callable[[bytes], int | None], limit: float) -> bytes:
        end = asyncio.get_running_loop().time() + limit
        while True:
            n = need(bytes(self._buf))
            if n and len(self._buf) >= n:
                out = bytes(self._buf[:n])
                del self._buf[:n]
                return out
            if not self.alive:
                raise ConnectionError("moduł się rozłączył")
            self._more.clear()
            await asyncio.wait_for(self._more.wait(), max(0.01, end - asyncio.get_running_loop().time()))

    # -------------------------------------------------------------- pytanie do falownika
    async def ask(self, body: bytes, need: Callable[[bytes], int | None], dev: int, addr: int, limit: float = REPLY_S) -> bytes:
        if not self.alive:
            raise ConnectionError("moduł się rozłączył")
        if self.kind == PLAIN:
            self._buf.clear()                   # spóźniona odpowiedź na poprzednie pytanie
            self.writer.write(body)
            await self.writer.drain()
            return await self._collect(need, limit)
        if time.monotonic() - self.beat > BEAT_S:
            self._beat()
        tid = self._send(dev, addr, FORWARD, body)
        self._wait[tid] = f = asyncio.get_running_loop().create_future()
        try:
            await self.writer.drain()
            out = await asyncio.wait_for(f, limit)
        finally:
            self._wait.pop(tid, None)
        if not out:
            raise TimeoutError("falownik nie odpowiedział modułowi")
        return out

    def close(self) -> None:
        if not self.alive:
            return
        self.alive = False
        self.writer.close()
        for f in self._wait.values():
            if not f.done():
                f.set_exception(ConnectionError("moduł się rozłączył"))
        self._more.set()
        if self._task is not asyncio.current_task():
            self._task.cancel()


class Hub:
    """Wspólny port TCP dla wszystkich modułów, które łączą się z tym samym adresem EMS."""

    pool: dict[tuple[Any, str], "Hub"] = {}

    def __init__(self, local: str):
        self.local, self.port = local, 0
        self.server: asyncio.Server | None = None
        self._lock = asyncio.Lock()              # dwa falowniki startują naraz, a port ma być otwarty raz
        self.links: dict[str, Link] = {}
        self.waiting: dict[str, asyncio.Event] = {}      # adresy, od których przyjmujemy połączenia

    @classmethod
    async def join(cls, local: str, ip: str) -> "Hub":
        key = (asyncio.get_running_loop(), local)
        hub = cls.pool.setdefault(key, cls(local))
        if ip in hub.waiting:
            raise ModuleError(f"moduł {ip} jest już używany przez inny falownik w EMS")
        hub.waiting[ip] = asyncio.Event()
        async with hub._lock:
            if hub.server is None:
                err: OSError | None = None
                for port in TCP_PORTS:
                    try:
                        hub.server = await asyncio.start_server(hub._accept, local, port)
                        hub.port = hub.server.sockets[0].getsockname()[1]
                        break
                    except OSError as e:
                        err = e
                if hub.server is None:
                    hub.waiting.pop(ip, None)
                    raise ModuleError(f"nie mogę otworzyć portu {TCP_PORTS[0]} na przyjęcie połączenia od modułu") from err
        return hub

    async def leave(self, ip: str) -> None:
        self.waiting.pop(ip, None)
        if link := self.links.pop(ip, None):
            link.close()
        async with self._lock:
            if not self.waiting and self.server:
                server, self.server = self.server, None
                server.close()
                for k in [k for k, h in self.pool.items() if h is self]:
                    del self.pool[k]

    async def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        ip = (writer.get_extra_info("peername") or ("",))[0]
        event = self.waiting.get(ip)
        if event is None:
            _LOGGER.info("EMS: odrzucam połączenie modułu Wi-Fi z %s, bo nie ma go wśród dodanych falowników", ip)
            writer.close()
            return
        if old := self.links.pop(ip, None):
            old.close()
        self.links[ip] = Link(reader, writer)
        event.set()

    def announce(self, ip: str) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setblocking(False)
            s.bind((self.local, 0))
            s.sendto(f"set>server={self.local}:{self.port};".encode(), (ip, UDP_PORT))


def _addresses(host: str) -> tuple[str, str]:
    """(adres modułu, nasz adres w tej samej sieci)."""
    ip = socket.gethostbyname(host)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ip, UDP_PORT))              # niczego nie wysyła, tylko wybiera kartę sieciową
        return ip, s.getsockname()[0]


class EybondLink:
    """Połączenie z jednym falownikiem przez moduł: pilnuje, żeby moduł był połączony, i pamięta działającą drogę (kod, adres)."""

    def __init__(self, host: str, routes: tuple[tuple[int, int], ...]):
        self.host, self.routes = host, routes
        self.ip = ""
        self.hub: Hub | None = None
        self.route: tuple[int, int] | None = None

    async def _link(self) -> Link:
        if self.hub is None:
            self.ip, local = await asyncio.get_running_loop().run_in_executor(None, _addresses, self.host)
            self.hub = await Hub.join(local, self.ip)
        hub, ip = self.hub, self.ip
        if (link := hub.links.get(ip)) and link.alive and link.kind:
            return link
        loop, start, sent = asyncio.get_running_loop(), asyncio.get_running_loop().time(), None
        while loop.time() - start < DIAL_S:
            link = hub.links.get(ip)
            if link and link.alive:
                try:
                    await link.hello()
                    return link
                except (OSError, TimeoutError) as err:
                    _LOGGER.debug("EMS moduł Wi-Fi %s: %s", ip, err)
                    link.close()
            hub.waiting[ip].clear()
            now = loop.time()
            if (sent is None and now - start >= GRACE_S) or (sent is not None and now - sent >= AGAIN_S):
                hub.announce(ip)
                sent = now
            until = GRACE_S - (now - start) if sent is None else AGAIN_S - (now - sent)
            try:
                await asyncio.wait_for(hub.waiting[ip].wait(), max(0.05, min(until, DIAL_S - (now - start))))
            except TimeoutError:
                pass
        raise ModuleError(f"moduł Wi-Fi {self.host} nie połączył się z EMS ({hub.local}:{hub.port}). Sprawdź adres modułu i to, czy jest w tej samej sieci")

    async def ask(self, body: bytes, need: Callable[[bytes], int | None], check: Callable[[bytes], Any], limit: float = REPLY_S) -> Any:
        """Wysyła pytanie i sprawdza odpowiedź funkcją `check`. Za pierwszym razem szuka działającej drogi do falownika."""
        link = await self._link()
        if link.kind == PLAIN:
            return check(await link.ask(body, need, 0, 0, limit))
        if self.route:
            return check(await link.ask(body, need, *self.route, limit))
        routes, last = list(self.routes), None
        if link.devcode and link.devcode not in {d for d, _a in routes}:
            routes += [(link.devcode, 255), (link.devcode, 1)]
        for route in routes:
            try:
                out = check(await link.ask(body, need, *route, limit))
            except ModbusError:
                self.route = route                 # falownik odpowiedział, choć „nie”
                raise
            except (OSError, TimeoutError) as err:
                last = err
                if not link.alive:
                    raise
                continue
            self.route = route
            return out
        raise last or TimeoutError()

    async def reset(self) -> None:
        if self.hub and (link := self.hub.links.pop(self.ip, None)):
            link.close()

    async def close(self) -> None:
        hub, self.hub = self.hub, None
        if hub:
            await hub.leave(self.ip)


class EybondModbus:
    """Modbus RTU przez moduł; ten sam interfejs co NetClient."""

    ROUTES = ((1, 255), (1, 1))

    def __init__(self, host: str, slave: int = 1, gap: float = 0.0):
        self.host, self.slave, self.gap, self.serial = host, slave, gap, 0
        self.link = EybondLink(host, self.ROUTES)
        self._lock = asyncio.Lock()

    async def execute(self, code: int, address: int, unit: int | None = None, count: int | None = None, data: Any = None):
        req, unit = request_pdu(code, address, count, data), self.slave if unit is None else unit
        adu = bytes([unit]) + req

        def check(frame: bytes):
            n = _reply_len(frame)
            if n is None or len(frame) < n:
                raise BadReply("niepełna odpowiedź falownika")
            return parse_pdu(req, NetClient._check_rtu(unit, frame[:n]))  # noqa: SLF001

        async with self._lock:
            for attempt in range(3):
                try:
                    return await self.link.ask(adu + get_crc(adu), _reply_len, check)
                except (ModbusError, ModuleError):
                    raise
                except (OSError, TimeoutError) as err:
                    if attempt == 2:
                        await self.link.reset()
                    if attempt == 2 or not (self.link.route or isinstance(err, ConnectionError)):
                        raise TimeoutError(f"moduł {self.host} działa, ale falownik za nim nie odpowiada. Sprawdź wybraną markę i kabel modułu") from err
                finally:
                    if self.gap:
                        await asyncio.sleep(self.gap)

    async def close(self) -> None:
        async with self._lock:
            await self.link.close()
