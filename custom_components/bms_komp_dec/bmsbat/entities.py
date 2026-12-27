"""Encje baterii BMS: osobne urządzenie dla każdej baterii i jedno dla sumy. Napięcia pojedynczych ogniw są domyślnie wyłączone."""
from __future__ import annotations

import time
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorEntity

from ..const import DOMAIN
from .sample import BAD

HEARTBEAT_S = 60.0
# klucz: (nazwa, jednostka, klasa, klasa stanu, ikona, próg zmiany, miejsca po przecinku, końcówka entity_id)
SENSORS: dict[str, tuple] = {
    "soc": ("Stan naładowania", "%", "battery", "measurement", None, 0.1, 1, "stan_naladowania"),
    "voltage": ("Napięcie", "V", "voltage", "measurement", None, 0.05, 2, "napiecie"),
    "current": ("Prąd", "A", "current", "measurement", None, 0.1, 2, "prad"),
    "power": ("Moc", "W", "power", "measurement", None, 5, 0, "moc"),
    "delta_mv": ("Różnica napięć ogniw", "mV", None, "measurement", "mdi:arrow-expand-vertical", 2, 0, "roznica_ogniw"),
    "cell_min": ("Najniższe ogniwo", "V", "voltage", "measurement", None, 0.003, 3, "ogniwo_min"),
    "cell_max": ("Najwyższe ogniwo", "V", "voltage", "measurement", None, 0.003, 3, "ogniwo_max"),
    "temp_max": ("Temperatura najwyższa", "°C", "temperature", "measurement", None, 0.3, 1, "temperatura_max"),
    "temp_min": ("Temperatura najniższa", "°C", "temperature", "measurement", None, 0.3, 1, "temperatura_min"),
    "temp_mos": ("Temperatura tranzystorów BMS", "°C", "temperature", "measurement", None, 0.5, 1, "temperatura_mos"),
    "soh": ("Kondycja (SOH)", "%", None, "measurement", "mdi:battery-heart-variant", 0.1, 1, "kondycja"),
    "cycles": ("Cykle", None, None, "total_increasing", "mdi:battery-sync", 1, 0, "cykle"),
}
ENERGY = {
    "e_in": ("Energia naładowana łącznie", 0, "tot", "total_increasing", "energia_naladowana"),
    "e_out": ("Energia rozładowana łącznie", 1, "tot", "total_increasing", "energia_rozladowana"),
    "d_in": ("Naładowano dziś", 0, "day", "total_increasing", "naladowano_dzis"),
    "d_out": ("Rozładowano dziś", 1, "day", "total_increasing", "rozladowano_dzis"),
    "m_in": ("Naładowano w miesiącu", 0, "month", "total_increasing", "naladowano_miesiac"),
    "m_out": ("Rozładowano w miesiącu", 1, "month", "total_increasing", "rozladowano_miesiac"),
}
SUM = ("soc", "power", "current", "voltage", "delta_mv", "temp_max", "temp_min")
_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")


def _slug(text: str) -> str:
    out = "".join(c if c.isascii() and c.isalnum() else "_" for c in text.lower().translate(_PL))
    return "_".join(x for x in out.split("_") if x)[:30] or "bateria"


class _Base:
    _attr_should_poll = False
    _attr_has_entity_name = True

    def _init(self, mgr, bid: str, key: str, name: str, domain: str, tail: str) -> None:
        self._mgr, self._bid, self._k = mgr, bid, key
        self._attr_name = name
        self._attr_unique_id = f"bms_komp_dec_v7_bat_{bid}_{key}"
        label = "razem" if bid == "sum" else mgr.bats[bid].cfg["name"]
        # nazwa zaczyna się od „bateria_bms_”, żeby wyszukiwanie encji falownika po końcówce nigdy na nią nie trafiło
        self.entity_id = f"{domain}.bateria_bms_{_slug(label)}_{tail}"
        self._wrote: Any = object()
        self._wrote_at = 0.0

    @property
    def device_info(self) -> dict[str, Any]:
        if self._bid == "sum":
            return {"identifiers": {(DOMAIN, "bat_sum")}, "name": "BMS razem", "manufacturer": "komp-dec", "model": "Suma baterii"}
        b = self._mgr.bats.get(self._bid)
        i = b.info if b else {}
        out = {"identifiers": {(DOMAIN, f"bat_{self._bid}")}, "name": f"BMS {b.cfg['name'] if b else ''}".strip(), "manufacturer": i.get("maker") or "BMS",
               "model": i.get("model") or "Bateria"}
        if i.get("sw"):
            out["sw_version"] = i["sw"]
        return out

    async def async_added_to_hass(self) -> None:
        self._mgr._listeners.append(self._tick)

    async def async_will_remove_from_hass(self) -> None:
        if self._tick in self._mgr._listeners:
            self._mgr._listeners.remove(self._tick)

    def _row(self) -> tuple[bool, dict[str, Any]]:
        if self._bid == "sum":
            t = self._mgr.total()
            return t["live"] > 0, t
        b = self._mgr.bats.get(self._bid)
        return (b.ok, b.s or {}) if b else (False, {})

    def _tick(self) -> None:
        """Zapis stanu: po istotnej zmianie (nie częściej niż „odśwież encje co”) albo raz na minutę."""
        if self._bid != "sum" and self._bid not in self._mgr.bats:
            return
        now = time.monotonic()
        val = self._now()
        if val == self._wrote and type(val) is type(self._wrote):
            return
        age = now - self._wrote_at
        if self._big(val) and age >= self._mgr.opts["ent_s"] - 0.5 or age >= HEARTBEAT_S:
            self._wrote, self._wrote_at = val, now
            self._put(val)
            self.async_write_ha_state()

    def _big(self, val: Any) -> bool:
        return True


class BatSensor(_Base, SensorEntity):
    def __init__(self, mgr, bid: str, key: str) -> None:
        name, unit, dc, sc, icon, self._db, self._dig, tail = SENSORS[key]
        self._init(mgr, bid, key, name, "sensor", tail)
        self._attr_native_unit_of_measurement, self._attr_device_class, self._attr_state_class, self._attr_icon = unit, dc, sc, icon
        self._attr_native_value = None
        self._attr_available = False

    def _now(self):
        ok, s = self._row()
        v = s.get(self._k) if ok else None
        return (ok, round(v, self._dig) if self._dig else int(round(v))) if v is not None else (ok, None)

    def _big(self, val) -> bool:
        w = self._wrote
        return not isinstance(w, tuple) or w[0] != val[0] or w[1] is None or val[1] is None or abs(w[1] - val[1]) >= self._db * 0.999

    def _put(self, val) -> None:
        self._attr_available, self._attr_native_value = val


class BatEnergy(_Base, SensorEntity):
    """Liczniki energii: działają także w panelu Energia Home Assistanta. Zostają dostępne, gdy bateria chwilowo zamilknie."""

    def __init__(self, mgr, bid: str, key: str) -> None:
        name, self._i, self._what, sc, tail = ENERGY[key]
        self._init(mgr, bid, key, name, "sensor", tail)
        self._attr_native_unit_of_measurement, self._attr_device_class, self._attr_state_class = "kWh", "energy", sc
        self._attr_native_value = None

    def _now(self):
        e = self._mgr.total() if self._bid == "sum" else self._mgr.energy(self._bid)
        return round(e[self._what][self._i], 2)

    def _put(self, val) -> None:
        self._attr_native_value = val


class BatCell(_Base, SensorEntity):
    _attr_entity_registry_enabled_default = False

    def __init__(self, mgr, bid: str, no: int) -> None:
        self._no = no
        self._init(mgr, bid, f"cell{no}", f"Ogniwo {no}", "sensor", f"ogniwo_{no:02d}")
        self._attr_native_unit_of_measurement, self._attr_device_class, self._attr_state_class = "V", "voltage", "measurement"
        self._attr_native_value = None
        self._attr_available = False

    def _now(self):
        ok, s = self._row()
        c = s.get("cells") or []
        return ok, c[self._no - 1] if ok and self._no <= len(c) else None

    def _big(self, val) -> bool:
        w = self._wrote
        return not isinstance(w, tuple) or w[0] != val[0] or w[1] is None or val[1] is None or abs(w[1] - val[1]) >= 0.0025

    def _put(self, val) -> None:
        self._attr_available, self._attr_native_value = val


class BatLink(_Base, BinarySensorEntity):
    def __init__(self, mgr, bid: str) -> None:
        self._init(mgr, bid, "link", "Połączenie", "binary_sensor", "polaczenie")
        self._attr_device_class = "connectivity"
        self._attr_is_on = None

    def _now(self):
        b = self._mgr.bats.get(self._bid)
        return bool(b and b.ok)

    def _put(self, val) -> None:
        self._attr_is_on = val


class BatAlarm(_Base, BinarySensorEntity):
    def __init__(self, mgr, bid: str) -> None:
        self._init(mgr, bid, "alarm", "Alarm", "binary_sensor", "alarm")
        self._attr_device_class = "problem"
        self._attr_is_on = None
        self._attr_available = False

    def _now(self):
        ok, s = self._row()
        return ok, tuple(p["text"] for p in s.get("problems") or [] if p["level"] in BAD)

    def _put(self, val) -> None:
        self._attr_available, self._attr_is_on = val[0], bool(val[1])
        self._attr_extra_state_attributes = {"opis": list(val[1])}


def build_sensors(mgr, bid: str) -> list[SensorEntity]:
    if bid == "sum":
        return [BatSensor(mgr, bid, k) for k in SUM] + [BatEnergy(mgr, bid, k) for k in ENERGY]
    s = mgr.bats[bid].s or {}
    # najpierw pierwszy odczyt: liczba ogniw i to, co ten BMS w ogóle podaje
    skip = {k for k in ("soh", "cycles", "temp_mos", "temp_min", "temp_max", "delta_mv", "cell_min", "cell_max") if s and s.get(k) is None}
    return [BatSensor(mgr, bid, k) for k in SENSORS if k not in skip] + [BatEnergy(mgr, bid, k) for k in ENERGY] + \
        [BatCell(mgr, bid, n + 1) for n in range(len(s.get("cells") or []))]


def build_binary(mgr, bid: str) -> list[BinarySensorEntity]:
    return [] if bid == "sum" else [BatLink(mgr, bid), BatAlarm(mgr, bid)]
