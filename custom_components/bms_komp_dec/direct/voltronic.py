"""Falowniki Voltronic (Axpert, MPP Solar, InfiniSolar V i ich kopie): polecenia tekstowe PI30 i PI18 podane jako zwykłe rejestry.

Mapa YAML czyta je jak każdy inny falownik. Odczyty (f32, po dwa rejestry): 100 + 2·n według LIVE, 200… drugie wejście PV,
300 tryb (1 = praca z sieci, 2 = z baterii, 0 = inny), 400 moc znamionowa, 402 protokół (30 / 18), 500 produkcja dziś [kWh]. Ustawienia (u16):
1000 źródło zasilania domu (0 sieć, 1 słońce, 2 słońce → bateria → sieć), 1001 źródło ładowania (0 sieć, 1 najpierw słońce,
2 słońce i sieć, 3 tylko słońce), 1002 prąd ładowania z sieci [A]. Protokół falownik zdradza sam (QPI albo ^P005PI).
Układ odpowiedzi: ha-dessmonitor i mpp-solar (MIT)."""
from __future__ import annotations

import asyncio
import math
import struct
import time

from typing import Any

from homeassistant.util import dt as dt_util

from .eybond import EybondLink, ModuleError, TRANSPORT as EYBOND
from .mbnet import BadReply
from .pysolarman.umodbus.exceptions import IllegalDataAddressError, IllegalDataValueError, IllegalFunctionError

PROTO = "voltronic"
LIVE = ("grid_v", "grid_hz", "out_v", "out_hz", "load_va", "load_w", "load_pct", "bat_v", "charge_a", "discharge_a", "soc", "temp",
        "pv1_w", "pv1_v", "pv1_a")
PV2 = ("pv2_w", "pv2_v", "pv2_a")
GROUPS = {100: ("live", LIVE), 200: ("pv2", PV2), 300: ("mode", ("mode",)), 400: ("rating", ("rated_w", "proto")), 500: ("day", ("pv_today",))}
SETTINGS = {1000: "out", 1001: "chg", 1002: "ac_a"}
ROUTES = ((2452, 1), (2452, 255), (258, 255))
CACHE_S = 3.0
STUFF = frozenset((0x28, 0x0A, 0x0D))


def crc(data: bytes) -> bytes:
    r = 0
    for b in data:
        r ^= b << 8
        for _ in range(8):
            r = (r << 1 ^ 0x1021) & 0xFFFF if r & 0x8000 else r << 1 & 0xFFFF
    return struct.pack(">H", r)


def stuffed(data: bytes) -> bytes:
    return bytes(b + 1 if b in STUFF else b for b in crc(data))


def frame30(cmd: str) -> bytes:
    return cmd.encode() + stuffed(cmd.encode()) + b"\r"


def frame18(cmd: str, setter: bool = False) -> bytes:
    body = f"^{'S' if setter else 'P'}{len(cmd) + 3:03d}{cmd}".encode()
    return body + crc(body) + b"\r"


def need(buf: bytes) -> int | None:
    """Długość odpowiedzi po jej początku."""
    if buf[:2] in (b"^0", b"^1"):
        return 5
    if buf[:2] == b"^D":
        return 5 + int(buf[2:5]) if len(buf) >= 5 and buf[2:5].isdigit() else None
    return buf.find(b"\r") + 1 or None


def text(buf: bytes) -> str:
    """Treść sprawdzonej odpowiedzi: PI30 bez „(”, PI18 bez „^Dnnn”; „^0”/„^1” zostają."""
    n = need(buf)
    if not n or len(buf) < n or n < 4:
        raise BadReply("niepełna odpowiedź falownika")
    body, got = buf[:n - 3], buf[n - 3:n - 1]
    if got not in (crc(body), stuffed(body)):
        raise BadReply("błędna suma kontrolna")
    s = body.decode("ascii", "replace")
    if s.startswith("("):
        return s[1:]
    if s.startswith("^D"):
        return s[5:]
    if s in ("^0", "^1"):
        return s
    raise BadReply("to nie jest odpowiedź falownika Voltronic")


def _num(s: str) -> float | None:
    try:
        return float(s)
    except ValueError:
        return None


class _Tcp:
    """Konwerter RS232 → Wi-Fi/LAN w trybie przezroczystym."""

    def __init__(self, host: str, port: int):
        self.host, self.port, self._rw = host, port, None

    async def ask(self, body: bytes, need, check, limit: float = 5.0):
        if self._rw is None:
            self._rw = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), 6.0)
        r, w = self._rw
        w.write(body)
        await w.drain()
        buf = b""
        async with asyncio.timeout(limit):
            while not (n := need(buf)) or len(buf) < n:
                if not (data := await r.read(512)):
                    raise ConnectionError("konwerter zamknął połączenie")
                buf += data
        return check(buf)

    async def reset(self) -> None:
        rw, self._rw = self._rw, None
        if rw:
            rw[1].close()

    close = reset


class VoltronicClient:
    """Interfejs jak NetClient: `execute(3/4, adres, count=…)` czyta, `execute(6/16, 1000…1002, data=…)` ustawia."""

    def __init__(self, host: str, port: int, transport: str):
        self.host, self.serial = host, 0
        self.link = EybondLink(host, ROUTES) if transport == EYBOND else _Tcp(host, port)
        self.proto: int | None = None
        self.amps: list[str] | None = None
        self._lock = asyncio.Lock()
        self._cache: dict[str, tuple[float, dict[str, float | None]]] = {}

    async def _say(self, cmd: str, setter: bool = False) -> str:
        body = frame18(cmd, setter) if self.proto == 18 else frame30(cmd)
        for attempt in range(2):
            try:
                out = await self.link.ask(body, need, text)
                break
            except ModuleError:
                raise
            except (OSError, TimeoutError) as err:
                if attempt:
                    await self.link.reset()
                    raise TimeoutError(f"falownik {self.host} nie odpowiada na {cmd[:6]}") from err
        if out in ("NAK", "^0"):
            raise IllegalDataValueError() if setter else IllegalFunctionError()
        return out

    async def _detect(self) -> None:
        last: Exception | None = None
        for proto, ask, good in ((30, frame30("QPI"), ("PI30", "PI41")), (18, frame18("PI"), ("18",))):
            try:
                got = await self.link.ask(ask, need, text)
            except ModuleError:                    # moduł w ogóle się nie zgłosił: drugi protokół nic nie zmieni
                raise
            except (OSError, TimeoutError):
                continue
            if got in good:
                self.proto = proto
                return
            last = TimeoutError(f"falownik używa protokołu „{got}”, a EMS zna PI30 i PI18")
        await self.link.reset()
        raise last or TimeoutError(f"falownik {self.host} nie odpowiada. Sprawdź wybraną markę i kabel modułu")

    # -------------------------------------------------------------- odczyty
    async def _group(self, name: str) -> dict[str, float | None]:
        hit = self._cache.get(name)
        if hit and time.monotonic() - hit[0] < CACHE_S:
            return hit[1]
        out = await getattr(self, f"_{name}{self.proto}")()
        self._cache[name] = (time.monotonic(), out)
        return out

    async def _live30(self):
        f = [_num(x) for x in (await self._say("QPIGS")).split()]
        if len(f) < 16:
            raise BadReply("za krótka odpowiedź QPIGS")
        pv = f[19] if len(f) > 20 and f[19] is not None else None
        if pv is None or (pv == 0 and f[12]):              # starsze modele: tylko prąd ładowania z PV po stronie baterii
            pv = (f[12] or 0) * (f[8] or 0)
        return dict(zip(LIVE, (f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[8], f[9], f[15], f[10], f[11], pv, f[13], pv / f[13] if f[13] else 0.0)))

    async def _pv230(self):
        f = [_num(x) for x in (await self._say("QPIGS2")).split()]
        if len(f) == 3:
            return {"pv2_a": f[0], "pv2_v": f[1], "pv2_w": f[2]}
        if len(f) == 13:
            return {"pv2_a": f[0], "pv2_v": f[1], "pv2_w": f[3]}
        raise IllegalDataAddressError()

    async def _mode30(self):
        m = (await self._say("QMOD"))[:1]
        return {"mode": {"L": 1.0, "B": 2.0}.get(m, 0.0)}

    async def _rating30(self):
        f = (await self._say("QPIRI")).split()
        if len(f) < 18:
            raise BadReply("za krótka odpowiedź QPIRI")
        return {"rated_w": _num(f[6]), "proto": 30.0, "out": _num(f[16]), "chg": _num(f[17]), "ac_a": _num(f[13])}

    async def _day30(self):
        v = _num(await self._say("QED" + dt_util.now().strftime("%Y%m%d")))
        return {"pv_today": None if v is None else v / 1000.0}

    async def _live18(self):
        f = [_num(x) for x in (await self._say("GS")).split(",")]
        if len(f) < 20:
            raise BadReply("za krótka odpowiedź GS")
        t = lambda i: None if f[i] is None else f[i] / 10.0  # noqa: E731
        self._cache["pv2"] = (time.monotonic(), {"pv2_w": f[17], "pv2_v": t(19), "pv2_a": (f[17] or 0) / t(19) if t(19) else 0.0})
        return dict(zip(LIVE, (t(0), t(1), t(2), t(3), f[4], f[5], f[6], t(7), f[11], f[10], f[12], f[13], f[16], t(18), (f[16] or 0) / t(18) if t(18) else 0.0)))

    async def _pv218(self):
        await self._live18()
        return self._cache["pv2"][1]

    async def _mode18(self):
        return {"mode": {"02": 1.0, "05": 1.0, "03": 2.0}.get((await self._say("MOD")).strip().zfill(2), 0.0)}

    async def _rating18(self):
        f = (await self._say("PIRI")).split(",")
        if len(f) < 19:
            raise BadReply("za krótka odpowiedź PIRI")
        out, chg = _num(f[17]), _num(f[18])
        return {"rated_w": _num(f[6]), "proto": 18.0, "out": None if out is None else out + 1, "chg": None if chg is None else chg + 1, "ac_a": _num(f[14])}

    async def _day18(self):
        v = _num(await self._say("ED" + dt_util.now().strftime("%Y%m%d")))
        return {"pv_today": None if v is None else v / 1000.0}

    # -------------------------------------------------------------- interfejs rejestrów
    async def execute(self, code: int, address: int, unit: int | None = None, count: int | None = None, data: Any = None):
        async with self._lock:
            if self.proto is None:
                await self._detect()
            if code in (6, 16):
                values = list(data) if isinstance(data, (list, tuple)) else [data]
                for k, v in enumerate(values):
                    await self._set(address + k, int(v))
                return len(values)
            return [w for a in self._cells(address, count or 1) for w in await self._cell(*a)]

    @staticmethod
    def _cells(address: int, count: int):
        """Rozkłada zakres na pola: (adres pola, pierwsze słowo, liczba słów)."""
        at, end = address, address + count
        while at < end:
            if at in SETTINGS:
                yield at, 0, 1
                at += 1
                continue
            base = at // 100 * 100
            if base not in GROUPS or (at - base) // 2 >= len(GROUPS[base][1]):
                raise IllegalDataAddressError()
            first, n = (at - base) % 2, min(end - at, 2 - (at - base) % 2)
            yield at - first, first, n
            at += n

    async def _cell(self, at: int, first: int, n: int) -> list[int]:
        if at in SETTINGS:
            v = (await self._group("rating")).get(SETTINGS[at])
            return [0xFFFF if v is None else int(v)]
        base = at // 100 * 100
        name, fields = GROUPS[base]
        v = (await self._group(name)).get(fields[(at - base) // 2])
        return list(struct.unpack(">HH", struct.pack(">f", math.nan if v is None else v)))[first:first + n]

    async def _set(self, address: int, value: int) -> None:
        if address not in SETTINGS:
            raise IllegalDataAddressError()
        key = SETTINGS[address]
        now = (await self._group("rating")).get(key)
        if key == "ac_a":
            if self.amps is None:
                try:
                    self.amps = [x for x in (await self._say("QMUCHGCR" if self.proto == 30 else "MUCHGCR")).replace(",", " ").split() if x.isdigit()]
                except IllegalFunctionError:
                    self.amps = []
            allowed = sorted(int(x) for x in self.amps if 0 < int(x) <= 99) or [2, 10, 20, 30]
            value = max([a for a in allowed if a <= value] or allowed[:1])       # falownik przyjmuje tylko wartości ze swojej listy
            cmd = f"MUCHGC0{value:02d}" if self.proto == 30 else f"MUCHGC0,{value:03d}"
        elif self.proto == 30:
            cmd = f"POP{value:02d}" if key == "out" else f"PCP{value:02d}"
        elif key == "out":
            value = max(1, value)                          # PI18 nie ma „najpierw sieć”: najbliższe jest „słońce, potem sieć”
            cmd = f"POP{value - 1}"
        else:
            value = max(1, value)
            cmd = f"PCP0,{value - 1}"
        if now == value:
            return
        await self._say(cmd, True)
        self._cache.pop("rating", None)

    async def close(self) -> None:
        async with self._lock:
            await self.link.close()
