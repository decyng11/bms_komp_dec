"""Łącza kablowe do BMS baterii: port szeregowy (USB-RS485, USB-UART) i konwerter RS485 → sieć (przezroczysty TCP).

Jedno łącze obsługuje kilka baterii o różnych adresach: zapytania idą po kolei. Port otwierany na wyłączność, po błędzie zamykany
i otwierany od nowa przy następnym zapytaniu."""
from __future__ import annotations

import asyncio
import contextlib
import os
import re
from collections.abc import Callable
from typing import Any

from ..direct.port import SerialPortError, _open, port_key, valid_port

QUIET_S = 0.03
REPLY_S = 1.0
MAX_BUF = 16384
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")

Done = Callable[[bytes], "bytes | None"]


class LinkError(ConnectionError):
    """Łącza nie da się otworzyć albo zostało zerwane; `reason` jak w SerialPortError oraz „net”."""

    def __init__(self, reason: str, text: str) -> None:
        super().__init__(text)
        self.reason = reason


class NoReply(TimeoutError):
    """BMS nie odpowiedział poprawną ramką."""


def valid_host(host: Any) -> bool:
    return isinstance(host, str) and bool(_HOST.fullmatch(host)) and ".." not in host


class Link:
    """Wspólna część: kolejka zapytań, składanie odpowiedzi z kawałków."""

    baud = 9600

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.users = 0
        self._buf = bytearray()
        self._data = asyncio.Event()
        self._broken: BaseException | None = None
        self._last = 0.0

    # -- do uzupełnienia w klasach pochodnych
    async def _ensure(self) -> None:
        raise NotImplementedError

    async def _write(self, data: bytes) -> None:
        raise NotImplementedError

    def _drop(self) -> None:
        raise NotImplementedError

    def _feed(self, data: bytes) -> None:
        self._buf += data
        if len(self._buf) > MAX_BUF:
            del self._buf[: len(self._buf) - MAX_BUF]
        self._last = asyncio.get_running_loop().time()
        self._data.set()

    def _fail(self, err: BaseException) -> None:
        self._broken = err
        self._data.set()

    async def xfer(self, req: bytes, done: Done, *, reply_s: float = REPLY_S, size: int = 64, attempts: int = 2) -> bytes:
        """Wysyła zapytanie i czeka, aż `done(bufor)` odda kompletną, sprawdzoną odpowiedź."""
        async with self.lock:
            for n in range(attempts):
                try:
                    return await self._once(req, done, reply_s, size)
                except NoReply:
                    if n + 1 >= attempts:
                        raise
                except (OSError, SerialPortError) as err:
                    self._drop()
                    if isinstance(err, LinkError):
                        raise
                    reason = getattr(err, "reason", "failed")
                    if n + 1 >= attempts or isinstance(err, SerialPortError):
                        raise LinkError(reason, str(err)) from err
                except BaseException:
                    self._drop()                              # przerwane w połowie (wyłączenie): następny zacznie na czysto
                    raise
        raise NoReply("brak odpowiedzi")

    async def _once(self, req: bytes, done: Done, reply_s: float, size: int) -> bytes:
        loop = asyncio.get_running_loop()
        await self._ensure()
        guard = loop.time() + 1.0
        while (wait := self._last + QUIET_S - loop.time()) > 0 and loop.time() < guard:
            await asyncio.sleep(wait)
        self._buf.clear()
        await self._write(req)
        end = loop.time() + reply_s + (len(req) + size) * 10 / self.baud * 1.5
        while True:
            self._data.clear()
            if (hit := done(bytes(self._buf))) is not None:
                return hit
            if self._broken is not None:
                raise ConnectionError(f"połączenie zerwane: {self._broken}")
            left = end - loop.time()
            if left <= 0:
                raise NoReply(f"brak odpowiedzi (odebrano {len(self._buf)} B)")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._data.wait(), left)

    async def close(self) -> None:
        async with self.lock:
            self._drop()


class SerialLink(Link):
    def __init__(self, port: str, baud: int) -> None:
        super().__init__()
        self.port, self.baud = port, int(baud)
        self._fd: int | None = None

    def _on_readable(self) -> None:
        fd = self._fd
        if fd is None:
            return
        try:
            data = os.read(fd, 4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as err:
            data = b""
            self._broken = err
        if data:
            self._feed(data)
        else:
            asyncio.get_running_loop().remove_reader(fd)
            self._fail(self._broken or ConnectionError("port zamknięty"))

    async def _ensure(self) -> None:
        if self._fd is not None and self._broken is None:
            return
        self._drop()
        loop = asyncio.get_running_loop()
        fut = loop.run_in_executor(None, _open, self.port, self.baud)
        try:
            fd = await asyncio.shield(fut)
        except asyncio.CancelledError:
            # otwarcie dokończy się w tle: zamknij port, żeby nie został zablokowany
            def _late(f) -> None:
                if not f.cancelled() and f.exception() is None:
                    os.close(f.result())
            fut.add_done_callback(_late)
            raise
        self._fd, self._broken = fd, None
        self._buf.clear()
        loop.add_reader(fd, self._on_readable)

    async def _write(self, data: bytes) -> None:
        loop, pos = asyncio.get_running_loop(), 0
        limit = loop.time() + 2.0
        while pos < len(data):
            try:
                pos += os.write(self._fd, data[pos:])
            except BlockingIOError:
                if loop.time() > limit:
                    raise ConnectionError("port nie przyjmuje danych") from None
                await asyncio.sleep(0.005)

    def _drop(self) -> None:
        fd, self._fd = self._fd, None
        self._broken = None
        if fd is not None:
            with contextlib.suppress(Exception):
                asyncio.get_running_loop().remove_reader(fd)
            with contextlib.suppress(OSError):
                os.close(fd)


class TcpLink(Link):
    baud = 9600                          # na nieznaną prędkość za konwerterem: najwolniejsza typowa

    def __init__(self, host: str, port: int) -> None:
        super().__init__()
        self.host, self.port = host, int(port)
        self._w: asyncio.StreamWriter | None = None
        self._task: asyncio.Task | None = None

    async def _reader(self, r: asyncio.StreamReader) -> None:
        try:
            while data := await r.read(4096):
                self._feed(data)
            self._fail(ConnectionError("konwerter zamknął połączenie"))
        except (OSError, asyncio.IncompleteReadError) as err:
            self._fail(err)

    async def _ensure(self) -> None:
        if self._w is not None and self._broken is None:
            return
        self._drop()
        try:
            async with asyncio.timeout(6):
                r, w = await asyncio.open_connection(self.host, self.port)
        except (OSError, TimeoutError) as err:
            raise LinkError("net", f"Nie można połączyć się z konwerterem {self.host}:{self.port}") from err
        self._w, self._broken = w, None
        self._buf.clear()
        self._task = asyncio.get_running_loop().create_task(self._reader(r), name="ems-bms-tcp")

    async def _write(self, data: bytes) -> None:
        self._w.write(data)
        await self._w.drain()

    def _drop(self) -> None:
        w, self._w, t, self._task = self._w, None, self._task, None
        self._broken = None
        if t is not None:
            t.cancel()
        if w is not None:
            with contextlib.suppress(Exception):
                w.close()


class Links:
    """Wspólne łącza: kilka baterii na jednym kablu używa jednego portu."""

    def __init__(self) -> None:
        self._all: dict[tuple, Link] = {}

    @staticmethod
    def key(cfg: dict[str, Any]) -> tuple:
        if cfg.get("via") == "tcp":
            return ("tcp", str(cfg["host"]).lower(), int(cfg["port"]))
        return ("serial", port_key(str(cfg["port"])))

    def acquire(self, cfg: dict[str, Any]) -> Link:
        key = self.key(cfg)
        link = self._all.get(key)
        if link is None:
            if key[0] == "tcp":
                if not valid_host(cfg["host"]):
                    raise LinkError("net", "Nieprawidłowy adres konwertera")
                link = TcpLink(cfg["host"], cfg["port"])
            else:
                if not valid_port(cfg["port"]):
                    raise LinkError("missing", "Nieprawidłowa nazwa portu")
                link = SerialLink(cfg["port"], int(cfg.get("baud") or 9600))
            self._all[key] = link
        elif isinstance(link, SerialLink) and int(cfg.get("baud") or 9600) != link.baud:
            raise LinkError("busy", f"Na tym kablu pracuje już bateria z prędkością {link.baud} b/s")
        link.users += 1
        return link

    async def release(self, link: Link) -> None:
        link.users -= 1
        if link.users <= 0:
            for k, v in list(self._all.items()):
                if v is link:
                    del self._all[k]
            await link.close()
