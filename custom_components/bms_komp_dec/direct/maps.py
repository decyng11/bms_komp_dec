"""Mapy falowników innych marek: jeden plik YAML opisuje, co odczytać i jak sterować baterią, a ten moduł robi resztę.

Encje wyglądają tak samo dla każdej marki („Battery”, „Battery Power”, „PV Power”, „Load Power”, „Grid Power”, liczniki dzienne oraz
„EMS Mode” i „EMS Power Limit”), więc planer, wykresy i kreator działają bez zmian. Znaki są jak w Deye: bateria minus = ładowanie, sieć minus = eksport.

Zapis odczytu:  „H37765 s32 -1”  = rejestr holding (I = input), typ, mnożnik. Dalej:
  @247 po adresie = inny numer urządzenia; S203+18 = model SunSpec 203, 18. rejestr modelu; sf+22 = wykładnik z tego modelu;
  lista = suma; {any: [...]} = pierwszy, który odpowiada; „= wyrażenie” = obliczenie z innych wartości.
Typy: u16 s16 u32 s32 u64 f32 (starsze słowo pierwsze), z końcówką l = młodsze słowo pierwsze (u32l, s32l, u64l, f32l), strN = N rejestrów tekstu.
Zapis sterowania:  „[!][6 ]ADRES[@nr] = typ wyrażenie, typ wyrażenie …”.  „!” pisze zawsze (podtrzymanie polecenia), bez „!” tylko gdy wartość jest inna,
więc ustawienia trzymane w pamięci trwałej falownika nie są zapisywane w kółko. „6” = funkcja 6 (jeden rejestr), domyślnie 16.
Po średniku może stać warunek („… ; tmo >= 0”): zapis jest pomijany, gdy warunek nie jest spełniony albo falownik nie podał tej wartości."""
from __future__ import annotations

import ast
import asyncio
import math
import operator
import re
import struct
import time

from logging import getLogger
from pathlib import Path
from typing import Any

import yaml

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .common import entity_key
from .const import LOOKUP_DIRECTORY
from .device import Device, WRITE_CODES
from .eybond import EybondModbus, TRANSPORT as EYBOND
from .luxpower import LuxClient, TRANSPORT as LUX
from .mbnet import NetClient, RTU, TCP, UDP
from .provider import EndPointProvider
from .pysolarman import Solarman
from .pysolarman.umodbus.exceptions import (GatewayPathUnavailableError, GatewayTargetDeviceFailedToRespondError, IllegalDataAddressError, IllegalDataValueError, IllegalFunctionError, ModbusError,
                                            ServerDeviceFailureError)
from .serialrtu import TRANSPORT as SERIAL, SerialRtu
from .voltronic import PROTO as VOLTRONIC, VoltronicClient

_LOGGER = getLogger(__name__)

FOLDER = Path(__file__).parent / LOOKUP_DIRECTORY
PREFIX = "ems_"
AUTO, IMPORT, EXPORT, BLOCK = "Auto", "Import AC", "Export AC", "Discharge PV"      # te same nazwy co tryby EMS w GoodWe
HOLD = "No Discharge"        # wstrzymanie baterii: nie oddaje do domu, a nadwyżkę PV dalej przyjmuje
MODES = {AUTO: "auto", IMPORT: "import", EXPORT: "export", BLOCK: "block", HOLD: "hold"}      # kolejność = numer „wanted” w wyrażeniach (0–4)
NO_REGISTER = (IllegalDataAddressError, IllegalFunctionError, IllegalDataValueError, ServerDeviceFailureError)
NO_UNIT = (GatewayPathUnavailableError, GatewayTargetDeviceFailedToRespondError, TimeoutError)      # pod tym numerem nie ma urządzenia (np. licznika)
RESUME_S = 900.0            # tak długo po restarcie EMS wznawia polecenie marki, która nie pokazuje trybu (SMA, Kostal)
RETRY_UNIT_S = 600.0
RETRY_BAD_S = 3600.0        # rejestr, którego model nie ma, sprawdzamy ponownie po godzinie (np. po aktualizacji falownika)
SLOW_S, RARE_S = 60, 900
GRACE_S = 12.0              # tyle po zapisie falownik może jeszcze pokazywać poprzedni stan
MAX_W = 150000.0
WRITE_OFF = "Zapis do falownika „{}” jest wyłączony. Włącz „Zezwól na zapis” w ustawieniach tego falownika."

# klucz → (nazwa encji, klasa, jednostka, klasa statystyk)
_P, _E = ("power", "W", "measurement"), ("energy", "kWh", "total_increasing")
SENSORS: dict[str, tuple] = {
    "soc": ("Battery", "battery", "%", "measurement"),
    "battery_power": ("Battery Power", *_P), "pv_power": ("PV Power", *_P), "load_power": ("Load Power", *_P), "grid_power": ("Grid Power", *_P),
    "pv_today": ("Today Production", *_E), "load_today": ("Today Load Consumption", *_E), "import_today": ("Today Energy Import", *_E),
    "export_today": ("Today Energy Export", *_E), "charge_today": ("Today Battery Charge", *_E), "discharge_today": ("Today Battery Discharge", *_E),
    "pv_total": ("Total Production", *_E), "import_total": ("Total Energy Import", *_E), "export_total": ("Total Energy Export", *_E),
    "charge_total": ("Total Battery Charge", *_E), "discharge_total": ("Total Battery Discharge", *_E),
    "battery_voltage": ("Battery Voltage", "voltage", "V", "measurement"), "battery_current": ("Battery Current", "current", "A", "measurement"),
    "battery_temperature": ("Battery Temperature", "temperature", "°C", "measurement"), "temperature": ("Temperature", "temperature", "°C", "measurement"),
    "battery_soh": ("Battery SOH", None, "%", "measurement"), "min_soc": ("Battery Shutdown SOC", None, "%", "measurement"),
    **{f"pv{n}_power": (f"PV{n} Power", *_P) for n in range(1, 7)},
    **{f"pv{n}_voltage": (f"PV{n} Voltage", "voltage", "V", "measurement") for n in range(1, 7)},
    **{f"pv{n}_current": (f"PV{n} Current", "current", "A", "measurement") for n in range(1, 7)},
    **{f"grid_l{n}_voltage": (f"Grid L{n} Voltage", "voltage", "V", "measurement") for n in (1, 2, 3)},
    **{f"grid_l{n}_power": (f"Grid L{n} Power", *_P) for n in (1, 2, 3)},
    **{f"grid_l{n}_current": (f"Grid L{n} Current", "current", "A", "measurement") for n in (1, 2, 3)},
}
# czytane razem z mocami: gdy moc baterii albo PV wynosi 0, planer sprawdza ją iloczynem napięcia i prądu, więc nie mogą być starsze
FAST = {"soc", "battery_voltage", "battery_current", *(f"pv{n}_{x}" for n in range(1, 7) for x in ("voltage", "current"))}
CORE = ("soc", "battery_power", "pv_power", "grid_power")
# licznik dzienny → (licznik całkowity, moc, znak mocy)
DAILY = {"pv_today": ("pv_total", "pv_power", 1), "load_today": (None, "load_power", 1), "import_today": ("import_total", "grid_power", 1),
         "export_today": ("export_total", "grid_power", -1), "charge_today": ("charge_total", "battery_power", -1),
         "discharge_today": ("discharge_total", "battery_power", 1)}


# ------------------------------------------------------------------ wyrażenia
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: lambda a, b: a ** max(-9, min(9, b)), ast.BitAnd: operator.and_, ast.BitOr: operator.or_}
_CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
_FN = {"min": min, "max": max, "abs": abs, "round": round, "int": int, "first": lambda *a: next((x for x in a if x is not None), None)}


class Missing(Exception):
    """Wyrażenie używa wartości, której falownik jeszcze nie podał."""


def evaluate(text: Any, names: dict[str, Any]) -> Any:
    """Liczy proste wyrażenie z pliku mapy: działania, porównania, and/or/not, `a if b else c` i funkcje min/max/abs/round/int/first."""
    if not isinstance(text, str):
        return text

    def go(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name):
            if names.get(n.id) is None:
                raise Missing(n.id)
            return names[n.id]
        if isinstance(n, ast.UnaryOp):
            return -go(n.operand) if isinstance(n.op, ast.USub) else not go(n.operand)
        if isinstance(n, ast.BinOp):
            return _BIN[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.Compare):
            left = go(n.left)
            for op, right in zip(n.ops, n.comparators):
                right = go(right)
                if not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.BoolOp):
            both = isinstance(n.op, ast.And)
            for v in n.values:
                if bool(go(v)) != both:
                    return not both
            return both
        if isinstance(n, ast.IfExp):
            return go(n.body) if go(n.test) else go(n.orelse)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FN and not n.keywords:
            if n.func.id == "first":
                return _FN["first"](*[_soft(a) for a in n.args])
            return _FN[n.func.id](*[go(a) for a in n.args])
        raise ValueError(f"niedozwolone wyrażenie: {text}")

    def _soft(n):
        try:
            return go(n)
        except Missing:
            return None

    return go(ast.parse(text.strip(), mode="eval").body)


# ------------------------------------------------------------------ typy
_SIZE = {"u16": 1, "s16": 1, "u32": 2, "s32": 2, "f32": 2, "u64": 4}
_NAN = {"u16": 0xFFFF, "s16": 0x8000, "u32": 0xFFFFFFFF, "s32": 0x80000000, "u64": 0xFFFFFFFFFFFFFFFF}


def _base(kind: str) -> tuple[str, bool]:
    return (kind[:-1], True) if kind.endswith("l") and kind[:-1] in _SIZE else (kind, False)


def size(kind: str) -> int:
    return int(kind[3:]) if kind.startswith("str") else _SIZE[_base(kind)[0]]


def decode(kind: str, regs: list[int]) -> Any:
    """Wartość z rejestrów albo None, gdy falownik podał „brak danych”."""
    if kind.startswith("str"):
        text = b"".join(struct.pack(">H", r) for r in regs).split(b"\0")[0].decode("ascii", "replace").strip()
        return text or None
    base, low_first = _base(kind)
    raw = 0
    for r in reversed(regs) if low_first else regs:
        raw = raw << 16 | r
    if base == "f32":
        val = struct.unpack(">f", struct.pack(">I", raw))[0]
        return val if math.isfinite(val) else None
    if raw == _NAN[base]:
        return None
    return raw - (1 << 16 * len(regs)) if base[0] == "s" and raw >> (16 * len(regs) - 1) else raw


def encode(kind: str, value: Any) -> list[int]:
    base, low_first = _base(kind)
    n = _SIZE[base]
    if base == "f32":
        raw = struct.unpack(">I", struct.pack(">f", float(value)))[0]
    else:
        v = int(round(float(value)))
        lo, hi = (-(1 << 16 * n - 1), (1 << 16 * n - 1) - 1) if base[0] == "s" else (0, (1 << 16 * n) - 1)
        raw = max(lo, min(hi, v)) & ((1 << 16 * n) - 1)
    regs = [raw >> 16 * i & 0xFFFF for i in range(n)]          # młodsze słowo pierwsze
    return regs if low_first else regs[::-1]


_SPEC = re.compile(r"(?:([HI])(0x[0-9a-fA-F]+|\d+)|S(\d+)\+(\d+))(?:@(\d+))?")


class Reg:
    """Jeden odczyt: miejsce, typ, mnożnik."""

    def __init__(self, text: str):
        place, kind, *rest = text.split()
        m = _SPEC.fullmatch(place)
        if not m:
            raise ValueError(f"zły adres rejestru: {text!r}")
        self.text, self.kind, self.n = text, kind, size(kind)
        self.code = 4 if m[1] == "I" else 3
        self.addr = int(m[2], 0) if m[2] else None
        self.model, self.offset = (int(m[3]), int(m[4])) if m[3] else (None, 0)
        self.unit = int(m[5]) if m[5] else None
        self.scale, self.sf = 1.0, None
        for t in rest:
            if t.startswith("sf+"):
                self.sf = int(t[3:])
            else:
                self.scale = float(t)

    def place(self, sun: dict[int | None, dict[int, int]]) -> tuple[int, int] | None:
        """(adres, adres wykładnika albo -1); None = falownik nie ma tego modelu SunSpec."""
        if self.model is None:
            return self.addr, -1
        start = sun.get(self.unit, {}).get(self.model)
        return None if start is None else (start + self.offset, start + self.sf if self.sf is not None else -1)


class Item:
    """Wartość z mapy: suma rejestrów, pierwszy działający wariant albo wyrażenie."""

    def __init__(self, spec: Any):
        self.expr = spec[1:].strip() if isinstance(spec, str) and spec.startswith("=") else None
        self.any = [Item(s) for s in spec["any"]] if isinstance(spec, dict) else []
        self.regs = [] if self.expr or self.any else [Reg(s) for s in ([spec] if isinstance(spec, str) else spec)]

    def all_regs(self) -> list[Reg]:
        return self.regs + [r for i in self.any for r in i.all_regs()]

    def value(self, got: dict[Reg, Any], names: dict[str, Any]) -> Any:
        if self.expr:
            try:
                return evaluate(self.expr, names)
            except (Missing, ZeroDivisionError):
                return None
        for i in self.any:
            if (v := i.value(got, names)) is not None:
                return v
        vals = [v for r in self.regs if (v := got.get(r)) is not None]
        return (vals[0] if len(vals) == 1 else sum(vals)) if vals else None


# ------------------------------------------------------------------ plik mapy
_STEP = re.compile(r"(!)?\s*(6\s+)?(?:(0x[0-9a-fA-F]+|\d+)|S(\d+)\+(\d+))(?:@(\d+))?\s*=\s*([^;]+)(?:;\s*(.+))?")


class Step:
    """Jeden zapis: adres i lista (typ, wyrażenie)."""

    def __init__(self, text: str):
        m = _STEP.fullmatch(text.strip())
        if not m:
            raise ValueError(f"zły zapis sterowania: {text!r}")
        self.text, self.always, self.code = text, bool(m[1]), 6 if m[2] else 16
        self.fixed = int(m[3], 0) if m[3] else None
        self.model, self.offset = (int(m[4]), int(m[5])) if m[4] else (None, 0)
        self.unit, self.when = int(m[6]) if m[6] else None, m[8]
        self.parts = []
        depth, cur = 0, ""
        for ch in m[7].strip() + ",":                 # przecinki w nawiasach należą do funkcji (min, first …)
            depth += (ch == "(") - (ch == ")")
            if ch == "," and depth == 0:
                kind, expr = cur.strip().split(None, 1)
                self.parts.append((kind, expr))
                cur = ""
            else:
                cur += ch
        if self.code == 6 and sum(size(k) for k, _e in self.parts) != 1:
            raise ValueError(f"funkcja 6 zapisuje jeden rejestr: {text!r}")

    def addr(self, sun: dict[int | None, dict[int, int]]) -> int:
        if self.fixed is not None:
            return self.fixed
        if (start := sun.get(self.unit, {}).get(self.model)) is None:
            raise HomeAssistantError(f"falownik nie udostępnia sterowania baterią (model SunSpec {self.model})")
        return start + self.offset

    def wanted(self, names: dict[str, Any]) -> bool:
        try:
            return self.when is None or bool(evaluate(self.when, names))
        except Missing:
            return False

    def data(self, names: dict[str, Any]) -> list[int]:
        return [r for kind, expr in self.parts for r in encode(kind, evaluate(expr, names))]


class Map:
    """Opis falownika z pliku YAML, sprawdzony i przygotowany do użycia."""

    def __init__(self, data: dict[str, Any], filename: str = ""):
        self.data, self.filename = data, filename
        self.label, self.brand = data["label"], data["brand"]
        self.connect = {"transport": TCP, "port": 502, "slave": 1, "wait": 0.0, "gap": 0.0, "poll": 10, "span": 8, "size": 100, **(data.get("connect") or {})}
        self.rare = {k: Item(v) for k, v in (data.get("rare") or {}).items()}
        self.raw = {k: Item(v) for k, v in (data.get("raw") or {}).items()}
        self.read = {k: Item(v) for k, v in data["read"].items()}
        if bad := [k for k in self.read if k not in SENSORS]:
            raise ValueError(f"{filename}: nieznane pola {bad}")
        c = data.get("control") or {}
        self.control = c
        self.state = {k: Item(v) for k, v in (c.get("state") or {}).items()}
        self.steps = {m: [Step(s) for s in c[k]] for m, k in MODES.items() if k in c}


def is_map(filename: Any) -> bool:
    return isinstance(filename, str) and filename.startswith(PREFIX)


def load(filename: str) -> Map:
    if not re.fullmatch(r"ems_[a-z0-9_]+\.yaml", filename):
        raise ValueError(f"Nieprawidłowa nazwa mapy: {filename!r}")
    return Map(yaml.safe_load((FOLDER / filename).read_text(encoding="utf-8")), filename)


def catalog() -> list[dict[str, Any]]:
    """Lista marek do formularza: nazwa, połączenie i instrukcja krok po kroku (także marki obsługiwane przez profile loggera)."""
    out = []
    for p in sorted(FOLDER.glob("*.yaml")):
        if not (is_map(p.name) or p.name == "marki.yaml"):
            continue
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        for d in (data["marki"] if p.name == "marki.yaml" else [{**data, "profile": p.name}]):
            c = {"transport": TCP, "port": 502, "slave": 1, **(d.get("connect") or {})}
            one = {"id": d.get("id") or p.stem, "profile": d["profile"], "label": d["label"], "brand": d["brand"], "models": d.get("models", ""),
                   "transport": c["transport"], "port": c["port"], "slave": c["slave"], "guide": d.get("guide") or [], "notes": d.get("notes") or [], "ask": d.get("ask") or ""}
            out.append(one)
            out += [{**one, **x} for x in d.get("also") or []]         # to samo urządzenie, inny sposób połączenia
    return sorted(out, key=lambda x: x["label"].lower())


# ------------------------------------------------------------------ liczniki dzienne
class DayCounters:
    """Liczniki „dziś”, gdy falownik ich nie podaje: z licznika całkowitego (stan minus stan o północy) albo z sumowania mocy.

    Stan jest zapisywany na dysku, więc restart nie zeruje dnia."""

    def __init__(self) -> None:
        self.day: str | None = None
        self.base: dict[str, float] = {}         # licznik całkowity o północy
        self.last: dict[str, float] = {}         # ostatni stan licznika całkowitego
        self.sums: dict[str, float] = {}         # suma z mocy [kWh]
        self.at: float | None = None

    def export(self) -> dict[str, Any]:
        return {"day": self.day, "base": self.base, "last": self.last, "sums": self.sums}

    def restore(self, d: Any) -> None:
        if isinstance(d, dict) and isinstance(d.get("day"), str):
            self.day = d["day"]
            for k in ("base", "last", "sums"):
                setattr(self, k, {a: float(b) for a, b in (d.get(k) or {}).items() if isinstance(b, (int, float))})

    def update(self, v: dict[str, Any], own: set[str], today: str, now: float) -> dict[str, float]:
        if today != self.day:
            # pierwszy odczyt nowego dnia: punktem zerowym jest ostatni znany stan licznika, a po dłuższej przerwie obecny
            fresh = self.day is not None and self.at is not None and now - self.at < 900
            self.day, self.sums, self.base = today, {}, dict(self.last) if fresh else {}
        dt = min(now - self.at, 180.0) if self.at is not None else 0.0
        self.at = now
        out = {}
        for key, (total, power, sign) in DAILY.items():
            if key in own:
                continue
            t, p = v.get(total) if total else None, v.get(power)
            if total in own:
                if t is None:
                    continue
                last = self.last.get(key)
                if key not in self.base:
                    self.base[key] = t
                elif last is not None and t < last - 0.05:          # licznik falownika zaczął od zera
                    self.base[key] -= last - t
                self.last[key] = t
                out[key] = round(max(0.0, t - self.base[key]), 3)
            elif p is not None:
                self.sums[key] = self.sums.get(key, 0.0) + max(0.0, p * sign) * dt / 3.6e6
                out[key] = round(self.sums[key], 3)
        return out


# ------------------------------------------------------------------ parser zgodny z resztą trybu bezpośredniego
class MapParser:
    def __init__(self, m: Map):
        self.map = m
        self.info = {"filename": m.filename, "manufacturer": m.brand, "model": m.label}
        have = dict.fromkeys([*m.read, *DAILY, "load_power"])
        self._items = []
        for key in have:
            name, cls, unit, state_class = SENSORS[key]
            d = {"name": name, "platform": "sensor", "rule": 1, "map_key": key, "uom": unit, "state_class": state_class}
            if cls:
                d["class"] = cls
            d["suggested_display_precision"] = 0 if unit in ("W", "%") else 1
            d["key"] = entity_key(d)
            self._items.append(d)
        self.keys = {d["map_key"]: d["key"] for d in self._items}

    def get_entity_descriptions(self, platform: str | None = None) -> list[dict]:
        return [d for d in self._items if platform in (None, d["platform"])]

    def reset(self) -> None:
        pass


class _Profile:
    def __init__(self, m: Map):
        self.parser = MapParser(m)

    @property
    def info(self) -> dict[str, str]:
        return self.parser.info


# ------------------------------------------------------------------ sterowanie
class Control:
    """Cztery tryby (Auto, Import AC, Export AC, Discharge PV) i moc, zamieniane na zapisy z mapy.

    Falowniki, które same wracają do pracy normalnej po ustalonym czasie, dostają polecenie ponownie co `repeat` sekund."""

    def __init__(self, dev: MapDevice):
        self.dev, self.map = dev, dev.map
        c = self.map.control
        self.repeat = float(c.get("repeat") or 0)
        self.mode: str | None = None             # co falownik teraz robi (None = jeszcze nie wiadomo)
        self.wanted = AUTO                       # co mu ostatnio kazaliśmy
        self.power: float | None = None
        self.kept: dict[str, float] = {}         # ustawienia właściciela do przywrócenia po trybie Auto (np. prąd ładowania)
        self.wrote = 0.0
        self._lock = asyncio.Lock()
        self._misses = 0
        self._adopted = False
        self._prev = AUTO                        # tryb sprzed polecenia, które właśnie zapisujemy
        self._memory: str | None = None          # tryb zapamiętany przed restartem EMS

    @property
    def limit(self) -> float:
        try:
            v = float(evaluate(self.map.control.get("limit", 10000), self.dev.values))
        except (Missing, TypeError, ValueError):
            v = 0.0
        return v if 500 <= v <= MAX_W else 10000.0

    def names(self) -> dict[str, Any]:
        w = max(0.0, min(self.limit, self.power if self.power is not None else min(self.limit, 3000.0)))
        names = {**self.dev.values, "w": w, "limit": self.limit, "wanted": list(MODES).index(self._prev)}
        for k, default in (self.map.control.get("keep") or {}).items():
            if (v := self.kept.get(k)) is None:
                try:
                    v = evaluate(default, names)
                except Missing:
                    v = None
            names[f"{k}_keep"] = v
        return names

    def observe(self) -> bool:
        """Ustala tryb z odczytanych rejestrów. Zwraca True, gdy trzeba zapisać zapamiętane ustawienia."""
        c = self.map.control
        known = self.wanted if self._adopted or self._memory not in MODES else self._memory
        v = {**self.dev.values, "wanted": list(MODES).index(known), **{f"{k}_keep": x for k, x in self.kept.items()}}
        rules = c.get("detect") or {}
        now, seen, missing = time.monotonic(), None, set()
        for name, key in MODES.items():
            if key not in rules:
                continue
            try:
                if evaluate(rules[key], v):
                    seen = name
                    break
            except Missing:
                missing.add(name)
        if seen is None and missing & {IMPORT, EXPORT}:      # bez rejestru trybu nie wiemy, co falownik robi
            return False
        if not rules:                            # polecenia tylko do zapisu: wiemy tyle, ile sami wysłaliśmy
            self.mode = self.wanted
            return False
        seen = seen or AUTO
        if now - self.wrote < GRACE_S and self._adopted:
            return False
        if not self._adopted:
            self._adopted = True
            if seen != AUTO and self.dev.config.allow_write:        # po restarcie EMS przejmuje polecenie, które falownik jeszcze wykonuje
                self.wanted, self.wrote = seen, now
                try:
                    if (p := evaluate((c.get("power") or {}).get(MODES[seen], 0), v)) and p > 0:
                        self.power = float(p)
                except Missing:
                    pass
        self.mode, changed = seen, False
        if seen == AUTO and self.wanted == AUTO:
            for k in c.get("keep") or {}:
                if (cur := v.get(k)) is not None and self.kept.get(k) != cur:
                    self.kept[k], changed = cur, True
        return changed

    async def _apply(self, mode: str) -> None:
        names = self.names()
        for s in self.map.steps[mode]:
            if not s.wanted(names):
                continue
            try:
                addr, data = s.addr(self.dev.sun), s.data(names)
            except Missing as err:
                raise HomeAssistantError(f"{self.dev.config.name}: nie znam jeszcze wartości „{err}” z falownika, spróbuj za chwilę") from err
            if not s.always:
                try:
                    if list(await self.dev.execute(3, addr, unit=s.unit, count=len(data))) == data:
                        continue                 # falownik już to ma
                except NO_REGISTER:
                    pass                         # rejestr tylko do zapisu
            await self.dev.execute(s.code, addr, unit=s.unit, data=data if s.code == 16 else data[0])
        self.wrote = time.monotonic()

    def memory(self) -> dict[str, Any]:
        return {"mode": self.wanted, "at": time.time()}

    def remember(self, d: Any) -> None:
        """Tryb sprzed restartu EMS. Marki bez odczytu trybu wznawiają go od razu, bo inaczej okno ładowania urwałoby się po restarcie."""
        if not isinstance(d, dict) or d.get("mode") not in self.map.steps:
            return
        self._memory = d["mode"]
        age = time.time() - d["at"] if isinstance(d.get("at"), (int, float)) else math.inf
        if not self.map.control.get("detect") and self.repeat and 0 <= age < RESUME_S and self.dev.config.allow_write:
            self.wanted = self._prev = self._memory

    async def set_mode(self, mode: str) -> None:
        if mode not in self.map.steps:
            raise HomeAssistantError(f"{self.map.label} nie ma trybu {mode}")
        need = self.map.control.get("needs")
        if mode != AUTO and need:
            try:
                ok = evaluate(need["if"], self.dev.values)
            except Missing:
                ok = False
            if not ok:
                raise HomeAssistantError(f"{self.dev.config.name}: {need['text']}")
        if not self.dev.config.allow_write:
            raise HomeAssistantError(WRITE_OFF.format(self.dev.config.name))
        async with self._lock:
            self._prev = self.wanted
            if any(s.when for s in self.map.steps[mode]):        # warunki mają patrzeć na stan z tej chwili, a nie sprzed 10 s
                try:
                    await self.dev._read(self.map.state)
                except (ModbusError, TimeoutError, OSError):
                    pass
            try:
                await self._apply(mode)
            except Exception as err:
                if mode != AUTO:                 # polecenie weszło w połowie: przywróć pracę normalną
                    self.wanted, self._prev = AUTO, mode
                    try:
                        await self._apply(AUTO)
                    except Exception as back:  # noqa: BLE001
                        _LOGGER.warning("EMS %s: nie udało się przywrócić pracy normalnej: %s", self.dev.config.name, back)
                if isinstance(err, (HomeAssistantError, TimeoutError)):
                    raise
                raise HomeAssistantError(f"{self.dev.config.name}: falownik odrzucił polecenie {mode} ({type(err).__name__})") from err
            self.wanted = self.mode = self._prev = mode
            self._misses, self._adopted = 0, True
        await self.dev.save_quietly()

    async def set_power(self, watts: float) -> None:
        old, self.power = self.power, max(0.0, min(self.limit, float(watts)))
        if self.wanted in (IMPORT, EXPORT) and old != self.power:
            await self.set_mode(self.wanted)

    async def tick(self) -> None:
        if not self.repeat or self.wanted == AUTO or time.monotonic() - self.wrote < self.repeat:
            return
        if self._adopted and self.mode is not None and self.mode != self.wanted:
            self._misses += 1
            if self._misses >= 3:                # ktoś (aplikacja, instalator) uparcie zmienia tryb: nie walczymy z drugim sterownikiem
                _LOGGER.warning("EMS %s: falownik nie utrzymuje trybu %s, przestaję ponawiać", self.dev.config.name, self.wanted)
                self.wanted, self._misses = AUTO, 0
                return
        else:
            self._misses = 0
        async with self._lock:
            self._prev = self.wanted
            await self._apply(self.wanted)


# ------------------------------------------------------------------ urządzenie
class MapDevice(Device):
    """Falownik opisany mapą; dla reszty integracji wygląda jak każdy inny połączony bezpośrednio."""

    def __init__(self, config):
        super().__init__(config)
        self.map: Map | None = None
        self.control: Control | None = None
        self.values: dict[str, Any] = {}
        self.sun: dict[int | None, dict[int, int]] = {}
        self.days = DayCounters()
        self._bad: dict[tuple, float] = {}
        self._store = None
        self._saved = 0.0
        self._own: set[str] = set()

    async def setup(self) -> None:
        name = self.config.name
        try:
            self.map = await self.config.hass.async_add_executor_job(load, self.config.filename)
            self.endpoint = await EndPointProvider(self.config).init()
            self.modbus = self._client()
            await self._load()
            self.control = Control(self) if self.map.steps else None
            if self.control and isinstance(self._loaded, dict):
                self.control.kept = {k: v for k, v in (self._loaded.get("kept") or {}).items() if isinstance(v, (int, float))}
                self.control.power = self._loaded.get("power")
                self.control.remember(self._loaded.get("last"))
            for unit in {r.unit for r in [*self._all_regs(), *(s for l in self.map.steps.values() for s in l)] if r.model is not None}:
                self.sun[unit] = await self._sunspec(unit)
            await self._read(self.map.rare)
            for c in self.map.data.get("check") or []:
                try:
                    ok = evaluate(c["if"], self.values)
                except Missing:
                    ok = True                    # model bez tego rejestru: nie blokujemy
                if not ok:
                    raise HomeAssistantError(c["text"])
        except Exception as e:
            if self.modbus:
                await self.modbus.close()
            kind = type(e) if type(e) in (TimeoutError, HomeAssistantError, ValueError) else ConnectionError
            raise kind(f"{name}: {e}" if str(e) else f"{name}: brak odpowiedzi falownika ({type(e).__name__})") from e
        self.profile = _Profile(self.map)
        self.state.update(True)

    def _client(self):
        c, conf, t = self.map.connect, self.config, self.config.transport
        if c.get("proto") == VOLTRONIC:
            if t not in (EYBOND, RTU):
                raise HomeAssistantError("ten falownik rozmawia przez moduł SmartESS albo konwerter RS232 → Wi-Fi, a nie przez kabel RS485 ani logger")
            return VoltronicClient(self.endpoint.host, conf.port, t)
        if t == EYBOND:
            return EybondModbus(self.endpoint.host, conf.mb_slave_id, float(c["gap"]))
        if t == LUX:
            return LuxClient(self.endpoint.host, conf.port, conf.serials)
        if t == SERIAL:
            return SerialRtu(conf.host, conf.baud, conf.mb_slave_id)
        if t == "tcp":
            return Solarman(*self.endpoint.connection)
        return NetClient(self.endpoint.host, conf.port, t, conf.mb_slave_id, float(c["wait"]), float(c["gap"]))

    async def _load(self) -> None:
        from homeassistant.helpers.storage import Store
        self._store = Store(self.config.hass, 1, f"bms_komp_dec.falownik_{self.config.config_entry.entry_id}")
        try:
            self._loaded = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 — uszkodzony plik liczników nie może zatrzymać falownika
            _LOGGER.warning("EMS: nie udało się wczytać liczników falownika: %s", err)
            self._loaded = None
        if isinstance(self._loaded, dict):
            self.days.restore(self._loaded.get("days"))

    async def _save(self) -> None:
        self._saved = time.monotonic()
        c = self.control
        await self._store.async_save({"days": self.days.export(), "kept": c.kept if c else {}, "power": c.power if c else None, "last": c.memory() if c else None})

    async def save_quietly(self) -> None:
        try:
            await self._save()
        except Exception as err:  # noqa: BLE001 — błąd dysku nie może cofnąć polecenia, które falownik już wykonał
            _LOGGER.warning("EMS: nie udało się zapisać stanu falownika: %s", err)

    async def shutdown(self) -> None:
        if self._store is not None and self.values:
            await self.save_quietly()
        await super().shutdown()

    async def execute(self, code, address, unit=None, **kwargs):
        if code in WRITE_CODES and not self.config.allow_write:
            raise HomeAssistantError(WRITE_OFF.format(self.config.name))
        if isinstance(self.modbus, (NetClient, EybondModbus, LuxClient, VoltronicClient)):
            return await self.modbus.execute(code, address, unit=unit, **kwargs)
        return await self.modbus.execute(code, address, **kwargs)

    # -------------------------------------------------------------- odczyt
    def _all_regs(self) -> list[Reg]:
        m = self.map
        return [r for g in (m.rare, m.raw, m.read, m.state) for i in g.values() for r in i.all_regs()]

    async def _sunspec(self, unit: int | None) -> dict[int, int]:
        """Adresy modeli SunSpec w tym urządzeniu (różnią się między modelami falownika, więc nie wpisujemy ich na stałe)."""
        for base in (40000, 50000, 0):
            try:
                if list(await self.execute(3, base, unit=unit, count=2)) != [0x5375, 0x6E53]:
                    continue
            except ModbusError:
                continue
            found, at = {}, base + 2
            for _ in range(60):
                try:
                    model, length = await self.execute(3, at, unit=unit, count=2)
                except (ModbusError, TimeoutError):
                    break
                if model == 0xFFFF or not 0 < length < 2000:
                    break
                found.setdefault(model, at)
                at += length + 2
            return found
        return {}

    async def _fetch(self, regs: list[Reg]) -> dict[Reg, Any]:
        """Czyta rejestry w jak najmniejszej liczbie zapytań; gdy falownik nie zna któregoś adresu, czyta je osobno i zapamiętuje brak."""
        now, want = time.monotonic(), {}
        for r in regs:
            if (p := r.place(self.sun)) is None:
                continue
            for addr, n in ((p[0], r.n), (p[1], 1)):
                if addr >= 0 and self._bad.get((r.code, r.unit, addr), 0) < now:
                    want[(r.code, r.unit if r.unit is not None else -1, addr)] = max(n, want.get((r.code, r.unit if r.unit is not None else -1, addr), 0))
        words: dict[tuple, int] = {}
        blocks: list[list[tuple[tuple, int]]] = []
        for key in sorted(want):
            b = blocks[-1] if blocks else None
            if b and b[0][0][:2] == key[:2] and key[2] - (b[-1][0][2] + b[-1][1]) <= self.map.connect["span"] \
                    and key[2] + want[key] - b[0][0][2] <= self.map.connect["size"]:
                b.append((key, want[key]))
            else:
                blocks.append([(key, want[key])])

        async def grab(part) -> None:
            code, unit, start = part[0][0]
            count = max(k[2] + n for k, n in part) - start
            data = await self.execute(code, start, unit=None if unit < 0 else unit, count=count)
            for i, v in enumerate(data):
                words[(code, unit, start + i)] = v

        absent = set()
        for part in blocks:
            unit = part[0][0][1]
            if unit in absent:
                continue
            try:
                await grab(part)
            except NO_UNIT:
                if unit < 0 or unit == self.config.mb_slave_id:
                    raise                        # milczy sam falownik
                absent.add(unit)
                self._bad.update({(k[0], unit, k[2]): now + RETRY_UNIT_S for k in want if k[1] == unit})
            except NO_REGISTER:
                for one in part:
                    if len(part) == 1:
                        self._bad[(one[0][0], None if one[0][1] < 0 else one[0][1], one[0][2])] = now + RETRY_BAD_S
                        break
                    try:
                        await grab([one])
                    except NO_REGISTER:
                        self._bad[(one[0][0], None if one[0][1] < 0 else one[0][1], one[0][2])] = now + RETRY_BAD_S
        got = {}
        for r in regs:
            if (p := r.place(self.sun)) is None:
                continue
            u = r.unit if r.unit is not None else -1
            raw = [words.get((r.code, u, p[0] + i)) for i in range(r.n)]
            if None in raw or (v := decode(r.kind, raw)) is None:
                continue
            if p[1] >= 0:
                sf = words.get((r.code, u, p[1]))
                if sf is None or sf == 0x8000:
                    continue
                v *= 10.0 ** (sf - 65536 if sf > 32767 else sf)
            got[r] = v * r.scale if not isinstance(v, str) and r.scale != 1.0 else v
        return got

    async def _read(self, *groups: dict[str, Item]) -> dict[str, Any]:
        items = {k: i for g in groups for k, i in g.items()}
        got = await self._fetch(list(dict.fromkeys(r for i in items.values() for r in i.all_regs())))
        out = {}
        for k, i in items.items():
            v = i.value(got, self.values)
            if isinstance(v, (int, float)):
                if (k in ("soc", "min_soc") and not 0 <= v <= 100) or (k in SENSORS and SENSORS[k][2] == "W" and abs(v) > MAX_W):
                    v = None                     # niemożliwy odczyt
                elif isinstance(v, float):
                    v = round(v, 3) + 0.0        # bez „-0.0”
            self.values[k] = out[k] = v
        return out

    async def get(self, runtime=0, requests=None):
        m, first = self.map, runtime == 0 and not self._own
        poll = max(5, int(m.connect["poll"]))
        groups = []
        if first or runtime % poll == 0:
            groups += [m.raw, {k: i for k, i in m.read.items() if SENSORS[k][2] == "W" or k in FAST}, m.state]
        if first or runtime % SLOW_S == 0:
            groups.append({k: i for k, i in m.read.items() if SENSORS[k][2] != "W" and k not in FAST})
        try:
            if self.control:
                try:
                    await self.control.tick()
                except (HomeAssistantError, ModbusError) as err:
                    _LOGGER.warning("EMS %s: nie udało się podtrzymać trybu: %s", self.config.name, err)
            if not groups:
                return {None: None}
            if runtime % RARE_S == 0 and not first and m.rare:
                await self._read(m.rare)
            out = await self._read(*groups)
        except Exception as e:
            if self.state.update(exception=e) or runtime == 0:
                await self.modbus.close()
                raise
            _LOGGER.debug("[%s] %s: %s", self.endpoint.host, type(e).__name__, e)
            return {}
        v = self.values
        if first:
            missing = [k for k in CORE if v.get(k) is None]
            if len(missing) == len(CORE):
                await self.modbus.close()
                raise HomeAssistantError(f"{self.config.name}: urządzenie odpowiada, ale to nie jest {m.label} (brak rejestrów mocy i baterii). Sprawdź wybraną markę i numer urządzenia.")
            if missing:
                _LOGGER.warning("EMS %s: falownik nie podał: %s", self.config.name, ", ".join(missing))
        if "load_power" not in m.read and None not in (parts := [v.get("pv_power"), v.get("battery_power"), v.get("grid_power")]):
            v["load_power"] = out["load_power"] = round(max(0.0, sum(parts)), 1)
        self._own = {k for k in m.read if v.get(k) is not None} | self._own | {"-"}
        out.update(self.days.update(v, self._own, dt_util.now().date().isoformat(), time.monotonic()))
        changed = self.control.observe() if self.control and self.values else False
        if changed or time.monotonic() - self._saved > 300:
            await self._save()
        self.state.update()
        keys = self.profile.parser.keys if self.profile else {}
        return {keys[k]: (x, None) for k, x in out.items() if k in keys}


# ------------------------------------------------------------------ rozpoznanie falownika po samym adresie
async def identify(host: str) -> list[dict[str, Any]]:
    """Sprawdza (tylko odczyt), co stoi pod adresem: każda mapa z sekcją „identify” ma rejestr z nazwą modelu albo producenta."""
    loop, open_ports = asyncio.get_running_loop(), {}
    tries = []
    for p in sorted(FOLDER.glob(PREFIX + "*.yaml")):
        m = await loop.run_in_executor(None, load, p.name)
        if rule := m.data.get("identify"):
            tries += [({"id": p.stem, "label": m.label, **m.connect}, p.name, rule),
                      *(({**m.connect, **x}, p.name, rule) for x in m.data.get("also") or [] if x["transport"] == UDP)]
    for c, profile, rule in sorted(tries, key=lambda x: x[0]["transport"] == UDP):
        if c["transport"] != UDP:
            if c["port"] not in open_ports:
                try:
                    _r, w = await asyncio.wait_for(asyncio.open_connection(host, c["port"]), 2.5)
                    w.close()
                    open_ports[c["port"]] = True
                except (OSError, TimeoutError):
                    open_ports[c["port"]] = False
            if not open_ports[c["port"]]:
                continue
        client = NetClient(host, c["port"], c["transport"], c["slave"], float(c["wait"]), 0.05)
        try:
            for spec, pattern in rule.items():
                r = Reg(spec)
                try:
                    v = decode(r.kind, list(await asyncio.wait_for(client.execute(r.code, r.addr, unit=r.unit, count=r.n), 2.5 + float(c["wait"]))))
                except (ModbusError, OSError, TimeoutError, ValueError):
                    continue
                if v is not None and re.search(pattern, str(v), re.I):
                    return [{"id": c["id"], "profile": profile, "label": c["label"], "model": v if isinstance(v, str) else ""}]
        finally:
            await client.close()
    return []
