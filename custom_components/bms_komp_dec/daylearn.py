"""Uczenie się na błędach planu dnia: margines zużycia z wyników ostatnich dób.

Po każdej dobie sprawdzamy dwie rzeczy z wieczornych godzin 16–24:
  • niedobór: bateria na progu rezerwy i dom pobiera z sieci (sieć kupuje w drogich godzinach, bo zabrakło energii) → margines w górę,
  • nadmiar: o 23:00 bateria nadal ma dużo energii (plan był zbyt ostrożny) przez 2 doby z rzędu → margines w dół.
Margines (1,00–1,20) mnoży zużycie w planie. Zmiany są małe i ograniczone, żeby jedna nietypowa doba niczego nie rozregulowała.
Dane: rt.state["daylearn"] = {margin, streak, days{iso: {short_min, end_soc}}, closed}.
"""
from __future__ import annotations

from typing import Any

MARGIN_MIN, MARGIN_MAX = 1.00, 1.20
STEP_UP, STEP_DOWN = 0.03, 0.02
SHORT_MIN_TO_ACT = 20.0       # tyle minut niedoboru w dobie wystarczy do podniesienia marginesu
SHORT_FLOOR_PAD = 2.0         # SOC ≤ próg + 2 pp = bateria „na dnie”
SHORT_IMPORT_W = 300.0        # i dom pobiera z sieci co najmniej tyle
SURPLUS_SOC = 60.0            # o 23:00 powyżej tego SOC = nadmiar
SURPLUS_DAYS = 2
EVENING_FROM_H = 16
MAX_STEP_S = 180.0
KEEP_DAYS = 30


def is_num(v: Any) -> bool:                  # moduł czysty (bez HA), dlatego nie z helpers
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -1e12 < v < 1e12


def clean_state(st: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: zostają tylko pola o dobrych typach."""
    if not isinstance(st, dict):
        return {}
    out: dict[str, Any] = {k: st[k] for k in ("last_ts", "margin", "streak") if is_num(st.get(k))}
    if isinstance(st.get("closed"), str):
        out["closed"] = st["closed"]
    if isinstance(st.get("days"), dict):
        out["days"] = {k: {"short_min": d["short_min"] if is_num(d.get("short_min")) else 0.0,
                           "end_soc": d["end_soc"] if is_num(d.get("end_soc")) else None}
                       for k, d in st["days"].items() if isinstance(k, str) and isinstance(d, dict)}
    return out


def margin(st: dict) -> float:
    try:
        return min(MARGIN_MAX, max(MARGIN_MIN, float(st.get("margin", 1.0))))
    except (TypeError, ValueError):
        return 1.0


def sample(st: dict, iso: str, hour: int, now_ts: float, soc: float | None, grid_w: float | None, floor: float) -> None:
    """Dolicza minuty niedoboru wieczorem (SOC na progu + pobór z sieci)."""
    last = st.get("last_ts")
    st["last_ts"] = now_ts
    dt = 0.0 if last is None else max(0.0, min(MAX_STEP_S, now_ts - float(last)))
    d = st.setdefault("days", {}).setdefault(iso, {"short_min": 0.0, "end_soc": None})
    if hour >= EVENING_FROM_H and soc is not None and grid_w is not None and soc <= floor + SHORT_FLOOR_PAD and grid_w >= SHORT_IMPORT_W:
        d["short_min"] = round(d["short_min"] + dt / 60.0, 2)
    days = st["days"]
    if len(days) > KEEP_DAYS:
        for k in sorted(days)[: len(days) - KEEP_DAYS]:
            days.pop(k, None)


def close_day(st: dict, iso: str, end_soc: float | None) -> dict[str, Any]:
    """Zamyka dobę (o 23:00): aktualizuje margines. Zwraca {'margin', 'was', 'reason'}."""
    d = st.setdefault("days", {}).setdefault(iso, {"short_min": 0.0, "end_soc": None})
    d["end_soc"] = None if end_soc is None else round(float(end_soc), 1)
    was = margin(st)
    new, reason = was, "bez zmian"
    if d["short_min"] >= SHORT_MIN_TO_ACT:
        new = min(MARGIN_MAX, was + STEP_UP)
        st["streak"] = 0
        reason = f"niedobór wieczorem ({d['short_min']:.0f} min na progu z poborem z sieci)"
    elif end_soc is not None and end_soc >= SURPLUS_SOC:
        st["streak"] = int(st.get("streak", 0)) + 1
        if st["streak"] >= SURPLUS_DAYS and was > MARGIN_MIN:
            new = max(MARGIN_MIN, was - STEP_DOWN)
            reason = f"nadmiar: o 23:00 SOC {end_soc:.0f}% już {st['streak']} dób z rzędu"
    else:
        st["streak"] = 0
    st["margin"] = round(new, 3)
    st["closed"] = iso
    return {"margin": st["margin"], "was": round(was, 3), "reason": reason}
