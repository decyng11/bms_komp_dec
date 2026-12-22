"""Monitor napięć i temperatur: sieć (każda faza), bateria, stringi PV, temperatury baterii i falownika.

Dla każdego kanału zapisujemy w rt.state["vtwatch"]:
  days[iso][klucz] = [min, max, suma, liczba próbek]   (45 dób)
  now[klucz]       = ostatni odczyt
Wartości spoza zakresu sensownego dla kanału (zanik sieci, brak odczytu, nocne 0 V stringa) pomijamy.
Karta w „Zysk i log” pokazuje: teraz, dziś (min–max), 7 dni (min–max) i największe wartości z całej historii.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .helpers import is_num

KEEP_DAYS = 45

# klucz, etykieta, jednostka, zakres sensowny (lo, hi); dolna granica odcina zero w nocy / przy zaniku
CHANNELS: list[tuple[str, str, str, tuple[float, float]]] = [
    ("grid_l1", "Sieć L1", "V", (100.0, 300.0)),
    ("grid_l2", "Sieć L2", "V", (100.0, 300.0)),
    ("grid_l3", "Sieć L3", "V", (100.0, 300.0)),
    ("batt_v", "Bateria", "V", (5.0, 1000.0)),
    ("pv1_v", "String PV1", "V", (30.0, 1100.0)),
    ("pv2_v", "String PV2", "V", (30.0, 1100.0)),
    ("batt_t", "Temperatura baterii", "°C", (-40.0, 120.0)),
]
TEMP_RANGE = (-40.0, 150.0)

_TOKENS = {"dc": "DC", "ac": "AC", "radiator": "radiator", "heatsink": "radiator", "igbt": "IGBT", "inverter": "falownik",
           "transformer": "transformator", "ambient": "otoczenie", "boost": "boost", "bus": "szyna"}


def temp_label(entity_id: str, prefix: str) -> tuple[str, str]:
    """(klucz kanału, etykieta) dla encji temperatury falownika, np. sensor.inverter_dc_temperature → ('t_dc', 'Falownik: DC')."""
    tail = entity_id.split(".", 1)[-1]
    if prefix and tail.startswith(prefix + "_"):
        tail = tail[len(prefix) + 1:]
    base = tail.replace("_temperature", "").replace("temperature_", "").replace("_temp", "").strip("_") or tail
    words = [_TOKENS.get(w, w) for w in base.split("_") if w]
    return "t_" + (base or "x"), "Falownik: " + (" ".join(words) or "temperatura")


def _valid(key: str, v: Any, extra: dict[str, tuple[float, float]]) -> float | None:
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v != v:
        return None
    rng = extra.get(key) or next((c[3] for c in CHANNELS if c[0] == key), TEMP_RANGE)
    return float(v) if rng[0] <= float(v) <= rng[1] else None


def clean_state(st: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: zostają tylko pola o dobrych typach."""
    if not isinstance(st, dict):
        return {}
    out: dict[str, Any] = {}
    if isinstance(st.get("days"), dict):
        out["days"] = {k: {c: r for c, r in d.items() if isinstance(r, list) and len(r) == 4 and all(is_num(x) for x in r)}
                       for k, d in st["days"].items() if isinstance(k, str) and isinstance(d, dict)}
    if isinstance(st.get("now"), dict):
        out["now"] = {k: v for k, v in st["now"].items() if is_num(v)}
    return out


def sample(st: dict, iso: str, readings: dict[str, float | None], extra: dict[str, tuple[float, float]] | None = None) -> None:
    """Dopisuje odczyty do statystyk doby i do 'now'."""
    extra = extra or {}
    days = st.setdefault("days", {})
    d = days.setdefault(iso, {})
    now = st.setdefault("now", {})
    for key, raw in readings.items():
        v = _valid(key, raw, extra)
        if v is None:
            now.pop(key, None)
            continue
        now[key] = round(v, 1)
        r = d.get(key)
        if r is None:
            d[key] = [round(v, 1), round(v, 1), round(v, 1), 1]
        else:
            r[0], r[1] = round(min(r[0], v), 1), round(max(r[1], v), 1)
            r[2] = round(r[2] + v, 1)
            r[3] += 1
    if len(days) > KEEP_DAYS:
        for k in sorted(days)[: len(days) - KEEP_DAYS]:
            days.pop(k, None)


def view(st: dict, today: date, labels: dict[str, tuple[str, str]] | None = None) -> dict[str, Any]:
    """Wiersze do karty: teraz, dziś, 7 dni, rekord (max) z całej zapisanej historii."""
    days = st.get("days") or {}
    now = st.get("now") or {}
    labels = labels or {}
    keys = [(c[0], c[1], c[2]) for c in CHANNELS] + [(k, v[0], v[1]) for k, v in labels.items()]
    rows = []
    for key, label, unit in keys:
        t = (days.get(today.isoformat()) or {}).get(key)
        wk = [r for r in ((days.get((today - timedelta(days=i)).isoformat()) or {}).get(key) for i in range(7)) if r]
        allr = [r for d in days.values() for r in [d.get(key)] if r]
        if not (t or wk or key in now):
            continue
        rows.append({"key": key, "label": label, "unit": unit, "now": now.get(key),
                     "today": None if not t else [t[0], t[1]],
                     "week": None if not wk else [min(r[0] for r in wk), max(r[1] for r in wk)],
                     "record": None if not allr else max(r[1] for r in allr),
                     "avg_today": None if not t or not t[3] else round(t[2] / t[3], 1)})
    return {"rows": rows}
