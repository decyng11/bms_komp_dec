"""Wspólne funkcje pomocnicze EMS komp-dec (bez zależności od innych modułów integracji)."""
from __future__ import annotations

import logging
import math
import time
from typing import Any, Callable

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

UID_PREFIX = "bms_komp_dec_v7_"
BAD_STATES = ("unknown", "unavailable", "none", "")


def is_num(v: Any, limit: float = 1e12) -> bool:
    """Liczba skończona w rozsądnym zakresie (nie bool). Porównania zamiast isfinite: ogromny int z pliku nie rzuca wyjątku."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -limit < v < limit


def is_ts(v: Any) -> bool:
    """Znacznik czasu, który da się zamienić na datę (do ok. 2096 r.)."""
    return is_num(v) and 0 <= v < 4e9


def find_eid(hass: HomeAssistant, domain: str, key: str) -> str:
    """entity_id encji integracji (przez unique_id; fallback na domyślny)."""
    try:
        eid = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{UID_PREFIX}{key}")
    except Exception:  # noqa: BLE001
        eid = None
    return eid or f"{domain}.bms_{key}"


def state_str(hass: HomeAssistant, eid: str | None) -> str | None:
    if not eid:
        return None
    st = hass.states.get(eid)
    if st is None or str(st.state).lower() in BAD_STATES:
        return None
    return str(st.state)


def state_float(hass: HomeAssistant, eid: str | None, default: float | None = None) -> float | None:
    raw = state_str(hass, eid)
    if raw is None:
        return default
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return default
    return val if math.isfinite(val) else default      # „nan”/„inf” z sensorów szablonowych


OTHERS_KEY = "bms_komp_dec_others"            # hass.data: (encje falowników z innych integracji, encje falownika sterowanego)
_FOREIGN: dict[int, tuple[float, frozenset[str]]] = {}
_FOREIGN_S = 15.0


def reset_foreign() -> None:
    _FOREIGN.clear()


def foreign_entities(hass: HomeAssistant) -> frozenset[str]:
    """Encje dodatkowych falowników (tylko odczyt). Wyszukiwanie encji sterujących „po końcówce nazwy” nigdy nie może na nie trafić."""
    key, now = id(hass), time.monotonic()
    hit = _FOREIGN.get(key)
    if hit and now - hit[0] < _FOREIGN_S:
        return hit[1]
    out: set[str] = set()
    try:
        from homeassistant.helpers import entity_registry as er
        ents = list(er.async_get(hass).entities.values())
        extra = {e.entry_id for e in hass.config_entries.async_entries(DOMAIN) if (e.data or {}).get("extra")}
        others, mine = hass.data.get(OTHERS_KEY) or ((), ())
        by_id = {e.entity_id: e for e in ents}
        keep = {getattr(by_id.get(x), "device_id", None) for x in mine}
        devs = {getattr(by_id.get(x), "device_id", None) for x in others} - keep - {None}
        out = {e.entity_id for e in ents if getattr(e, "config_entry_id", None) in extra or getattr(e, "device_id", None) in devs}
        out |= {x for x in others if x not in mine}
        out -= set(mine)
    except Exception:  # noqa: BLE001 — bez rejestru encji zachowanie jak przy jednym falowniku
        pass
    res = frozenset(out)
    _FOREIGN[key] = (now, res)
    return res


def own_entity_ids(hass: HomeAssistant, domain: str) -> list[str]:
    """Encje domeny bez tych, które należą do dodatkowych falowników."""
    bad = foreign_entities(hass)
    return [e for e in hass.states.async_entity_ids(domain) if e not in bad]


def number_value(hass: HomeAssistant, key: str, default: float) -> float:
    val = state_float(hass, find_eid(hass, "number", key))
    return default if val is None else val


def switch_on(hass: HomeAssistant, key: str, default: bool = False) -> bool:
    raw = state_str(hass, find_eid(hass, "switch", key))
    if raw is None:
        return default
    return raw == "on"


def clean_forecast(hass: HomeAssistant) -> bool:
    """„Czysta prognoza”: główny przełącznik wyłączający wszystkie korekty prognoz (PV z historii, ostrożność, zużycie na żywo i samokorekta zużycia)."""
    return switch_on(hass, "clean_forecast", False)


def wear_cost_per_kwh(hass: HomeAssistant, capacity_kwh: float) -> float:
    """Koszt zużycia baterii (zł) na każdą kWh, która przez nią przechodzi: cena baterii / (cykle × pojemność).

    0, gdy cena baterii nie jest ustawiona (number.bms_battery_price_pln = 0) — wtedy planer działa jak dotąd."""
    price = number_value(hass, "battery_price_pln", 0.0)
    cycles = number_value(hass, "battery_cycles", 6000.0)
    try:
        cap = float(capacity_kwh)
    except (TypeError, ValueError):
        return 0.0
    if not (math.isfinite(price) and math.isfinite(cycles) and math.isfinite(cap)) or price <= 0 or cycles <= 0 or cap <= 0:
        return 0.0
    return price / (cycles * cap)


def normalize_price(value: float | None) -> float | None:
    """Ceny > 20 traktujemy jako PLN/MWh (RCE z PSE) i przeliczamy na PLN/kWh."""
    if value is None or not math.isfinite(value):
        return None
    return value / 1000.0 if abs(value) > 20 else value


STORES: dict[str, "ThrottledStore"] = {}       # plik zapisu → obiekt, który go teraz używa


class ThrottledStore:
    """Store z opóźnionym zapisem, który NIE przesuwa terminu przy każdym wywołaniu.

    Store.async_delay_save() przy każdym wywołaniu kasuje poprzedni timer i ustawia
    nowy — przy wołaniu co kilka sekund dane nigdy nie trafiały na dysk.
    """

    def __init__(self, hass: HomeAssistant, version: int, key: str, delay: float = 60) -> None:
        self._store: Store = Store(hass, version, key)
        self._delay = delay
        self._pending = False
        self.version = version
        self._source: Callable[[], Any] | None = None      # skąd wziąć bieżące dane (kopia systemu)
        self._frozen = False                               # po przywróceniu kopii: stary obiekt nie może nadpisać pliku
        STORES[key] = self

    async def async_load(self) -> Any:
        return await self._store.async_load()

    def request_save(self, data_func: Callable[[], Any]) -> None:
        self._source = data_func
        if self._pending or self._frozen:
            return
        self._pending = True

        def _wrapped() -> Any:
            self._pending = False
            return data_func()

        self._store.async_delay_save(_wrapped, self._delay)

    async def async_current(self) -> Any:
        """Dane, które trafiłyby teraz na dysk (a bez zmian od startu: to, co na nim jest)."""
        return self._source() if self._source is not None else await self._store.async_load()

    async def async_replace(self, data: Any) -> None:
        """Zapisuje dane z kopii i blokuje dalsze zapisy tego obiektu; nowe dane wczyta następny start integracji."""
        self._frozen = True
        self._pending = False
        await self._store.async_save(data)

    async def async_save_now(self, data: Any) -> None:
        if self._frozen:
            return
        self._pending = False
        await self._store.async_save(data)


async def flush_stores() -> None:
    """Przy wyładowaniu EMS (każda zmiana ustawień): zapisuje od razu to, co czekało na zapis. Bez tego zmiana sprzed kilkunastu
    sekund ginęła, a spóźniony zapis starego obiektu nadpisywał plik już po ponownym starcie."""
    for key, store in list(STORES.items()):
        try:
            if store._pending and store._source is not None:  # noqa: SLF001
                await store.async_save_now(store._source())  # noqa: SLF001
            store._frozen = True  # noqa: SLF001
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS: nie udało się zapisać %s przy wyładowaniu: %s", key, err)


def entry_settings(entry) -> dict:
    """Ustawienia wpisu: options (po rekonfiguracji) zastępują data w całości."""
    return dict(entry.options) if getattr(entry, "options", None) else dict(entry.data)


async def backup_raw(hass: HomeAssistant, key: str, raw: Any) -> bool:
    """Kopia oryginału pliku zapisu sprzed naprawy: „.storage/<klucz>_backup” (jedna, nadpisywana). True, gdy zapisano."""
    if raw is None:
        return False
    try:
        await Store(hass, 1, f"{key}_backup").async_save({"saved": dt_util.now().isoformat(timespec="seconds"), "raw": raw})
        return True
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS: nie udało się zapisać kopii %s: %s", key, err)
        return False
