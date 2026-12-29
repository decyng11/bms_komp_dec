"""Strażnik liczników falownika: czy liczniki „dziś” zgadzają się z energią policzoną z chwilowej mocy.

W oknie ostatnich 3 godzin porównujemy przyrost licznika z całką mocy tego samego strumienia. Ostrzegamy, gdy licznik stoi albo mocno
się rozjeżdża. Niczego nie poprawiamy — to tylko sygnał, że encja licznika albo połączenie z falownikiem wymaga sprawdzenia.

Progi są celowo luźne (liczniki w pełnych kWh, różne momenty odczytu): liczy się dopiero duża różnica w kWh i procentach."""
from __future__ import annotations

from collections import deque
from datetime import datetime
from typing import Any

WINDOW_S = 3 * 3600
MIN_SPAN_S = 2 * 3600
SAMPLE_S = 300
MAX_GAP_S = 600           # dłuższa przerwa w odczytach = okno od nowa
BACK_KWH = 0.3            # licznik cofnął się bardziej (korekta, ręczna zmiana) = okno od nowa
MIN_KWH = 2.0             # mniejszej energii nie oceniamy
LOW_DIFF_KWH = 1.5
LOW_RATIO = 0.6
HIGH_DIFF_KWH = 2.0
HIGH_RATIO = 1.8
STALL_KWH = 0.05
WHOLE_KWH = 1.0            # licznik w pełnych kWh: różnica do 1 kWh to tylko zaokrąglenie
LAG_S = 600               # licznik odświeża się rzadziej niż moc, więc ostatnich minut nie porównujemy

# licznik: (czujnik mocy, kierunek, nazwa, licznik przeciwny, czy zgłaszać licznik WYŻSZY niż moc)
# „Wyższy” zgłaszamy tylko dla domu: PV bywa wyższe (mikrofalowniki na GEN), sieć — gdy fazy płyną w przeciwne strony.
COUNTERS: dict[str, tuple[str, int, str, str | None, bool]] = {
    "energy_pv_today": ("pv_power", 1, "PV", None, False),
    "energy_load_today": ("load_power", 1, "Zużycie domu", None, True),
    "energy_grid_import_today": ("grid_power", 1, "Pobór z sieci", "energy_grid_export_today", False),
    "energy_grid_export_today": ("grid_power", -1, "Oddanie do sieci", "energy_grid_import_today", False),
    "energy_battery_charge_today": ("battery_power", 1, "Ładowanie baterii", "energy_battery_discharge_today", False),
    "energy_battery_discharge_today": ("battery_power", -1, "Rozładowanie baterii", "energy_battery_charge_today", False),
}


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


class _Track:
    __slots__ = ("samples", "last", "energy")

    def __init__(self) -> None:
        self.samples: deque[tuple[float, float, float]] = deque()      # (czas, stan licznika, energia z mocy narastająco)
        self.last: tuple[float, float, float] | None = None
        self.energy = 0.0


class CounterWatch:
    def __init__(self) -> None:
        self._tracks: dict[str, _Track] = {}
        self._day = ""
        self._said: set[str] = set()

    def add(self, now: datetime, data: dict[str, Any], charge_sign: float) -> None:
        """Jeden odczyt danych koordynatora; charge_sign = znak mocy baterii przy ładowaniu."""
        day, ts = now.date().isoformat(), now.timestamp()
        if day != self._day:
            self._day, self._tracks, self._said = day, {}, set()
        stale = data.get("stale_sources") or ()
        for key, (power_key, direction, *_rest) in COUNTERS.items():
            counter, power = _num(data.get(key)), _num(data.get(power_key))
            if counter is None or power is None or power_key in stale:
                self._tracks.pop(key, None)
                continue
            if power_key == "battery_power" and charge_sign < 0:
                power = -power
            track = self._tracks.get(key)
            if track is not None and (ts - track.last[0] > MAX_GAP_S or ts < track.last[0] or counter < track.last[1] - BACK_KWH):
                track = None
            if track is None:
                track = self._tracks[key] = _Track()
            else:
                track.energy += max(0.0, direction * power) * (ts - track.last[0]) / 3_600_000.0
            track.last = (ts, counter, track.energy)
            if not track.samples or ts - track.samples[-1][0] >= SAMPLE_S:
                track.samples.append(track.last)
            while len(track.samples) > 1 and track.samples[1][0] <= ts - WINDOW_S:
                track.samples.popleft()

    def _delta(self, key: str) -> tuple[float, float, float] | None:
        """(czas okna w s, przyrost licznika, energia z mocy) albo None, gdy brak danych."""
        track = self._tracks.get(key)
        if track is None or not track.samples or track.last is None:
            return None
        first = track.samples[0]
        return track.last[0] - first[0], track.last[1] - first[1], track.last[2] - first[2]

    def _settled(self, key: str) -> float:
        """Energia z mocy bez ostatnich 10 minut, których licznik mógł jeszcze nie pokazać."""
        track = self._tracks[key]
        old = [s for s in track.samples if s[0] <= track.last[0] - LAG_S]
        return (old[-1][2] if old else track.samples[0][2]) - track.samples[0][2]

    def _whole(self, key: str) -> bool:
        track = self._tracks[key]
        return all(abs(s[1] - round(s[1])) < 1e-6 for s in (*track.samples, track.last))

    def problems(self) -> list[dict[str, Any]]:
        out = []
        for key, (_power, _direction, label, opposite, check_high) in COUNTERS.items():
            d = self._delta(key)
            if d is None or d[0] < MIN_SPAN_S:
                continue
            span, counter, power = d
            sure, slack = self._settled(key), WHOLE_KWH if self._whole(key) else 0.0
            low = sure >= MIN_KWH and sure - counter >= LOW_DIFF_KWH + slack and counter < LOW_RATIO * sure
            high = check_high and counter >= MIN_KWH and counter - power >= HIGH_DIFF_KWH + slack and counter > HIGH_RATIO * power
            if not (low or high):
                continue
            other = self._delta(opposite) if opposite else None
            if low and other and other[1] >= LOW_RATIO * power and other[2] < 0.5 * other[1]:
                continue        # rośnie licznik przeciwny, choć moc w tamtą stronę nie płynie: odwrócony znak mocy, nie licznik
            out.append({"key": key, "label": label, "kind": "stall" if low and counter <= STALL_KWH else "diff",
                        "counter_kwh": round(max(0.0, counter), 1), "power_kwh": round(power, 1), "hours": round(span / 3600.0, 1)})
        return out

    def fresh(self) -> list[dict[str, Any]]:
        """Problemy jeszcze dziś niezgłoszone (każdy licznik raz na dobę)."""
        new = [p for p in self.problems() if p["key"] not in self._said]
        self._said.update(p["key"] for p in new)
        return new


def title(p: dict[str, Any]) -> str:
    return f"Licznik „{p['label']} dziś” " + ("stoi" if p["kind"] == "stall" else "się nie zgadza")


def detail(p: dict[str, Any]) -> str:
    kwh = lambda v: f"{v:.1f}".replace(".", ",")                 # noqa: E731
    hours = f"{p['hours']:g}".replace(".", ",")
    return (f"Przez ostatnie {hours} h z mocy wychodzi {kwh(p['power_kwh'])} kWh, "
            + ("a licznik nie drgnął." if p["kind"] == "stall" else f"a licznik pokazuje {kwh(p['counter_kwh'])} kWh."))


FIX = "Sprawdź encję tego licznika (Ustawienia → Encje) i połączenie z falownikiem. EMS niczego tu nie poprawia sam."
