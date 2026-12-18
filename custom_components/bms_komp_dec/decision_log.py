"""Dziennik decyzji EMS — co, kiedy i dlaczego system zrobił (funkcja 4)."""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import store_guard as SG
from .helpers import ThrottledStore

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_decision_log"
MAX_ENTRIES = 300

# kind: schedule | guard | price | profit | reserve | command | verify | auto | system
LEVELS = ("info", "ok", "warn", "error")


class DecisionLog:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = ThrottledStore(hass, 1, STORAGE_KEY, delay=30)
        self.entries: deque[dict[str, Any]] = deque(maxlen=MAX_ENTRIES)
        self.integrity = SG.Integrity(STORAGE_KEY, "dziennik decyzji")
        self._listeners: list[Callable[[], None]] = []
        self.on_entry: Callable[[dict[str, Any]], None] | None = None    # każdy nowy wpis (np. licznik „co EMS zrobił”)

    async def async_load(self) -> None:
        try:
            data = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS log: błąd wczytywania: %s", err)
            return
        if data is None:
            return
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            self.integrity.note("plik ma niepoprawny kształt — pominięto", data)
            return
        bad = 0
        for item in data["entries"][-MAX_ENTRIES:]:
            # ts i msg są czytane jako napisy (parse_datetime, wyszukiwanie w tekście) — inny typ psułby listę w karcie
            if isinstance(item, dict) and isinstance(item.get("ts"), str) and isinstance(item.get("msg"), str):
                self.entries.append(item)
            else:
                bad += 1
        if bad:
            self.integrity.note(f"pominięto {bad} uszkodzonych wpisów", data)

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)

        def _remove() -> None:
            if cb in self._listeners:
                self._listeners.remove(cb)

        return _remove

    def add(self, kind: str, msg: str, level: str = "info", **extra: Any) -> None:
        if level not in LEVELS:
            level = "info"
        entry: dict[str, Any] = {
            "ts": dt_util.now().isoformat(timespec="seconds"),
            "kind": kind,
            "level": level,
            "msg": msg,
        }
        if extra:
            entry["extra"] = {k: v for k, v in extra.items() if v is not None}
        self.entries.append(entry)
        log = {"warn": _LOGGER.warning, "error": _LOGGER.error}.get(level, _LOGGER.info)
        log("EMS [%s] %s", kind, msg)
        self._store.request_save(lambda: {"entries": list(self.entries)})
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                pass
        if self.on_entry is not None:
            try:
                self.on_entry(entry)
            except Exception:  # noqa: BLE001
                pass

    def clear(self, levels: tuple[str, ...] | None = None) -> int:
        """Usuwa wpisy dziennika: wszystkie albo tylko o podanych poziomach (np. warn/error). Zwraca liczbę usuniętych."""
        keep = [e for e in self.entries if levels is not None and e.get("level") not in levels]
        n = len(self.entries) - len(keep)
        if n:
            self.entries.clear()
            self.entries.extend(keep)
            self._store.request_save(lambda: {"entries": list(self.entries)})
            for cb in list(self._listeners):
                try:
                    cb()
                except Exception:  # noqa: BLE001
                    pass
        return n

    def last(self, n: int = 60) -> list[dict[str, Any]]:
        items = list(self.entries)[-n:]
        items.reverse()  # najnowsze pierwsze
        return items

    @property
    def latest_text(self) -> str:
        if not self.entries:
            return "brak wpisów"
        e = self.entries[-1]
        return str(e["msg"])[:250]

    def last_ts(self) -> datetime | None:
        if not self.entries:
            return None
        return dt_util.parse_datetime(str(self.entries[-1]["ts"]))
