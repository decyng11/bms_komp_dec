"""Ochrona dziennych liczników energii („dziś”) przed zerowaniem w ciągu doby.

Liczniki PV, zużycia, sieci i baterii EMS czyta z encji falownika. Po zerwaniu połączenia (restart integracji, utrata Modbus/Wi-Fi,
restart falownika) taki licznik potrafi zacząć liczyć od zera w środku dnia. Panel pokazywał wtedy np. „PV dziś 1,3 kWh” przy
pełnym słońcu. Tutaj spadek licznika traktujemy jak reset źródła: wartość sprzed spadku zostaje doliczona, a „dziś” rośnie dalej.

Wyjątki: chwilowy błąd (odczyt wraca do poprzedniej wartości w ciągu kilku minut albo szybciej, niż licznik mógłby urosnąć) jest cofany, a zerowanie o północy
(również opóźnione względem naszej północy) nie jest uznawane za reset w ciągu doby."""
from __future__ import annotations

from datetime import datetime
from typing import Any

DROP_KWH = 0.3             # mniejszy spadek to rozdzielczość/zaokrąglenie licznika, nie reset
GLITCH_S = 600.0           # w tym czasie powrót odczytu do poprzedniej wartości = chwilowy błąd, korekta znika
RECOVER_TOL = 0.05
MAX_KW = 20.0              # szybciej niż tak licznik dobowy nie urośnie: powrót do starej wartości po dłuższym czasie = błąd odczytu
MIDNIGHT_GRACE_MIN = 15    # tuż po północy licznik bywa jeszcze wczorajszy; spadek wczorajszego stanu to nie reset


class CounterGuard:
    def __init__(self) -> None:
        self.state: dict[str, dict[str, Any]] = {}
        self.events: list[str] = []
        self.dirty = False

    # --------------------------------------------------------------- zapis
    def export(self) -> dict[str, dict[str, Any]]:
        return {k: dict(v) for k, v in self.state.items()}

    def restore(self, data: Any) -> None:
        self.state = {}
        if not isinstance(data, dict):
            return
        for k, v in data.items():
            if not isinstance(k, str) or not isinstance(v, dict):
                continue
            try:
                self.state[k] = {"day": str(v["day"]), "last": float(v["last"]), "base": float(v.get("base") or 0.0),
                                 "prev_base": float(v.get("prev_base") or 0.0), "pre_raw": float(v.get("pre_raw") or 0.0),
                                 "drop_ts": float(v.get("drop_ts") or 0.0), "drop_raw": float(v.get("drop_raw") or 0.0), "stale": v.get("stale"), "resets": int(v.get("resets") or 0)}
            except (KeyError, TypeError, ValueError):
                continue

    def resets_today(self, key: str, day: str) -> int:
        st = self.state.get(key)
        return int(st["resets"]) if st and st["day"] == day else 0

    # ------------------------------------------------------------ aktualizacja
    def update(self, key: str, raw: float | None, now: datetime) -> float | None:
        """Zwraca skorygowaną wartość „dziś” (raw + doliczone wartości sprzed resetów) albo None, gdy źródło niedostępne."""
        if raw is None:
            return None
        if raw < 0:
            return raw
        day = now.date().isoformat()
        ts = now.timestamp()
        st = self.state.get(key)
        if st is None or st["day"] != day:
            # nowa doba: stan z wczoraj zostaje tylko jako „stale” (licznik może jeszcze nie być wyzerowany przez falownik)
            stale = None
            if st is not None and st["day"] != day:
                stale = round(st["last"], 3)
            self.state[key] = {"day": day, "last": raw, "base": 0.0, "prev_base": 0.0, "pre_raw": 0.0, "drop_ts": 0.0, "drop_raw": 0.0,
                               "stale": stale, "resets": 0}
            self.dirty = True
            return raw
        last = st["last"]
        if st.get("stale") is not None:
            if abs(raw - st["stale"]) < RECOVER_TOL:
                return raw                                     # nadal wczorajszy stan licznika: nic nie liczymy
            if raw < st["stale"] - DROP_KWH:
                st.update(last=raw, stale=None)                # falownik wyzerował licznik na nową dobę, nie reset w ciągu dnia
                self.dirty = True
                return raw
            st["stale"] = None
        if raw < last - DROP_KWH:
            st["prev_base"] = st["base"]
            st["pre_raw"] = last
            st["drop_ts"] = ts
            st["drop_raw"] = raw
            st["base"] = round(st["base"] + last, 3)
            st["resets"] = int(st["resets"]) + 1
            self.events.append(f"{key}: licznik spadł z {last:.1f} do {raw:.1f} kWh (utrata połączenia lub restart źródła) — "
                               f"doliczam {last:.1f} kWh, „dziś” rośnie dalej")
            self.dirty = True
        elif st["base"] != st["prev_base"] and st["drop_ts"] and raw >= st["pre_raw"] - RECOVER_TOL and (
                ts - st["drop_ts"] <= GLITCH_S or (raw - st["drop_raw"]) / max(ts - st["drop_ts"], 1.0) * 3600.0 > MAX_KW):
            st["base"] = st["prev_base"]                       # odczyt wrócił: to był chwilowy błąd, nie reset
            st["drop_ts"] = 0.0
            st["resets"] = max(0, int(st["resets"]) - 1)
            self.events.append(f"{key}: odczyt wrócił do {raw:.1f} kWh — to był chwilowy błąd, korekta cofnięta")
            self.dirty = True
        if st["last"] != raw:
            st["last"] = raw
            self.dirty = True
        return round(raw + st["base"], 3)

    def drain_events(self) -> list[str]:
        ev, self.events = self.events, []
        return ev
