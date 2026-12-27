"""Sterowniki BMS po kablu (RS485, RS232, UART). Tylko odczyt: żaden sterownik nie wysyła ustawień ani poleceń przełączania.

Trafiły tu wyłącznie protokoły, których rozkład danych zgadza się w co najmniej dwóch niezależnych źródłach (lista źródeł:
ZRODLA.md). Każda odpowiedź ma sprawdzaną sumę kontrolną i długość; odczyt, w którym suma ogniw nie zgadza się z napięciem
baterii, jest odrzucany — to znak, że BMS mówi innym protokołem."""
from __future__ import annotations

import asyncio
import struct
from typing import Any

from .link import Link, NoReply
from .sample import clean, problem, usable


def _table() -> list[int]:
    out = []
    for n in range(256):
        for _ in range(8):
            n = (n >> 1) ^ 0xA001 if n & 1 else n >> 1
        out.append(n)
    return out


_CRC = _table()


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc = (crc >> 8) ^ _CRC[(crc ^ b) & 0xFF]
    return crc


class WrongData(ValueError):
    """BMS odpowiedział, ale treść nie pasuje do protokołu."""


# ------------------------------------------------------------------ ramki


def modbus_req(slave: int, fc: int, addr: int, count: int) -> bytes:
    b = struct.pack(">BBHH", slave, fc, addr, count)
    return b + struct.pack("<H", crc16(b))


def modbus_done(slave: int, fc: int, nbytes: int):
    size = nbytes + 5

    def done(buf: bytes) -> bytes | None:
        for i in range(len(buf) - 4):
            if buf[i] != slave:
                continue
            if buf[i + 1] == fc and buf[i + 2] == (nbytes & 0xFF):
                f = buf[i:i + size]
                if len(f) == size and crc16(f[:-2]) == struct.unpack("<H", f[-2:])[0]:
                    return f[3:-2]
            elif buf[i + 1] == (fc | 0x80):
                f = buf[i:i + 5]
                if len(f) == 5 and crc16(f[:-2]) == struct.unpack("<H", f[-2:])[0]:
                    raise WrongData(f"BMS odmówił odczytu (kod {f[2]})")
        return None
    return done


async def modbus(link: Link, slave: int, addr: int, count: int, fc: int = 3, resp: int | None = None, **kw) -> bytes:
    n = (count + 7) // 8 if fc in (1, 2) else count * 2
    return await link.xfer(modbus_req(slave, fc, addr, count), modbus_done(resp if resp is not None else slave, fc, n), size=n + 5, **kw)


def ascii_len(n: int) -> str:
    chk = (-(((n >> 8) & 0xF) + ((n >> 4) & 0xF) + (n & 0xF))) & 0xF
    return f"{chk:X}{n:03X}"


def ascii_req(ver: int, addr: int, cid2: int, info: str = "") -> bytes:
    body = f"{ver:02X}{addr:02X}46{cid2:02X}{ascii_len(len(info))}{info}"
    return f"~{body}{(-sum(body.encode())) & 0xFFFF:04X}\r".encode()


def ascii_done(ver: int, addr: int):
    head = f"~{ver:02X}{addr:02X}46".encode()

    def done(buf: bytes) -> bytes | None:
        pos = 0
        while (i := buf.find(b"~", pos)) >= 0:
            j = buf.find(b"\r", i)
            if j < 0:
                return None
            pos = i + 1
            f = buf[i:j]
            if len(f) < 17 or f[:7].upper() != head:
                continue
            try:
                if (-sum(f[1:-4])) & 0xFFFF != int(f[-4:], 16):
                    continue
                n = int(f[10:13], 16)
                if len(f) != 17 + n or ascii_len(n) != f[9:13].decode().upper():
                    continue
                rtn = int(f[7:9], 16)
                info = bytes.fromhex(f[13:-4].decode())
            except ValueError:
                continue
            if rtn in (0x42, 0x44):                          # echo własnego zapytania
                continue
            if rtn:
                raise WrongData(f"BMS odmówił odczytu (kod {rtn:02X})")
            return info
        return None
    return done


async def ascii_get(link: Link, ver: int, addr: int, cid2: int, info: str = "", **kw) -> bytes:
    return await link.xfer(ascii_req(ver, addr, cid2, info), ascii_done(ver, addr), size=320, **kw)


# ------------------------------------------------------------------ pomocnicze


class Rd:
    """Czytanie bajtów po kolei; za krótka ramka = WrongData."""

    def __init__(self, b: bytes) -> None:
        self.b, self.p = b, 0

    def take(self, n: int) -> bytes:
        if self.p + n > len(self.b):
            raise WrongData("za krótka odpowiedź")
        v = self.b[self.p:self.p + n]
        self.p += n
        return v

    def u(self, n: int = 2) -> int:
        return int.from_bytes(self.take(n), "big")

    def s(self, n: int = 2) -> int:
        return int.from_bytes(self.take(n), "big", signed=True)

    @property
    def left(self) -> int:
        return len(self.b) - self.p


def bits(code: int, table: dict[int, tuple]) -> list[dict[str, str]]:
    return [problem(*spec) for bit, spec in table.items() if code >> bit & 1]


def text(b: bytes) -> str:
    out = ""
    for c in b.decode("ascii", "ignore"):
        if not c.isprintable():
            break
        out += c
    return out.strip()


def k01(v: int) -> float:
    return round((v - 2731) / 10, 1)


class Driver:
    key = ""
    name = ""
    hint = ""
    bauds: tuple[int, ...] = (9600,)
    addrs: tuple[int, ...] = (1,)          # adresy sprawdzane przy wykrywaniu
    addr_max = 15
    addr_min = 0
    has_addr = True

    def __init__(self, link: Link, addr: int) -> None:
        self.link, self.addr = link, addr
        self.info: dict[str, str] = {}
        self._n = 0

    async def poll(self) -> dict[str, Any]:
        raise NotImplementedError

    async def about(self) -> dict[str, str]:
        return {}

    async def read(self) -> dict[str, Any]:
        try:
            s = clean(await self.poll())
        except (struct.error, IndexError) as err:
            raise WrongData("za krótka odpowiedź") from err
        if not usable(s):
            raise WrongData("odpowiedź nie zawiera danych baterii")
        good = [c for c in s["cells"] if c is not None]
        if len(good) > 1 and len(good) == len(s["cells"]) and s["voltage"] and abs(sum(good) - s["voltage"]) > max(1.0, 0.08 * s["voltage"]):
            raise WrongData("napięcia ogniw nie zgadzają się z napięciem baterii")
        self._n += 1
        return s

    async def extra(self, get, keep: list, every: int = 5) -> list:
        """Dane dodatkowe (alarmy) co kilka odczytów; brak odpowiedzi nie psuje głównego odczytu."""
        if self._n % every == 0:
            try:
                keep[:] = await get()
            except (NoReply, WrongData, struct.error, IndexError, ValueError):
                keep.clear()
        return list(keep)


# ------------------------------------------------------------------ JK

_JK = {0: ("other", "warn", "Rezystancja przewodów pomiarowych"), 1: ("fet_ot",), 2: ("other", "warn", "Liczba ogniw inna niż w ustawieniach"),
       4: ("other", "info", "Bateria naładowana do pełna"), 5: ("pack_ov",), 6: ("charge_oc",), 7: ("short_circuit",), 8: ("charge_ot",), 9: ("charge_ut",),
       10: ("comm_failure", "fault"), 11: ("cell_uv",), 12: ("pack_uv",), 13: ("discharge_oc",), 14: ("short_circuit",), 15: ("discharge_ot",),
       16: ("fet_failure", "fault"), 17: ("fet_failure", "fault"), 21: ("system_ot",), 22: ("sensor_failure", "fault"), 25: ("discharge_oc",),
       26: ("discharge_oc",), 27: ("discharge_ut",)}


def _jk_sample(d: bytes, order: str) -> dict[str, Any]:
    """Wspólny rozkład JK (32 ogniwa): rejestry od 0x1200 (order „>”) albo ramka 55AAEB90 bez 6 bajtów nagłówka („<”)."""
    def g(fmt: str, off: int):
        return struct.unpack_from(order + fmt, d, off)[0]
    cells = [g("H", 2 * i) / 1000 for i in range(32)]
    # U8+U8: w rejestrach starszy bajt jest pierwszy, w ramce tak samo leżą po kolei
    return {
        "voltage": g("I", 0x90) / 1000, "current": g("i", 0x98) / 1000, "soc": d[0xA7], "soh": d[0xB8], "cycles": g("I", 0xB0),
        "remain_ah": g("I", 0xA8) / 1000, "cap_ah": g("I", 0xAC) / 1000, "cells": cells, "bal_a": g("h", 0xA4) / 1000,
        "temps": [{"v": g("h", 0x8A) / 10, "k": "mosfet"}, {"v": g("h", 0x9C) / 10, "k": "cell"}, {"v": g("h", 0x9E) / 10, "k": "cell"}],
        "bal": d[0xA6] != 0, "chg": d[0xC0] == 1, "dsg": d[0xC1] == 1, "problems": bits(g("I", 0xA0), _JK),
    }


class JkPb(Driver):
    key, name = "jk_pb", "JK (Jikong) PB / Inverter BMS — RS485"
    hint = "Gniazdo RS485-1 (RJ45) BMS-a z numerem 1–15 na przełącznikach. Numer 0 to praca „master” — wtedy magistralą rządzi BMS i odczyt po kablu nie działa."
    bauds, addrs = (115200,), tuple(range(1, 16))
    addr_min = 1

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self.mode = ""                                      # "regs" rejestry, "frame" ramka stanu

    async def _regs(self) -> dict[str, Any]:
        a = await modbus(self.link, self.addr, 0x1200, 64)
        b = await modbus(self.link, self.addr, 0x1280, 35)
        return _jk_sample(a + b, ">")

    async def _frame(self) -> dict[str, Any]:
        """Zapytanie o ramkę stanu, którym BMS-y JK odpytują się nawzajem. Nic nie zmienia w BMS-ie (rejestr 0x1620 to żądanie odczytu)."""
        q = bytes([self.addr]) + bytes.fromhex("1016200001020000")
        q += struct.pack("<H", crc16(q))

        def done(buf: bytes) -> bytes | None:
            i = buf.find(b"\x55\xaa\xeb\x90\x02")
            f = buf[i:i + 300] if i >= 0 else b""
            # cała odpowiedź: 300 B + 0 + potwierdzenie 8 B
            if len(f) == 300 and len(buf) >= i + 309 and sum(f[:299]) & 0xFF == f[299]:
                return f
            return None
        f = await self.link.xfer(q, done, size=330)
        await asyncio.sleep(0.02)
        return _jk_sample(f[6:], "<")

    async def poll(self) -> dict[str, Any]:
        order = [self.mode] if self.mode else ["regs", "frame"]
        last: Exception | None = None
        for m in order:
            try:
                s = await (self._regs() if m == "regs" else self._frame())
                if not 0.5 <= s["voltage"] <= 1500:
                    raise WrongData("odpowiedź bez napięcia baterii")
                self.mode = m
                return s
            except (NoReply, WrongData) as err:
                last = err
        self.mode = ""                                      # następnym razem spróbuj obu sposobów
        raise last

    async def about(self) -> dict[str, str]:
        d = await modbus(self.link, self.addr, 0x1400, 20)
        return {"model": text(d[:16]), "hw": text(d[16:24]), "sw": text(d[24:32])}


class JkUart(Driver):
    key, name = "jk_uart", "JK (Jikong) BD/B — gniazdo GPS/UART-TTL"
    hint = "Gniazdo GPS (4 pin). Potrzebna przejściówka JK RS485 albo USB-UART 3,3 V — nie podłączaj pinu z pełnym napięciem baterii."
    bauds, has_addr = (115200,), False

    REQ = bytes.fromhex("4e5700130000000006030000000000006800000129")
    _LEN = {0x80: 2, 0x81: 2, 0x82: 2, 0x83: 2, 0x84: 2, 0x85: 1, 0x86: 1, 0x87: 2, 0x89: 4, 0x8A: 2, 0x8B: 2, 0x8C: 2}
    _AL = {0: ("low_soc", "warn"), 1: ("fet_ot",), 2: ("pack_ov",), 3: ("pack_uv",), 4: ("system_ot",), 5: ("charge_oc",), 6: ("discharge_oc",),
           7: ("cell_imbalance", "warn"), 8: ("system_ot",), 9: ("system_ut",), 10: ("cell_ov",), 11: ("cell_uv",)}

    @staticmethod
    def done(buf: bytes) -> bytes | None:
        i = -1
        while (i := buf.find(b"NW", i + 1)) >= 0:
            if len(buf) < i + 4:
                return None
            n = int.from_bytes(buf[i + 2:i + 4], "big") + 2
            f = buf[i:i + n]
            if n > 40 and len(f) == n and sum(f[:-4]) & 0xFFFF == int.from_bytes(f[-2:], "big"):
                return f
        return None

    async def poll(self) -> dict[str, Any]:
        f = await self.link.xfer(self.REQ, self.done, size=320)
        r = Rd(f[11:-9])
        if r.u(1) != 0x79:
            raise WrongData("nieznany układ odpowiedzi")
        raw = r.take(r.u(1))
        cells = [int.from_bytes(raw[i + 1:i + 3], "big") / 1000 for i in range(0, len(raw) - 2, 3)]
        v: dict[int, int] = {}
        while r.left:
            tag = r.u(1)
            if tag not in self._LEN:
                break
            v[tag] = r.u(self._LEN[tag])
        if 0x83 not in v or 0x84 not in v:
            raise WrongData("nieznany układ odpowiedzi")
        # wersja protokołu jest na końcu danych: C0 xx
        proto = 1 if f[-11:-9] == b"\xc0\x01" else 0
        cur = v[0x84]
        amps = ((cur & 0x7FFF) / 100 * (1 if cur & 0x8000 else -1)) if proto else (10000 - cur) / 100
        # pojemność: znacznik AA (4 bajty, Ah) stoi zaraz za A9 (liczba ogniw)
        cap = None
        j = f.find(b"\xa9", 11 + len(raw))
        if j > 0 and f[j + 2:j + 3] == b"\xaa":
            cap = int.from_bytes(f[j + 3:j + 7], "big")
        t = [{"v": x if x <= 100 else 100 - x, "k": k} for x, k in ((v.get(0x80), "mosfet"), (v.get(0x81), "ambient"), (v.get(0x82), "cell")) if x is not None]
        st = v.get(0x8C, 0)
        return {"voltage": v[0x83] / 100, "current": amps, "soc": v.get(0x85), "cycles": v.get(0x87), "cap_ah": cap, "cells": cells, "temps": t,
                "chg": bool(st & 1), "dsg": bool(st & 2), "bal": bool(st & 4), "problems": bits(v.get(0x8B, 0), self._AL)}


# ------------------------------------------------------------------ JBD


class Jbd(Driver):
    key, name = "jbd", "JBD / Xiaoxiang / Overkill / LLT — UART lub RS485"
    hint = "Gniazdo UART (USB-UART) albo RS485. BMS śpi po dłuższym postoju — obudź go ładowaniem lub obciążeniem."
    bauds, has_addr = (9600,), False
    _AL = {0: ("cell_ov",), 1: ("cell_uv",), 2: ("pack_ov",), 3: ("pack_uv",), 4: ("charge_ot",), 5: ("charge_ut",), 6: ("discharge_ot",), 7: ("discharge_ut",),
           8: ("charge_oc",), 9: ("discharge_oc",), 10: ("short_circuit",), 11: ("afe_failure", "fault"), 12: ("fet_locked", "info")}

    async def _get(self, reg: int) -> bytes:
        q = bytes([0xDD, 0xA5, reg, 0]) + struct.pack(">H", (0x10000 - reg) & 0xFFFF) + b"\x77"

        def done(buf: bytes) -> bytes | None:
            i = -1
            while (i := buf.find(bytes([0xDD, reg]), i + 1)) >= 0:
                if len(buf) < i + 4:
                    return None
                n = buf[i + 3]
                f = buf[i:i + n + 7]
                if len(f) == n + 7 and f[-1] == 0x77 and (sum(f[2:4 + n]) + int.from_bytes(f[4 + n:6 + n], "big")) & 0xFFFF == 0:
                    if f[2]:
                        raise WrongData(f"BMS odmówił odczytu (kod {f[2]:02X})")
                    return f[4:4 + n]
            return None
        return await self.link.xfer(q, done, size=80)

    async def poll(self) -> dict[str, Any]:
        d = await self._get(0x03)
        v, i, rem, cap, cyc = struct.unpack_from(">HhHHH", d)
        bal, prot = int.from_bytes(d[12:16], "big"), int.from_bytes(d[16:18], "big")
        soc, fet, n, nt = d[19], d[20], d[21], d[22]
        temps = [k01(int.from_bytes(d[23 + 2 * j:25 + 2 * j], "big")) for j in range(nt) if len(d) >= 25 + 2 * j]
        flag = d[23 + 2 * nt] if len(d) > 23 + 2 * nt else 0
        div = 10 if flag & 0x80 else 100                     # duże modele: prąd i pojemność w dziesiątych
        c = await self._get(0x04)
        cells = [int.from_bytes(c[2 * j:2 * j + 2], "big") / 1000 for j in range(min(n, len(c) // 2))]
        return {"voltage": v / 100, "current": i / div, "remain_ah": rem / div, "cap_ah": cap / div, "cycles": cyc, "soc": soc, "cells": cells,
                "temps": [{"v": t, "k": "cell"} for t in temps], "chg": bool(fet & 1), "dsg": bool(fet & 2), "bal": bal != 0, "problems": bits(prot, self._AL)}

    async def about(self) -> dict[str, str]:
        return {"model": text(await self._get(0x05))}


# ------------------------------------------------------------------ Daly


class DalyUart(Driver):
    key, name = "daly_uart", "Daly — UART lub RS485 (ramki A5)"
    hint = "Gniazdo UART/485 BMS-a Daly. Gdy BMS milczy, obudź go przyciskiem lub ładowaniem."
    bauds, has_addr = (9600,), False

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self._st: tuple[int, int, int] | None = None
        self._cap: float | None = None
        self._al: list = []
        self._host = 0x40                                   # numer pytającego: 0x40 (komputer) albo 0x80 (Bluetooth)

    async def _get(self, cmd: int, frames: int = 1) -> bytes:
        q = bytes([0xA5, self._host, cmd, 8]) + bytes(8)
        q += bytes([sum(q) & 0xFF])

        def done(buf: bytes) -> bytes | None:
            out, i = [], 0
            while i + 13 <= len(buf):
                f = buf[i:i + 13]
                if f[0] == 0xA5 and f[1] == 0x01 and f[2] == cmd and f[3] == 8 and sum(f[:12]) & 0xFF == f[12]:
                    out.append(f[4:12])
                    i += 13
                    if len(out) == frames:
                        return b"".join(out)
                else:
                    i += 1
            return None
        return await self.link.xfer(q, done, size=13 * frames)

    async def _alarms(self) -> list[dict[str, str]]:
        d = await self._get(0x98)
        out = []
        for byte, table in ((0, ((0x01, "cell_ov", "warn"), (0x02, "cell_ov", "protect"), (0x04, "cell_uv", "warn"), (0x08, "cell_uv", "protect"),
                                 (0x10, "pack_ov", "warn"), (0x20, "pack_ov", "protect"), (0x40, "pack_uv", "warn"), (0x80, "pack_uv", "protect"))),
                            (1, ((0x01, "charge_ot", "warn"), (0x02, "charge_ot", "protect"), (0x04, "charge_ut", "warn"), (0x08, "charge_ut", "protect"),
                                 (0x10, "discharge_ot", "warn"), (0x20, "discharge_ot", "protect"), (0x40, "discharge_ut", "warn"), (0x80, "discharge_ut", "protect"))),
                            (2, ((0x01, "charge_oc", "warn"), (0x02, "charge_oc", "protect"), (0x04, "discharge_oc", "warn"), (0x08, "discharge_oc", "protect"),
                                 (0x40, "low_soc", "warn"), (0x80, "low_soc", "protect")))):
            out += [problem(k, lv) for m, k, lv in table if d[byte] & m]
        return out

    async def poll(self) -> dict[str, Any]:
        try:
            v, _, i, soc = struct.unpack(">HHHH", await self._get(0x90))
        except NoReply:
            self._host ^= 0xC0                              # część modeli odpowiada tylko na drugi numer
            v, _, i, soc = struct.unpack(">HHHH", await self._get(0x90))
        if self._st is None or self._n % 10 == 0:
            d = await self._get(0x94)
            n, nt = d[0], d[1]
            if not 1 <= n <= 48 or nt > 16:
                raise WrongData("nieprawidłowa liczba ogniw")
            self._st = (n, nt, int.from_bytes(d[5:7], "big"))
            try:
                self._cap = int.from_bytes((await self._get(0x50))[:4], "big") / 1000
            except NoReply:
                self._cap = None
        n, nt, cyc = self._st
        cells: list[float | None] = [None] * n
        raw = await self._get(0x95, (n + 2) // 3)
        for k in range(0, len(raw), 8):
            for j in range(3):
                pos = (raw[k] - 1) * 3 + j
                if 0 <= pos < n:
                    cells[pos] = int.from_bytes(raw[k + 1 + 2 * j:k + 3 + 2 * j], "big") / 1000
        temps = []
        if nt:
            raw = await self._get(0x96, (nt + 6) // 7)
            vals = b"".join(raw[k + 1:k + 8] for k in range(0, len(raw), 8))
            temps = [{"v": x - 40, "k": "cell"} for x in vals[:nt]]
        f = await self._get(0x93)
        return {"voltage": v / 10, "current": (i - 30000) / 10, "soc": soc / 10, "cells": cells, "temps": temps, "cycles": cyc, "cap_ah": self._cap,
                "remain_ah": int.from_bytes(f[4:8], "big") / 1000, "chg": bool(f[1]), "dsg": bool(f[2]), "problems": await self.extra(self._alarms, self._al, 2)}


class DalyModbus(Driver):
    key, name = "daly_modbus", "Daly nowsze (K, M, S, ESS) — Modbus RS485/UART"
    hint = "Nowsze Daly odpowiadają Modbusem. EMS sam rozpoznaje jeden z dwóch wariantów."
    bauds, has_addr = (9600, 115200), False

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self.kind = 0

    async def poll(self) -> dict[str, Any]:
        last: Exception | None = None
        for kind in ([self.kind] if self.kind else [0xD2, 0x81]):
            try:
                s = await (self._d2() if kind == 0xD2 else self._x81())
                self.kind = kind
                return s
            except NoReply as err:
                last = err
        raise last

    async def _d2(self) -> dict[str, Any]:
        d = await modbus(self.link, 0xD2, 0, 62)
        w = struct.unpack(">62H", d)
        n, nt = min(w[49], 32), min(w[50], 8)
        return {"voltage": w[40] / 10, "current": (w[41] - 30000) / 10, "soc": w[42] / 10, "remain_ah": w[48] / 10, "cycles": w[51],
                "cells": [x / 1000 for x in w[:n]], "temps": [{"v": x - 40, "k": "cell"} for x in w[32:32 + nt]],
                "chg": bool(w[53]), "dsg": bool(w[54]), "bal": bool(w[52]), "problems": [problem("other", "warn", "BMS zgłasza alarm (szczegóły w aplikacji Daly)")] if any(w[58:62]) else []}

    async def _x81(self) -> dict[str, Any]:
        a = struct.unpack(">64H", await modbus(self.link, 0x81, 0, 64, resp=0x51))
        b = struct.unpack(">62H", await modbus(self.link, 0x81, 0x41, 62, resp=0x51))
        n, nt = min(a[60], 48), min(a[61], 8)
        return {"voltage": a[56] / 10, "current": (a[57] - 30000) / 10, "soc": a[58] / 10, "remain_ah": b[10] / 10, "cycles": b[11],
                "cells": [x / 1000 for x in a[:n]], "temps": [{"v": x - 40, "k": "cell"} for x in a[48:48 + nt]],
                "bal": bool(b[12]), "chg": bool(b[17]), "dsg": bool(b[18]), "heat": bool(b[20]),
                "problems": [problem("other", "warn", "BMS zgłasza alarm (szczegóły w aplikacji Daly)")] if b[44] or b[45] else []}


# ------------------------------------------------------------------ rodzina ASCII: Pylontech, Seplos V2, Pace


def _cells_temps(r: Rd) -> tuple[list[float], list[int]]:
    n = r.u(1)
    if not 1 <= n <= 32:
        raise WrongData("nieprawidłowa liczba ogniw")
    cells = [r.u() / 1000 for _ in range(n)]
    nt = r.u(1)
    if nt > 16:
        raise WrongData("nieprawidłowa liczba czujników")
    return cells, [r.u() for _ in range(nt)]


class Pylontech(Driver):
    key, name = "pylontech", "Pylontech (US2000/3000/5000, UP) i zgodne — RS485"
    hint = "Gniazdo A/B-RS485 pierwszej baterii. Pierwszy moduł ma numer 2, następne 3, 4… Każdy moduł dodaj osobno."
    bauds, addrs = (115200, 9600), tuple(range(2, 14))
    addr_max = 0x7D
    addr_min = 1
    _ST1 = {0: ("pack_ov",), 1: ("cell_uv",), 2: ("charge_oc",), 4: ("discharge_oc",), 5: ("discharge_ot",), 6: ("charge_ot",), 7: ("pack_uv",)}

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self._al: list = []
        self._fet: tuple[bool | None, bool | None] = (None, None)

    async def _alarms(self) -> list[dict[str, str]]:
        r = Rd((await ascii_get(self.link, 0x20, self.addr, 0x44, f"{self.addr:02X}"))[2:])
        cells = r.take(r.u(1))
        temps = r.take(r.u(1))
        chg, volt, dsg = r.u(1), r.u(1), r.u(1)
        st = r.take(5)
        out = bits(st[0], self._ST1)
        for vals, lo, hi in ((cells, "cell_uv", "cell_ov"), (temps, "system_ut", "system_ot"), (bytes([volt]), "pack_uv", "pack_ov")):
            out += [problem(lo)] * (1 in vals) + [problem(hi)] * (2 in vals)
        out += [problem("charge_oc")] * (chg == 2) + [problem("discharge_oc")] * (dsg == 2)
        out += [problem("cell_failure", "fault")] * bool(st[3] or st[4])
        self._fet = (bool(st[1] & 2), bool(st[1] & 4))
        return out

    async def poll(self) -> dict[str, Any]:
        r = Rd((await ascii_get(self.link, 0x20, self.addr, 0x42, f"{self.addr:02X}"))[2:])
        cells, t = _cells_temps(r)
        i, v, rem, items, tot, cyc = r.s(), r.u(), r.u(), r.u(1), r.u(), r.u()
        if items >= 4 and r.left >= 6:
            rem, tot = r.u(3), r.u(3)
        s = {"cells": cells, "temps": [{"v": k01(x), "k": "pcb" if n == 0 else "cell"} for n, x in enumerate(t)], "current": i / 10, "voltage": v / 1000,
             "remain_ah": rem / 1000, "cap_ah": tot / 1000, "cycles": cyc, "soc": min(100, rem / tot * 100) if tot else None}
        s["problems"] = await self.extra(self._alarms, self._al, 3)
        s["chg"], s["dsg"] = self._fet
        return s

    async def about(self) -> dict[str, str]:
        d = await ascii_get(self.link, 0x20, self.addr, 0x93, f"{self.addr:02X}")
        return {"serial": text(d[1:17])}


class Pace(Driver):
    key, name = "pace", "Pace (P16S…) i marki z tym BMS — RS232/RS485 (protokół 25)"
    hint = "Gniazdo RS232 (RJ11) BMS-a. Baterie z BMS-em Pace sprzedaje wiele marek."
    bauds, addrs = (9600, 19200), tuple(range(1, 9)) + (0,)
    _P1 = {0: ("cell_ov",), 1: ("cell_uv",), 2: ("pack_ov",), 3: ("pack_uv",), 4: ("charge_oc",), 5: ("discharge_oc",), 6: ("short_circuit",)}
    _P2 = {0: ("charge_ot",), 1: ("discharge_ot",), 2: ("charge_ut",), 3: ("discharge_ut",), 4: ("fet_ot",), 5: ("system_ot",), 6: ("system_ut",)}
    _FA = {0: ("fet_failure", "fault"), 1: ("fet_failure", "fault"), 2: ("sensor_failure", "fault"), 4: ("cell_failure", "fault"), 5: ("afe_failure", "fault")}
    _W1 = {0: ("cell_ov", "warn"), 1: ("cell_uv", "warn"), 2: ("pack_ov", "warn"), 3: ("pack_uv", "warn"), 4: ("charge_oc", "warn"), 5: ("discharge_oc", "warn")}
    _W2 = {0: ("charge_ot", "warn"), 1: ("discharge_ot", "warn"), 2: ("charge_ut", "warn"), 3: ("discharge_ut", "warn"), 4: ("system_ot", "warn"),
           5: ("system_ut", "warn"), 6: ("fet_ot", "warn"), 7: ("low_soc", "warn")}

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self._al: list = []
        self._fet: tuple = (None, None, None)

    async def _alarms(self) -> list[dict[str, str]]:
        r = Rd((await ascii_get(self.link, 0x25, self.addr, 0x44, f"{self.addr:02X}"))[2:])
        r.take(r.u(1))
        r.take(r.u(1))
        r.take(3)
        p1, p2, ind, _ctl, fault, b1, b2, w1, w2 = r.take(9)
        self._fet = (bool(ind & 2), bool(ind & 4), bool(b1 or b2))
        return bits(p1, self._P1) + bits(p2, self._P2) + bits(fault, self._FA) + bits(w1, self._W1) + bits(w2, self._W2)

    async def poll(self) -> dict[str, Any]:
        r = Rd((await ascii_get(self.link, 0x25, self.addr, 0x42, f"{self.addr:02X}"))[2:])
        cells, t = _cells_temps(r)
        i, v, rem, _p, full, cyc = r.s(), r.u(), r.u(), r.u(1), r.u(), r.u()
        kinds = ["cell"] * len(t)
        if len(t) == 6:
            kinds[4:] = ["mosfet", "ambient"]
        s = {"cells": cells, "temps": [{"v": k01(x), "k": k} for x, k in zip(t, kinds)], "current": i / 100, "voltage": v / 1000, "remain_ah": rem / 100,
             "cap_ah": full / 100, "cycles": cyc, "soc": min(100, rem / full * 100) if full else None}
        s["problems"] = await self.extra(self._alarms, self._al, 3)
        s["chg"], s["dsg"], s["bal"] = self._fet
        return s

    async def about(self) -> dict[str, str]:
        return {"sw": text(await ascii_get(self.link, 0x25, self.addr, 0xC1))}


class SeplosV2(Driver):
    key, name = "seplos_v2", "Seplos V2 (10E, Mason) — RS485"
    hint = "Gniazdo RS485 (RJ45). Numer z przełączników DIP, pojedyncza bateria zwykle 0."
    bauds, addrs = (19200, 9600), (0, 1, 2, 3, 4, 5, 6, 7, 8)
    _E = (
        {0: ("sensor_failure", "fault", "Błąd czujnika napięcia"), 1: ("sensor_failure", "fault"), 2: ("sensor_failure", "fault", "Błąd czujnika prądu"),
         4: ("cell_imbalance", "fault"), 5: ("fet_failure", "fault"), 6: ("fet_failure", "fault")},
        {0: ("cell_ov", "warn"), 1: ("cell_ov",), 2: ("cell_uv", "warn"), 3: ("cell_uv",), 4: ("pack_ov", "warn"), 5: ("pack_ov",), 6: ("pack_uv", "warn"), 7: ("pack_uv",)},
        {0: ("charge_ot", "warn"), 1: ("charge_ot",), 2: ("charge_ut", "warn"), 3: ("charge_ut",), 4: ("discharge_ot", "warn"), 5: ("discharge_ot",), 6: ("discharge_ut", "warn"), 7: ("discharge_ut",)},
        {0: ("system_ot", "warn"), 1: ("system_ot",), 2: ("system_ut", "warn"), 3: ("system_ut",), 4: ("fet_ot",), 5: ("fet_ot", "warn")},
        {0: ("charge_oc", "warn"), 1: ("charge_oc",), 2: ("discharge_oc", "warn"), 3: ("discharge_oc",), 4: ("discharge_oc",), 5: ("short_circuit",), 6: ("discharge_oc",), 7: ("short_circuit",)},
        {0: ("pack_ov",), 2: ("low_soc", "warn"), 3: ("low_soc", "protect"), 4: ("cell_uv",), 5: ("other", "protect", "Odwrotna biegunowość wyjścia")},
    )

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self._al: list = []
        self._fet: tuple = (None, None, None)

    async def _alarms(self) -> list[dict[str, str]]:
        r = Rd((await ascii_get(self.link, 0x20, self.addr, 0x44, f"{self.addr:02X}"))[2:])
        r.take(r.u(1))
        r.take(r.u(1))
        r.take(3)
        ev, sw, eq = r.take(6), r.u(1), r.take(2)
        self._fet = (bool(sw & 2), bool(sw & 1), bool(eq[0] or eq[1]))
        return [p for code, table in zip(ev, self._E) for p in bits(code, table)]

    async def poll(self) -> dict[str, Any]:
        r = Rd((await ascii_get(self.link, 0x20, self.addr, 0x42, f"{self.addr:02X}"))[2:])
        cells, t = _cells_temps(r)
        i, v, rem, _p, cap, soc, _rated, cyc, soh = r.s(), r.u(), r.u(), r.u(1), r.u(), r.u(), r.u(), r.u(), r.u()
        kinds = ["cell"] * len(t)
        if len(t) == 6:
            kinds[4:] = ["ambient", "mosfet"]
        s = {"cells": cells, "temps": [{"v": k01(x), "k": k} for x, k in zip(t, kinds)], "current": i / 100, "voltage": v / 100, "remain_ah": rem / 100,
             "cap_ah": cap / 100, "soc": soc / 10, "cycles": cyc, "soh": soh / 10}
        s["problems"] = await self.extra(self._alarms, self._al, 3)
        s["chg"], s["dsg"], s["bal"] = self._fet
        return s


class SeplosV3(Driver):
    key, name = "seplos_v3", "Seplos V3 — RS485 (Modbus)"
    hint = "Gniazdo RS485 (RJ45), numery od 0. Bateria „master” przy kilku sztukach sama odpytuje pozostałe — podłącz się do osobnego gniazda RS485."
    bauds, addrs = (19200,), (0, 1, 2, 3, 4, 5, 6, 7, 8)
    _T2 = {0: ("cell_ov", "warn"), 1: ("cell_ov",), 2: ("cell_uv", "warn"), 3: ("cell_uv",), 4: ("pack_ov", "warn"), 5: ("pack_ov",), 6: ("pack_uv", "warn"), 7: ("pack_uv",)}
    _T3 = {0: ("charge_ot", "warn"), 1: ("charge_ot",), 2: ("charge_ut", "warn"), 3: ("charge_ut",), 4: ("discharge_ot", "warn"), 5: ("discharge_ot",), 6: ("discharge_ut", "warn"), 7: ("discharge_ut",)}
    _T5 = {0: ("charge_oc", "warn"), 1: ("charge_oc",), 2: ("charge_oc",), 3: ("discharge_oc", "warn"), 4: ("discharge_oc",), 5: ("discharge_oc",), 6: ("short_circuit",)}
    _T6 = {2: ("low_soc", "warn"), 3: ("low_soc", "protect"), 4: ("cell_imbalance", "warn")}
    _T15 = {0: ("sensor_failure", "fault"), 1: ("afe_failure", "fault"), 2: ("fet_failure", "fault"), 3: ("fet_failure", "fault"), 4: ("cell_failure", "fault")}

    def __init__(self, link: Link, addr: int) -> None:
        super().__init__(link, addr)
        self._al: list = []
        self._fet: tuple = (None, None, None)

    async def _alarms(self) -> list[dict[str, str]]:
        d = await modbus(self.link, self.addr, 0x1200, 0x90, fc=1)       # od 9. bajtu: stan, potem zdarzenia
        self._fet = (bool(d[15] & 2), bool(d[15] & 1), None)
        return bits(d[9], self._T2) + bits(d[10], self._T3) + bits(d[12], self._T5) + bits(d[14], self._T6) + bits(d[17], self._T15)

    async def poll(self) -> dict[str, Any]:
        a = await modbus(self.link, self.addr, 0x1000, 17, fc=4)
        v, i, rem, tot, _x, soc, soh, cyc = struct.unpack_from(">HhHHHHHH", a)
        b = struct.unpack(">26H", await modbus(self.link, self.addr, 0x1100, 26, fc=4))
        temps = [{"v": k01(x), "k": "cell"} for x in b[16:20] if x] + [{"v": k01(b[24]), "k": "ambient"}] * bool(b[24]) + [{"v": k01(b[25]), "k": "mosfet"}] * bool(b[25])
        s = {"voltage": v / 100, "current": i / 100, "remain_ah": rem / 100, "cap_ah": tot / 100, "soc": soc / 10, "soh": soh / 10, "cycles": cyc,
             "cells": [x / 1000 for x in b[:16]], "temps": temps}
        s["problems"] = await self.extra(self._alarms, self._al, 3)
        s["chg"], s["dsg"], s["bal"] = self._fet
        return s


class PaceModbus(Driver):
    key, name = "pace_modbus", "Pace — RS485 (Modbus)"
    hint = "Gniazdo RS485 BMS-a Pace. Numer z przełączników DIP (1–15)."
    bauds, addrs = (9600, 19200), tuple(range(1, 9))
    addr_min = 1
    _W = {0: ("cell_ov", "warn"), 1: ("cell_uv", "warn"), 2: ("pack_ov", "warn"), 3: ("pack_uv", "warn"), 4: ("charge_oc", "warn"), 5: ("discharge_oc", "warn"),
          8: ("charge_ot", "warn"), 9: ("discharge_ot", "warn"), 10: ("charge_ut", "warn"), 11: ("discharge_ut", "warn"), 12: ("system_ot", "warn"),
          13: ("system_ut", "warn"), 14: ("fet_ot", "warn"), 15: ("low_soc", "warn")}
    _P = {0: ("cell_ov",), 1: ("cell_uv",), 2: ("pack_ov",), 3: ("pack_uv",), 4: ("charge_oc",), 5: ("discharge_oc",), 6: ("short_circuit",), 7: ("pack_ov",),
          8: ("charge_ot",), 9: ("discharge_ot",), 10: ("charge_ut",), 11: ("discharge_ut",), 12: ("fet_ot",), 13: ("system_ot",), 14: ("system_ut",)}
    _F = {0: ("fet_failure", "fault"), 1: ("fet_failure", "fault"), 2: ("sensor_failure", "fault"), 4: ("cell_failure", "fault"), 5: ("afe_failure", "fault")}

    async def poll(self) -> dict[str, Any]:
        d = await modbus(self.link, self.addr, 0, 37)
        w, s16 = struct.unpack(">37H", d), struct.unpack(">37h", d)
        return {"current": s16[0] / 100, "voltage": w[1] / 100, "soc": w[2] & 0xFF, "soh": w[3] & 0xFF, "remain_ah": w[4] / 100, "cap_ah": w[5] / 100, "cycles": w[7],
                "cells": [x / 1000 for x in w[15:31]], "temps": [{"v": x / 10, "k": "cell"} for x in s16[31:35]] + [{"v": s16[35] / 10, "k": "mosfet"}, {"v": s16[36] / 10, "k": "ambient"}],
                "chg": bool(w[11] >> 10 & 1), "dsg": bool(w[11] >> 11 & 1), "heat": bool(w[11] >> 15 & 1), "bal": w[12] != 0,
                "problems": bits(w[9], self._W) + bits(w[10], self._P) + bits(w[11] & 0xFF, self._F)}


class Renogy(Driver):
    key, name = "renogy", "Renogy (Smart Lithium) — RS485"
    hint = "Gniazdo RS485 baterii Renogy. Numer zwykle 48 (0x30) albo 247."
    bauds, addrs = (9600,), (0x30, 0xF7, 1)
    addr_max = 247
    addr_min = 1

    async def poll(self) -> dict[str, Any]:
        i, v, rem, cap, cyc = struct.unpack(">hHIIH", await modbus(self.link, self.addr, 0x13B2, 7))
        w = struct.unpack(">34H", await modbus(self.link, self.addr, 0x1388, 34))
        n, nt = min(w[0], 16), min(w[17], 16)
        t = [x - 65536 if x > 32767 else x for x in w[18:18 + nt]]
        return {"current": i / 100, "voltage": v / 10, "remain_ah": rem / 1000, "cap_ah": cap / 1000, "cycles": cyc, "soc": min(100, rem / cap * 100) if cap else None,
                "cells": [x / 10 for x in w[1:1 + n]], "temps": [{"v": x / 10, "k": "cell"} for x in t]}


class Ant(Driver):
    key, name = "ant", "ANT BMS (starsze, ramka 140 B) — UART"
    hint = "Gniazdo UART (USB-UART 3,3 V)."
    bauds, has_addr = (19200, 9600), False
    _C = {2: ("cell_ov",), 3: ("charge_oc",), 5: ("pack_ov",), 6: ("charge_ot",), 7: ("fet_ot",), 10: ("system_ot",), 13: ("fet_failure", "fault"), 15: ("fet_locked", "info")}
    _D = {2: ("cell_uv",), 3: ("discharge_oc",), 5: ("pack_uv",), 6: ("discharge_ot",), 7: ("fet_ot",), 10: ("system_ot",), 12: ("short_circuit",), 13: ("fet_failure", "fault"), 15: ("fet_locked", "info")}

    @staticmethod
    def done(buf: bytes) -> bytes | None:
        i = buf.find(b"\xaa\x55\xaa\xff")
        f = buf[i:i + 140] if i >= 0 else b""
        return f if len(f) == 140 and sum(f[4:138]) & 0xFFFF == int.from_bytes(f[138:], "big") else None

    async def poll(self) -> dict[str, Any]:
        d = await self.link.xfer(bytes.fromhex("dbdb00000000"), self.done, size=140)
        n = min(d[123], 32)
        cap, rem, tot = struct.unpack_from(">III", d, 75)
        c, x = d[103], d[104]
        return {"voltage": int.from_bytes(d[4:6], "big") / 10, "current": struct.unpack_from(">i", d, 70)[0] / -10, "soc": d[74], "cap_ah": cap / 1e6, "remain_ah": rem / 1e6,
                "cycles": tot / 1000 / (cap / 1e6) if cap else None, "cells": [int.from_bytes(d[6 + 2 * j:8 + 2 * j], "big") / 1000 for j in range(n)],
                "temps": [{"v": struct.unpack_from(">h", d, 91 + 2 * j)[0], "k": k} for j, k in enumerate(("mosfet", "balancer", "cell", "cell"))],
                "chg": c == 1, "dsg": x == 1, "bal": bool(d[105] & 4), "problems": [problem(*t[v]) for v, t in ((c, self._C), (x, self._D)) if v in t]}


DRIVERS: dict[str, type[Driver]] = {d.key: d for d in (JkPb, JkUart, Jbd, DalyModbus, DalyUart, Pylontech, SeplosV2, SeplosV3, Pace, PaceModbus, Renogy, Ant)}


def catalog() -> list[dict[str, Any]]:
    return [{"key": d.key, "name": d.name, "hint": d.hint, "bauds": list(d.bauds), "addr": d.has_addr, "addr_min": d.addr_min, "addr_max": d.addr_max, "addr_def": d.addrs[0]}
            for d in DRIVERS.values()]
