"""Przerwy w źródłach danych z falownika: trzymanie ostatniej wartości mocy przez chwilę oraz dziennik przerw.

Dotąd niedostępna encja mocy dawała w EMS 0 W (a więc zaniżone sumy, całki i statystyki). Teraz krótka przerwa jest wypełniana
ostatnią dobrą wartością, a po dłuższej sensor pokazuje „unknown” zamiast zera. Każda przerwa trafia do dziennika decyzji."""
from __future__ import annotations

from datetime import datetime
from typing import Any

HOLD_S = 120.0             # tyle czasu trzymamy ostatnią dobrą wartość mocy
MIN_REPORT_S = 20.0        # krótsze przerwy (jeden pominięty odczyt) nie trafiają do dziennika
ONGOING_REPORT_S = 300.0   # przerwa trwająca dłużej jest zgłaszana od razu, nie dopiero po powrocie
MAX_EVENTS = 40


def _fmt(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec} s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m} min {s:02d} s"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min"


class SourceWatch:
    def __init__(self) -> None:
        self._last: dict[str, tuple[float, float]] = {}        # klucz → (ostatnia dobra wartość, czas)
        self._down: dict[str, dict[str, Any]] = {}             # klucz → {"since", "told"}
        self.events: list[str] = []

    def hold(self, key: str, value: float, ok: bool, ts: float) -> tuple[float, bool]:
        """(wartość do pokazania, czy jest nieaktualna). ok=False: źródło milczy."""
        if ok:
            self._last[key] = (value, ts)
            return value, False
        last = self._last.get(key)
        if last is not None and ts - last[1] <= HOLD_S:
            return last[0], False
        return value, True

    def track(self, key: str, available: bool, ts: float, label: str | None = None) -> None:
        """Notuje początek i koniec przerwy w źródle; zdarzenie dopiero po powrocie albo gdy przerwa trwa już długo."""
        name = label or key
        d = self._down.get(key)
        if available:
            if d is not None:
                dur = ts - d["since"]
                if dur >= MIN_REPORT_S and not d["told"]:
                    self._add(f"{name}: źródło było niedostępne {_fmt(dur)} ({_hm(d['since'])}–{_hm(ts)}), liczniki i moce w tym czasie mogły być zaniżone")
                elif d["told"]:
                    self._add(f"{name}: źródło wróciło po {_fmt(dur)} (od {_hm(d['since'])})")
                self._down.pop(key, None)
            return
        if d is None:
            self._down[key] = {"since": ts, "told": False}
        elif not d["told"] and ts - d["since"] >= ONGOING_REPORT_S:
            d["told"] = True
            self._add(f"{name}: źródło niedostępne już {_fmt(ts - d['since'])} (od {_hm(d['since'])}) — sprawdź połączenie z falownikiem")

    def _add(self, msg: str) -> None:
        self.events.append(msg)
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def drain_events(self) -> list[str]:
        ev, self.events = self.events, []
        return ev


def _hm(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")
