"""Ochrona dziennych liczników energii („dziś”) przed zerowaniem w ciągu doby.

Liczniki PV, zużycia, sieci i baterii EMS czyta z encji falownika. Po zerwaniu połączenia (restart integracji, utrata Modbus/Wi-Fi,
restart falownika) taki licznik potrafi zacząć liczyć od zera w środku dnia. Panel pokazywał wtedy np. „PV dziś 1,3 kWh” przy
pełnym słońcu. Tutaj spadek licznika traktujemy jak reset źródła: wartość sprzed spadku zostaje doliczona, a „dziś” rośnie dalej.

Północ: licznik falownika często zeruje się później niż zegar Home Assistanta (spóźniony zegar falownika). Dopóki się nie wyzeruje,
pokazuje wczorajszy stan plus to, co przybyło po północy — „dziś” to wtedy tylko ten przyrost (odejmujemy stan z końca wczoraj, „offset”).
Zerowanie licznika w tym czasie nie jest reset w ciągu doby: to, co przybyło od północy, zostaje.

Chwilowy błąd (odczyt wraca do poprzedniej wartości w ciągu kilku minut albo szybciej, niż licznik mógłby urosnąć) jest cofany."""
from __future__ import annotations

from datetime import datetime
from typing import Any

DROP_KWH = 0.3             # mniejszy spadek to rozdzielczość/zaokrąglenie licznika, nie reset
GLITCH_S = 600.0           # w tym czasie powrót odczytu do poprzedniej wartości = chwilowy błąd, korekta znika
RECOVER_TOL = 0.05
MAX_KW = 20.0              # szybciej niż tak licznik dobowy nie urośnie: powrót do starej wartości po dłuższym czasie = błąd odczytu
MIDNIGHT_GRACE_MIN = 15    # zerowanie później niż tyle po północy → podpowiedź o godzinie w falowniku
CARRY_S = 1800.0           # ostatni odczyt z wczoraj nie starszy: wzrost po północy to ciąg dalszy wczorajszego licznika
STEP_S = 600.0             # falownik odświeża licznik co 30–300 s, a EMS czyta go co kilka sekund: jeden skok może obejmować kilka minut
CARRY_UNTIL_H = 6          # po przerwie dłuższej niż CARRY_S niezmieniony licznik uznajemy za wczorajszy tylko przed tą godziną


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
                self.state[k] = {"day": str(v["day"]), "last": float(v["last"]), "resets": int(v.get("resets") or 0),
                                 **{f: float(v.get(f) or 0.0) for f in ("base", "offset", "prev_base", "prev_offset", "pre_raw",
                                                                        "drop_ts", "drop_raw", "ts")}}
            except (KeyError, TypeError, ValueError):
                continue

    def resets_today(self, key: str, day: str) -> int:
        st = self.state.get(key)
        return int(st["resets"]) if st and st["day"] == day else 0

    # ------------------------------------------------------------ aktualizacja
    @staticmethod
    def _carried(prev: dict[str, Any], raw: float, now: datetime) -> float:
        """Ile z odczytu to jeszcze wczorajszy stan licznika (0 = falownik już wyzerował albo nie da się tego stwierdzić)."""
        last, grown = prev["last"], raw - prev["last"]
        gap = now.timestamp() - prev["ts"]
        recent = bool(prev["ts"]) and 0.0 < gap <= CARRY_S
        if abs(grown) < RECOVER_TOL:
            # po dłuższej przerwie w ciągu dnia taki sam odczyt to przypadek (liczniki w całych kWh), a nie wczorajszy stan
            return raw if recent or now.hour < CARRY_UNTIL_H else 0.0
        if recent and 0.0 < grown <= MAX_KW * max(gap, STEP_S) / 3600.0 + RECOVER_TOL:
            return last
        return 0.0

    def update(self, key: str, raw: float | None, now: datetime) -> float | None:
        """Zwraca wartość „dziś” (raw bez wczorajszej części + doliczone wartości sprzed resetów) albo None, gdy źródło niedostępne."""
        if raw is None:
            return None
        if raw < 0:
            return raw
        day = now.date().isoformat()
        ts = now.timestamp()
        st = self.state.get(key)
        if st is None or st["day"] != day:
            offset = self._carried(st, raw, now) if st is not None else 0.0
            self.state[key] = {"day": day, "last": raw, "base": 0.0, "offset": offset, "prev_base": 0.0, "prev_offset": 0.0,
                               "pre_raw": 0.0, "drop_ts": 0.0, "drop_raw": 0.0, "ts": ts, "resets": 0}
            self.dirty = True
            return round(max(0.0, raw - offset), 3)
        last = st["last"]
        offset = st["offset"]
        # przy małym liczniku z wczoraj zerowanie to spadek o mniej niż DROP_KWH — wtedy wystarczy spadek poniżej połowy
        if raw < last - DROP_KWH or (offset > 0 and raw < offset / 2.0):
            st.update(prev_base=st["base"], prev_offset=offset, pre_raw=last, drop_ts=ts, drop_raw=raw)
            if offset > 0:                                     # opóźnione zerowanie po północy: zostaje to, co przybyło od północy
                st["base"] = round(st["base"] + max(0.0, last - offset), 3)
                st["offset"] = 0.0
                if now.hour * 60 + now.minute > MIDNIGHT_GRACE_MIN:
                    self.events.append(f"{key}: falownik wyzerował licznik dobowy dopiero o {now:%H:%M} — sprawdź godzinę w falowniku")
            else:
                st["base"] = round(st["base"] + last, 3)
                st["resets"] = int(st["resets"]) + 1
                self.events.append(f"{key}: licznik spadł z {last:.1f} do {raw:.1f} kWh (utrata połączenia lub restart źródła) — "
                                   f"doliczam {last:.1f} kWh, „dziś” rośnie dalej")
            self.dirty = True
        elif st["drop_ts"] and raw >= st["pre_raw"] - RECOVER_TOL and (
                ts - st["drop_ts"] <= GLITCH_S or (raw - st["drop_raw"]) / max(ts - st["drop_ts"], 1.0) * 3600.0 > MAX_KW):
            st["base"], st["offset"] = st["prev_base"], st["prev_offset"]     # odczyt wrócił: to był chwilowy błąd, nie reset
            st["drop_ts"] = 0.0
            if not st["prev_offset"]:
                st["resets"] = max(0, int(st["resets"]) - 1)
            self.events.append(f"{key}: odczyt wrócił do {raw:.1f} kWh — to był chwilowy błąd, korekta cofnięta")
            self.dirty = True
        if st["last"] != raw:
            st["last"] = raw
            self.dirty = True
        st["ts"] = ts                                          # sam czas odczytu nie wymaga zapisu na dysk
        return round(max(0.0, raw + st["base"] - st["offset"]), 3)

    def drain_events(self) -> list[str]:
        ev, self.events = self.events, []
        return ev
