"""Skąd bierze się odczyt baterii: Bluetooth, kabel, encje Home Assistanta albo inny EMS (MQTT). Każde źródło ma `read()` i `close()`."""
from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import re
import sys
import time
from typing import Any

from ..const import DOMAIN
from . import cable, link
from .sample import clean, num, problem, usable

_LOGGER = logging.getLogger(__name__)
MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
_BLE = __package__ + ".ble"


class SourceError(Exception):
    """Błąd do pokazania użytkownikowi (tekst po polsku)."""


def explain(err: BaseException, src: str) -> str:
    """Powód braku odczytu zwykłymi słowami."""
    if isinstance(err, SourceError):
        return str(err)
    if isinstance(err, link.LinkError):
        if err.reason == "denied":
            return "EMS nie ma dostępu do portu USB."
        return str(err)
    if isinstance(err, link.NoReply):
        return "Bateria nie odpowiada. Sprawdź przewody A i B, numer baterii i czy BMS jest obudzony."
    if isinstance(err, cable.WrongData):
        return f"To nie ten rodzaj BMS albo zła prędkość: {err}."
    name = type(err).__name__
    if src == "ble":
        if "Config" in name:
            return "BMS chce kodu PIN albo podany PIN jest zły."
        if "Unsupported" in name:
            return "Ta bateria nie ma usług tego rodzaju BMS. Wybierz inny rodzaj."
        if "Data" in name:
            return "BMS wysłał nieczytelne dane."
        return "Nie mogę połączyć się przez Bluetooth. Zamknij aplikację BMS w telefonie (bateria przyjmuje jedno połączenie) i sprawdź odległość."
    if isinstance(err, TimeoutError):
        return "Bateria nie odpowiedziała na czas."
    return f"Błąd odczytu ({name})"


# ------------------------------------------------------------------ Bluetooth


class Ble:
    """Dostęp do Bluetooth: przez Home Assistanta (także bramki ESPHome) albo własny skaner w wersji samodzielnej."""

    def __init__(self, hass) -> None:
        self.hass = hass
        self._lock = asyncio.Lock()
        self._seen: dict[str, tuple[float, Any, Any]] = {}      # MAC → (czas, urządzenie, ogłoszenie)

    @property
    def native(self) -> bool:
        """Prawdziwy Home Assistant z włączoną integracją Bluetooth."""
        return "bluetooth" in getattr(self.hass.config, "components", ())

    async def _mod(self, name: str):
        full = f"{_BLE}.{name}" if name else _BLE
        if full in sys.modules:
            return sys.modules[full]
        try:
            return await self.hass.async_add_executor_job(importlib.import_module, full)
        except ImportError as err:
            _LOGGER.debug("EMS BMS: brak modułu Bluetooth: %s", err)
            raise SourceError("Brak obsługi Bluetooth. W terminalu tego urządzenia uruchom raz: sudo apt install bluez python3-bleak, a potem uruchom EMS ponownie."
                              if self._standalone() else "W tym Home Assistancie nie ma biblioteki Bluetooth.") from err

    def _standalone(self) -> bool:
        return "ems_local" in self.hass.data

    async def reason(self) -> str:
        """Pusty tekst = Bluetooth działa; inaczej co zrobić."""
        if self.native:
            from homeassistant.components import bluetooth
            if not bluetooth.async_scanner_count(self.hass, connectable=True):
                return "Home Assistant nie ma działającego odbiornika Bluetooth. Podłącz adapter USB albo dodaj bramkę ESPHome (Bluetooth proxy)."
            return ""
        if not self._standalone():
            return "W Home Assistancie nie jest włączony Bluetooth: Ustawienia → Urządzenia i usługi → Dodaj → Bluetooth."
        try:
            await self._mod("basebms")
        except SourceError as err:
            return str(err)
        return ""

    async def _scan_own(self, seconds: float) -> None:
        await self._mod("basebms")
        from bleak import BleakScanner
        async with self._lock:
            try:
                found = await BleakScanner.discover(timeout=seconds, return_adv=True)
            except Exception as err:  # noqa: BLE001 — brak adaptera, wyłączony BlueZ, brak uprawnień
                _LOGGER.debug("EMS BMS: skan Bluetooth: %r", err)
                raise SourceError("Bluetooth nie działa: brak adaptera albo jest wyłączony.") from err
            now = time.monotonic()
            for dev, adv in found.values():
                self._seen[dev.address.upper()] = (now, dev, adv)

    async def scan(self, seconds: float = 8.0) -> list[dict[str, Any]]:
        if why := await self.reason():
            raise SourceError(why)
        rows = []
        if self.native:
            await self._mod("basebms")
            from homeassistant.components import bluetooth
            for i in bluetooth.async_discovered_service_info(self.hass, connectable=True):
                rows.append((i.address.upper(), i.name, i.rssi, i.advertisement))
        else:
            await self._scan_own(seconds)
            limit = time.monotonic() - 60
            rows = [(mac, dev.name or adv.local_name or "", adv.rssi, adv) for mac, (at, dev, adv) in self._seen.items() if at >= limit]
        utils = await self._mod("utils")
        out = []
        for mac, name, rssi, adv in rows:
            try:
                hits = await utils.identify(adv, mac)
            except Exception as err:  # noqa: BLE001 — dziwne ogłoszenie obcego urządzenia
                _LOGGER.debug("EMS BMS: rozpoznanie %s: %r", mac, err)
                hits = []
            cls = hits[0] if hits else None
            name = "" if not name or name.upper().replace("-", ":") == mac else str(name).strip()
            out.append({"mac": mac, "name": name[:60], "rssi": rssi, "type": cls.bms_type() if cls else "", "label": cls.bms_descr() if cls else "",
                        "pin": bool(cls and cls.ACCEPT_SECRET)})
        out.sort(key=lambda r: (not r["type"], -(r["rssi"] or -127)))
        return out[:80]

    async def types(self) -> list[dict[str, Any]]:
        utils = await self._mod("utils")
        classes = await self.hass.async_add_executor_job(utils.available_bms)
        return sorted(({"type": c.bms_type(), "label": c.bms_descr(), "pin": bool(c.ACCEPT_SECRET)} for c in classes), key=lambda r: r["label"].lower())

    async def device(self, mac: str):
        if why := await self.reason():
            raise SourceError(why)
        if self.native:
            from homeassistant.components import bluetooth
            dev = bluetooth.async_ble_device_from_address(self.hass, mac, connectable=True)
        else:
            row = self._seen.get(mac)
            if row is None or time.monotonic() - row[0] > 120:
                await self._scan_own(8.0)
                row = self._seen.get(mac)
            dev = row[1] if row and time.monotonic() - row[0] < 120 else None
        if dev is None:
            raise SourceError("Nie widzę tej baterii przez Bluetooth: za daleko, uśpiona albo połączona z aplikacją w telefonie.")
        return dev

    def forget(self, mac: str) -> None:
        self._seen.pop(mac, None)


_TS = {"cell_max": "cell", "cell_min": "cell"}


def from_ble(d: dict[str, Any]) -> dict[str, Any]:
    """Odczyt biblioteki Bluetooth → wspólny kształt."""
    def base(x: dict[str, Any]) -> dict[str, Any]:
        return {"voltage": x.get("voltage"), "current": x.get("current"), "power": x.get("power"), "soc": x.get("battery_level"), "soh": x.get("battery_health"),
                "cycles": x.get("cycles"), "remain_ah": x.get("cycle_charge"), "cap_ah": x.get("design_capacity"), "cells": x.get("cell_voltages"),
                "temps": [{"v": float(t), "k": _TS.get(str(getattr(t, "kind", "generic")), str(getattr(t, "kind", "generic")))} for t in x.get("temperatures") or []]}
    out = base(d)
    out.update(chg=d.get("charge_mosfet"), dsg=d.get("discharge_mosfet"), bal=d.get("balancer"), heat=d.get("heater"), bal_a=d.get("balance_current"))
    if out["bal"] is None and "balancing_cells" in d:
        out["bal"] = bool(d["balancing_cells"])
    out["problems"] = [problem(p.kind.value, p.level.name.lower()) for p in d.get("problems") or []]
    out["packs"] = [base(p) for p in d.get("packs") or []]
    return out


class BleSource:
    timeout = 75.0

    def __init__(self, mgr, cfg: dict[str, Any]) -> None:
        self.ble: Ble = mgr.ble
        self.cfg = cfg
        self._bms = None
        self.info: dict[str, str] = {}
        self._asked = False

    async def read(self) -> dict[str, Any]:
        if self._bms is None:
            utils = await self.ble._mod("utils")
            cls = await utils.get_bms_cls(self.cfg["type"])
            if cls is None:
                raise SourceError("Nieznany rodzaj BMS.")
            pkg = await self.ble._mod("")
            dev = await self.ble.device(self.cfg["mac"])
            secret = self.cfg.get("pin") or "" if cls.ACCEPT_SECRET else ""
            self._bms = cls(dev, config=pkg.BMSConfig(keep_alive=not self.cfg.get("release"), secret=secret))
        s = clean(from_ble(await self._bms.update()))
        if not usable(s):
            raise SourceError("BMS odpowiedział, ale bez danych baterii.")
        if not self._asked:
            self._asked = True
            with contextlib.suppress(Exception):
                i = await self._bms.device_info()
                self.info = {k: str(v)[:60] for k, v in (("maker", i.get("manufacturer")), ("model", i.get("model")), ("sw", i.get("sw_version") or i.get("fw_version")),
                                                        ("serial", i.get("serial_number"))) if v}
        return s

    async def close(self) -> None:
        bms, self._bms = self._bms, None
        if bms is not None:
            self.ble.forget(self.cfg["mac"])
            with contextlib.suppress(Exception):
                async with asyncio.timeout(10):
                    await bms.disconnect(reset=True)


# ------------------------------------------------------------------ kabel


class CableSource:
    timeout = 25.0

    def __init__(self, mgr, cfg: dict[str, Any]) -> None:
        self.links: link.Links = mgr.links
        self.cfg = cfg
        self._link: link.Link | None = None
        self._drv: cable.Driver | None = None
        self.info: dict[str, str] = {}
        self._asked = False

    async def read(self) -> dict[str, Any]:
        if self._drv is None:
            cls = cable.DRIVERS.get(self.cfg.get("proto"))
            if cls is None:
                raise SourceError("Nieznany rodzaj BMS.")
            self._link = self.links.acquire(self.cfg)
            self._drv = cls(self._link, int(self.cfg.get("addr") or 0))
        s = await self._drv.read()
        if not self._asked:
            self._asked = True
            with contextlib.suppress(link.NoReply, cable.WrongData, ValueError, IndexError):
                self.info = {"maker": self._drv.name.split(" — ")[0], **{k: v[:60] for k, v in (await self._drv.about()).items() if v}}
        return s

    async def close(self) -> None:
        lk, self._link, self._drv = self._link, None, None
        if lk is not None:
            await self.links.release(lk)


# ------------------------------------------------------------------ encje Home Assistanta

_CELL = re.compile(r"(?:cell|ogniw\w*|celi|celli|zelle)\D{0,24}?(\d{1,2})(?:\D|$)|(?:^|_)c(\d{1,2})_?(?:volt|v)", re.I)
_NOTCELL = re.compile(r"min|max|avg|average|delta|diff|srednia|resist|wire|temp|count|number|limit|protect|alarm|recover|trigger|under|over|start|balanc|cutoff|target", re.I)


def map_entities(states: list[Any]) -> dict[str, Any]:
    """Dobiera encje jednego urządzenia do pól odczytu (nazwa, jednostka, klasa). Zwraca {pole: entity_id, "cells": [...], "temps": [...]}."""
    out: dict[str, Any] = {"cells": [], "temps": []}
    cells: dict[int, str] = {}

    def put(k: str, eid: str, better: bool = False) -> None:
        if k not in out or better:
            out[k] = eid
    for st in states:
        eid, a = st.entity_id, st.attributes or {}
        dom, name = eid.split(".", 1)
        unit = str(a.get("unit_of_measurement") or "")
        dc = str(a.get("device_class") or "")
        n = name.lower()
        fn = str(a.get("friendly_name") or "")
        if dom == "sensor":
            cv = a.get("cell_voltages")
            if isinstance(cv, list) and cv and "cells_attr" not in out:
                out["cells_attr"] = eid
            if unit in ("V", "mV"):
                m = _CELL.search(n) or _CELL.search(fn)
                if m and not _NOTCELL.search(n):
                    cells.setdefault(int(m.group(1) or m.group(2)), eid)
                elif not re.search(r"cell|ogniw|limit|protect|charg|start|stop|float|absorp|delta|under|over|recover|trigger|cutoff|port", n):
                    put("voltage", eid, bool(re.search(r"total|pack|battery_voltage|napiecie_baterii", n)))
            elif unit in ("A", "mA") and not re.search(r"limit|max|balanc|protect|heat|request|allow|over", n):
                if re.search(r"(?<!dis)charg(?:e|ing)_current|prad_ladowania", n):
                    put("current_chg", eid)
                elif re.search(r"discharg(?:e|ing)_current|prad_rozladowania", n):
                    put("current_dsg", eid)
                else:
                    put("current", eid)
            elif unit in ("W", "kW") and not re.search(r"(?:dis)?charg(?:e|ing)_power|limit|max|heat|moc_(?:ro)?z?ladowania", n):
                put("power", eid)
            elif unit == "%" and (dc == "battery" or re.search(r"soc|state_of_charge|stan_naladowania", n)) and not re.search(r"soh|health|limit|min|max|target", n):
                put("soc", eid)
            elif re.search(r"soh|state_of_health|battery_health", n) and unit in ("%", ""):
                put("soh", eid)
            elif unit in ("°C", "°F") and not re.search(r"limit|protect|recover|alarm|trigger|under|over|max|min", n):
                out["temps"].append(eid)
            elif unit == "Ah" and re.search(r"remain|residual|pozosta|cycle_charge", n):
                put("remain_ah", eid)
            elif unit == "Ah" and re.search(r"full|nominal|design|total_battery_cap|rated|pojemnosc", n) and not re.search(r"cycle|used", n):
                put("cap_ah", eid)
            elif re.search(r"(?:charging_|battery_)?cycles?$|cycle_count|cykle", n) and unit in ("", "cycles", "x"):
                put("cycles", eid)
        elif dom == "binary_sensor" and dc == "problem":
            out.setdefault("problems", []).append(eid)
    out["cells"] = [cells[i] for i in sorted(cells)] if cells and sorted(cells) == list(range(min(cells), min(cells) + len(cells))) else []
    out["temps"] = out["temps"][:12]
    return out


def good_map(m: dict[str, Any]) -> bool:
    return bool(m.get("voltage") and (m.get("soc") or m["cells"] or m.get("cells_attr")) and (m.get("current") or m.get("power") or m.get("current_chg")))


class EntitySource:
    timeout = 5.0

    def __init__(self, mgr, cfg: dict[str, Any]) -> None:
        self.hass, self.cfg = mgr.hass, cfg
        self.info: dict[str, str] = {}
        self._map: dict[str, Any] | None = None
        self._map_at = 0.0

    @staticmethod
    def device_states(hass, device_id: str) -> list[Any]:
        from homeassistant.helpers import entity_registry as er
        out = []
        for e in list(er.async_get(hass).entities.values()):
            if getattr(e, "device_id", None) == device_id and getattr(e, "platform", "") != DOMAIN and not getattr(e, "disabled_by", None):
                st = hass.states.get(e.entity_id)
                if st is not None:
                    out.append(st)
        return out

    @classmethod
    def scan(cls, hass) -> list[dict[str, Any]]:
        from homeassistant.helpers import device_registry as dr, entity_registry as er
        per: dict[str, int] = {}
        for e in list(er.async_get(hass).entities.values()):
            if getattr(e, "device_id", None) and getattr(e, "platform", "") != DOMAIN and e.entity_id.startswith("sensor."):
                per[e.device_id] = per.get(e.device_id, 0) + 1
        reg, out = dr.async_get(hass), []
        for did, n in per.items():
            if n < 3:
                continue
            states = cls.device_states(hass, did)
            m = map_entities(states)
            if not good_map(m) or not (m["cells"] or m.get("cells_attr") or m.get("soh") or m.get("cap_ah")):
                continue                                    # falownik też ma napięcie i SOC baterii; BMS poznajemy po ogniwach albo pojemności
            d = reg.async_get(did)
            out.append({"device_id": did, "name": str(getattr(d, "name_by_user", None) or getattr(d, "name", None) or "Bateria")[:60],
                        "label": " ".join(str(x) for x in (getattr(d, "manufacturer", ""), getattr(d, "model", "")) if x)[:80],
                        "cells": len(m["cells"]) or len((hass.states.get(m["cells_attr"]).attributes or {}).get("cell_voltages") or []) if m["cells"] or m.get("cells_attr") else 0})
        return sorted(out, key=lambda r: r["name"].lower())

    def _val(self, eid: str | None, scale: dict[str, float] | None = None) -> float | None:
        st = self.hass.states.get(eid) if eid else None
        f = num(st.state) if st is not None else None
        if f is None:
            return None
        unit = str((st.attributes or {}).get("unit_of_measurement") or "")
        if unit == "°F":
            return (f - 32) / 1.8
        return f * {"mV": 0.001, "mA": 0.001, "kW": 1000.0}.get(unit, 1.0)

    async def read(self) -> dict[str, Any]:
        if self._map is None or time.monotonic() - self._map_at > 60:
            states = self.device_states(self.hass, self.cfg["device_id"])
            self._map, self._map_at = map_entities(states), time.monotonic()
        m = self._map
        if not good_map(m):
            self._map = None
            raise SourceError("Encje tej baterii są niedostępne w Home Assistancie.")
        cells = [self._val(e) for e in m["cells"]]
        if not cells and m.get("cells_attr"):
            st = self.hass.states.get(m["cells_attr"])
            cells = list((st.attributes or {}).get("cell_voltages") or []) if st else []
        cur = self._val(m.get("current"))
        if cur is None and (m.get("current_chg") or m.get("current_dsg")):
            c, d = self._val(m.get("current_chg")), self._val(m.get("current_dsg"))
            cur = None if c is None and d is None else abs(c or 0) - abs(d or 0)
        power = self._val(m.get("power"))
        if self.cfg.get("invert"):
            cur, power = (-cur if cur is not None else None), (-power if power is not None else None)
        if cur is not None and power is not None and abs(power) > 20 and (cur < 0) != (power < 0):
            power = None                                    # sprzeczne znaki: moc liczymy z napięcia i prądu
        if cur is None and power is not None and (v := self._val(m.get("voltage"))):
            cur = power / v
        s = clean({"voltage": self._val(m.get("voltage")), "current": cur, "power": power, "soc": self._val(m.get("soc")), "soh": self._val(m.get("soh")),
                   "cycles": self._val(m.get("cycles")), "remain_ah": self._val(m.get("remain_ah")), "cap_ah": self._val(m.get("cap_ah")), "cells": cells,
                   "temps": [{"v": self._val(e), "k": "mosfet" if re.search(r"mos|fet|power_tube", e) else "generic"} for e in m["temps"]],
                   "problems": [problem("other", "warn", str((st.attributes or {}).get("friendly_name") or "Alarm BMS")[:80]) for e in m.get("problems", [])
                                if (st := self.hass.states.get(e)) is not None and st.state == "on"]})
        if not usable(s):
            raise SourceError("Encje tej baterii są niedostępne w Home Assistancie.")
        return s

    async def close(self) -> None:
        self._map = None


# ------------------------------------------------------------------ inny EMS (Remote)


class RemoteSource:
    timeout = 5.0

    def __init__(self, mgr, cfg: dict[str, Any]) -> None:
        self.mq, self.cfg = mgr.mq, cfg
        self.info: dict[str, str] = {}

    async def read(self) -> dict[str, Any]:
        row = self.mq.battery(self.cfg["gw"], self.cfg["bid"])
        if isinstance(row, str):
            raise SourceError(row)
        self.info = {k: str(v)[:60] for k, v in (row.get("info") or {}).items() if k in ("maker", "model", "sw", "serial")}
        s = clean(row["s"])
        if not usable(s):
            raise SourceError("Drugi EMS nie ma teraz odczytu tej baterii.")
        return s

    async def close(self) -> None:
        return


SOURCES = {"ble": BleSource, "cable": CableSource, "ha": EntitySource, "mqtt": RemoteSource}
