"""Magazyn godzin do rachunku: {"RRRR-MM-DDTHH": [import kWh, eksport kWh, cena zakupu, cena sprzedaży]}, do ~27 miesięcy.

Historia godzinowa EMS (insights) trzyma tylko 62 doby, a okres rozliczeniowy bywa dłuższy (2, 6, 12 miesięcy) i potrzebuje
depozytu z poprzednich okresów. Dlatego ukończone godziny są kopiowane tutaj, osobno i zwięźle."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Any

from .helpers import ThrottledStore, backup_raw, is_num

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_billhours"
STORAGE_VERSION = 1
KEEP_DAYS = 830


class BillHours:
    def __init__(self, hass) -> None:
        self._hass = hass
        self.hours: dict[str, list[float]] = {}
        self._store = ThrottledStore(hass, STORAGE_VERSION, STORAGE_KEY, delay=600)
        self.integrity = None

    async def async_load(self) -> None:
        raw = await self._store.async_load()
        src = raw.get("hours") if isinstance(raw, dict) else None
        bad = 0 if raw is None or isinstance(src, dict) else 1
        for k, v in (src.items() if isinstance(src, dict) else ()):
            try:
                row = [float(x) for x in v[:4]] if isinstance(v, list) else []
            except (TypeError, ValueError, OverflowError):
                row = []
            if len(row) == 4 and all(is_num(x) for x in row) and row[0] >= 0 and row[1] >= 0:
                self.hours[str(k)] = row
            else:
                bad += 1
        if bad:
            # następny zapis zawiera tylko dobre wpisy — oryginał zostaje w kopii
            await backup_raw(self._hass, STORAGE_KEY, raw)
            _LOGGER.warning("EMS: godziny rachunku — pominięto %d uszkodzonych wpisów (kopia: .storage/%s_backup)", bad, STORAGE_KEY)

    def save(self) -> None:
        self._store.request_save(lambda: {"hours": self.hours})

    def sync(self, src: dict[str, Any], now: datetime) -> int:
        """Kopiuje ukończone godziny (przed bieżącą) z historii godzinowej EMS. Zwraca liczbę zmienionych wpisów."""
        from .insights import IMP, EXP, hour_prices
        cur = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()[:13]
        n = 0
        for k, b in list(src.items()):
            if not isinstance(b, list) or len(b) < 11 or k >= cur:
                continue
            try:
                imp, exp = float(b[IMP]), float(b[EXP])
                buy, sell = hour_prices(b)
            except (TypeError, ValueError, ZeroDivisionError):
                continue
            row = [round(imp, 4), round(exp, 4), round(buy, 4) if buy is not None else 0.0, round(sell, 4) if sell is not None else 0.0]
            if not all(math.isfinite(x) for x in row):
                continue
            if self.hours.get(k) != row:
                self.hours[k] = row
                n += 1
        cut = (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
        for k in [k for k in self.hours if k[:10] < cut]:
            del self.hours[k]
        if n:
            self.save()
        return n

    def merge_backfill(self, imp: dict[str, float], exp: dict[str, float], sell: float, now: datetime) -> int:
        """Dopisuje godziny z rejestratora HA (zmiana liczników). Godziny już zapisane przez EMS NIE są nadpisywane.
        Cena zakupu = 0 (rachunek liczy ze stawek przedziałów), cena sprzedaży = stała wartość szacunkowa."""
        cur = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()[:13]
        cut = (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
        n = 0
        for k in sorted(set(imp) | set(exp)):
            if k >= cur or k[:10] < cut or k in self.hours:
                continue
            i, e = float(imp.get(k) or 0.0), float(exp.get(k) or 0.0)
            if not (math.isfinite(i) and math.isfinite(e)) or i < 0 or e < 0 or i > 200 or e > 200:
                continue
            self.hours[k] = [round(i, 4), round(e, 4), 0.0, round(float(sell), 4)]
            n += 1
        if n:
            self.save()
        return n
