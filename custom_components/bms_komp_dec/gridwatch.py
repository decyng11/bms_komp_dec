"""Monitor napięcia sieci (przepięcia) i produkcji PV względem prognozy.

Napięcie: falownik musi się odłączyć powyżej ok. 253 V (norma), więc w słoneczne dni w gęstej zabudowie produkcja bywa ucinana.
Zapisujemy średnią 10-minutową, dobowe maksimum oraz minuty ≥ 250 V i ≥ 253 V (30 dób historii), żeby było widać, czy to się dzieje.

PV: jeśli przez kilka kolejnych dni produkcja jest wyraźnie niższa od prognozy (śnieg, zabrudzenie, zacienienie, awaria stringu),
dostajesz ostrzeżenie. Prognoza jest już po korekcie z historii, więc stała różnica to nie pogoda.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .helpers import is_num

WARN_V = 250.0             # ostrzeżenie: średnia 10-min od tej wartości
LIMIT_V = 253.0            # próg odłączenia falownika (norma)
AVG_S = 600.0              # okno średniej
MAX_STEP_S = 120.0         # jedna próbka nie liczy się za dłużej niż tyle (przerwy w ticku)
KEEP_DAYS = 30
V_MIN, V_MAX = 50.0, 300.0 # poza zakresem to zanik sieci albo błąd odczytu

PV_DAYS = 3                # tyle kolejnych dób poniżej progu
PV_RATIO = 0.6             # wykonanie / prognoza poniżej tej wartości
PV_MIN_FC_KWH = 2.5        # dni z mniejszą prognozą są za mało pewne


_DAY = {"max10": 0.0, "max": 0.0, "min": 999.0, "m250": 0.0, "m253": 0.0}


def clean_state(st: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: zostają tylko pola o dobrych typach."""
    if not isinstance(st, dict):
        return {}
    out: dict[str, Any] = {"last_ts": st["last_ts"]} if is_num(st.get("last_ts")) else {}
    if isinstance(st.get("buf"), list):
        out["buf"] = [p for p in st["buf"] if isinstance(p, list) and len(p) == 2 and all(is_num(x) for x in p)]
    if isinstance(st.get("days"), dict):
        out["days"] = {k: {**_DAY, **{f: v for f, v in d.items() if is_num(v)}}
                       for k, d in st["days"].items() if isinstance(k, str) and isinstance(d, dict)}
    return out


def sample(st: dict, now_ts: float, volts: list[float | None]) -> dict[str, Any] | None:
    """Dopisuje próbkę (maksimum z faz) i zwraca {'avg10', 'v', 'day'} albo None, gdy brak sensownego odczytu."""
    vs = [float(v) for v in volts if isinstance(v, (int, float)) and V_MIN <= float(v) <= V_MAX]
    last = st.get("last_ts")
    st["last_ts"] = now_ts
    if not vs:
        return None
    v = max(vs)
    buf = [p for p in st.get("buf", []) if now_ts - p[0] <= AVG_S]
    buf.append([now_ts, v])
    st["buf"] = buf
    avg = sum(p[1] for p in buf) / len(buf)
    dt = 0.0 if last is None else max(0.0, min(MAX_STEP_S, now_ts - float(last)))
    return {"v": v, "avg10": avg, "dt": dt}


def record(st: dict, day: str, smp: dict[str, Any]) -> dict[str, Any]:
    """Aktualizuje statystyki doby i przycina historię."""
    days = st.setdefault("days", {})
    d = days.setdefault(day, dict(_DAY))
    d["max"] = round(max(d["max"], smp["v"]), 1)
    d["min"] = round(min(d["min"], smp["v"]), 1)
    d["max10"] = round(max(d["max10"], smp["avg10"]) if len(st.get("buf", [])) >= 5 else d["max10"], 1)
    mins = smp["dt"] / 60.0
    if smp["avg10"] >= WARN_V:
        d["m250"] = round(d["m250"] + mins, 2)
    if smp["avg10"] >= LIMIT_V:
        d["m253"] = round(d["m253"] + mins, 2)
    if len(days) > KEEP_DAYS:
        for k in sorted(days)[: len(days) - KEEP_DAYS]:
            days.pop(k, None)
    return d


def pv_shortfall(pairs: list[tuple[str, float, float]], today: date) -> dict[str, Any] | None:
    """Ostatnie PV_DAYS pełnych dób z rzędu, w których wykonanie < PV_RATIO × prognoza (przy prognozie ≥ PV_MIN_FC_KWH).

    pairs: (data ISO, prognoza kWh, wykonanie kWh). None, gdy nie ma takiej serii."""
    by = {d: (f, a) for d, f, a in pairs if isinstance(f, (int, float)) and isinstance(a, (int, float))}
    rows = []
    for i in range(1, PV_DAYS + 1):
        k = (today - timedelta(days=i)).isoformat()
        if k not in by:
            return None
        f, a = by[k]
        if f < PV_MIN_FC_KWH or a >= PV_RATIO * f:
            return None
        rows.append({"date": k, "forecast": round(f, 1), "actual": round(a, 1), "ratio": round(a / f, 2)})
    return {"days": rows, "ratio": round(sum(r["actual"] for r in rows) / max(0.1, sum(r["forecast"] for r in rows)), 2)}


def view(st: dict, today: date, days: int = 14) -> dict[str, Any]:
    """Widok do panelu: ostatnie doby (od najnowszej) i podsumowanie."""
    hist = st.get("days") or {}
    rows = []
    for i in range(days):
        k = (today - timedelta(days=i)).isoformat()
        d = hist.get(k)
        if d:
            rows.append({"date": k, "max10": d["max10"], "max": d["max"], "min": None if d["min"] >= 999 else d["min"],
                         "m250": round(d["m250"]), "m253": round(d["m253"])})
    worst = max(rows, key=lambda r: r["max10"], default=None)
    return {"rows": rows, "worst": worst, "warn_v": WARN_V, "limit_v": LIMIT_V,
            "days_over": sum(1 for r in rows if r["m250"] > 0),
            "note": ("Falownik odłącza się powyżej ok. 253 V. Jeśli sieć często dochodzi do 250 V, produkcja PV w słoneczne południa może być ucinana. "
                     "Warto wtedy zgłosić to operatorowi sieci (zbyt wysokie napięcie to jego odpowiedzialność).")}
