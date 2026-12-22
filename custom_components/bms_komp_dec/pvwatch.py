"""Monitor PV: stringi (PV1/PV2), brak produkcji mimo słońca, dobowe szczyty i tabela dni z oceną.

Dane zapisujemy w rt.state["pvwatch"]:
  days[iso] = {e1, e2 (kWh z każdego stringa), peak (W, suma), p1, p2 (szczyty stringów, W), v1, v2 (maks. napięcie, V)}
  streak    = {"p1": s, "p2": s, "dead": s}   — ile sekund trwa podejrzany stan (zerowany, gdy wraca do normy)
Alarm stringu dotyczy tylko stringa, który w ostatnich 30 dobach realnie produkował (≥ STRING_SEEN_W), więc instalacja z jednym stringiem
nie dostaje fałszywych alarmów.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .helpers import is_num

MIN_TOTAL_W = 300.0        # poniżej tej mocy nie oceniamy stringów (świt, zmierzch, pochmurno)
OTHER_MIN_W = 800.0        # drugi string musi dawać co najmniej tyle, by brak mocy pierwszego był podejrzany
DOWN_W = 60.0              # string poniżej tej mocy = „nie produkuje”
RECOVER_W = 150.0          # string powyżej tej mocy = działa (histereza)
STRING_SEEN_W = 300.0      # string musiał kiedyś dać tyle, żeby jego brak był alarmem
STRING_DOWN_S = 1800.0     # tyle ciągłego braku mocy
DEAD_EXPECT_KW = 1.0       # „martwe PV”: prognoza na tę godzinę co najmniej tyle (kW)
DEAD_FRAC = 0.08           # a moc poniżej tego ułamka prognozy
DEAD_S = 2400.0
DEAD_MAX_SOC = 95.0        # przy pełnej baterii falownik sam ogranicza PV (eksport, zero-export), to nie awaria
MAX_STEP_S = 120.0
KEEP_DAYS = 45

LOW_RATIO = 0.6            # dzień „słaby”: wykonanie < 60% prognozy
OK_RATIO = 0.85


_DAY = {"e1": 0.0, "e2": 0.0, "peak": 0.0, "p1": 0.0, "p2": 0.0, "v1": 0.0, "v2": 0.0}


def clean_state(st: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: zostają tylko pola o dobrych typach."""
    if not isinstance(st, dict):
        return {}
    out: dict[str, Any] = {k: st[k] for k in ("last_ts", "dead_ts") if is_num(st.get(k))}
    if isinstance(st.get("days"), dict):
        out["days"] = {k: {**_DAY, **{f: v for f, v in d.items() if is_num(v)}}
                       for k, d in st["days"].items() if isinstance(k, str) and isinstance(d, dict)}
    if isinstance(st.get("streak"), dict):
        out["streak"] = {**{"p1": 0.0, "p2": 0.0, "dead": 0.0}, **{f: v for f, v in st["streak"].items() if is_num(v)}}
    return out


def _day(st: dict, iso: str) -> dict[str, Any]:
    days = st.setdefault("days", {})
    d = days.setdefault(iso, dict(_DAY))
    if len(days) > KEEP_DAYS:
        for k in sorted(days)[: len(days) - KEEP_DAYS]:
            days.pop(k, None)
    return d


def string_w(v: float | None, i: float | None) -> float | None:
    """Moc stringa z napięcia i prądu (W); None, gdy brak któregoś odczytu."""
    if not isinstance(v, (int, float)) or not isinstance(i, (int, float)):
        return None
    return max(0.0, float(v) * float(i))


def seen_max(st: dict, key: str, today_iso: str) -> float:
    """Największa moc stringa (W) z poprzednich dób."""
    return max((float(d.get(key, 0.0)) for k, d in (st.get("days") or {}).items() if k != today_iso), default=0.0)


def sample(st: dict, now_ts: float, iso: str, p1: float | None, p2: float | None, total_w: float | None,
           v1: float | None = None, v2: float | None = None) -> dict[str, Any]:
    """Zapisuje próbkę i zwraca {'string_down': 'p1'|'p2'|None, 'down_s': sekundy}."""
    last = st.get("last_ts")
    st["last_ts"] = now_ts
    dt = 0.0 if last is None else max(0.0, min(MAX_STEP_S, now_ts - float(last)))
    d = _day(st, iso)
    streak = st.setdefault("streak", {"p1": 0.0, "p2": 0.0, "dead": 0.0})
    tot = total_w if isinstance(total_w, (int, float)) else ((p1 or 0.0) + (p2 or 0.0) if (p1 is not None or p2 is not None) else None)
    if tot is not None:
        d["peak"] = round(max(d["peak"], float(tot)), 0)
    for key, p, e, v in (("p1", p1, "e1", v1), ("p2", p2, "e2", v2)):
        if p is not None:
            d[key] = round(max(d[key], p), 0)
            d[e] = round(d[e] + p * dt / 3600.0 / 1000.0, 4)
        if v is not None:
            d["v1" if key == "p1" else "v2"] = round(max(d["v1" if key == "p1" else "v2"], float(v)), 0)
    out: dict[str, Any] = {"string_down": None, "down_s": 0.0}
    if p1 is not None and p2 is not None and (p1 + p2) >= MIN_TOTAL_W:
        for key, p, other in (("p1", p1, p2), ("p2", p2, p1)):
            if other >= OTHER_MIN_W and p < DOWN_W:
                streak[key] = streak.get(key, 0.0) + dt
            elif p >= RECOVER_W or other < OTHER_MIN_W:
                streak[key] = 0.0
            if streak.get(key, 0.0) >= STRING_DOWN_S and seen_max(st, key, iso) >= STRING_SEEN_W:
                out = {"string_down": key, "down_s": streak[key]}
    else:
        streak["p1"] = streak["p2"] = 0.0
    return out


def dead_check(st: dict, now_ts_dt: float, expected_kw: float | None, total_w: float | None, soc: float | None) -> float:
    """Sekundy ciągłego „martwego PV” (prognoza ≥ DEAD_EXPECT_KW, a moc < DEAD_FRAC prognozy, bateria nie jest pełna)."""
    streak = st.setdefault("streak", {"p1": 0.0, "p2": 0.0, "dead": 0.0})
    ok_ctx = expected_kw is not None and expected_kw >= DEAD_EXPECT_KW and total_w is not None and (soc is None or soc < DEAD_MAX_SOC)
    if ok_ctx and total_w < DEAD_FRAC * expected_kw * 1000.0:
        streak["dead"] = streak.get("dead", 0.0) + max(0.0, min(MAX_STEP_S, now_ts_dt))
    else:
        streak["dead"] = 0.0
    return streak["dead"]


def status(fc: float | None, act: float | None, limited: float | None, snowish: bool = False) -> tuple[str, str]:
    """(kod, opis) oceny dnia: ok / low / dead / limited / snow / none."""
    if act is None:
        return "none", "brak danych"
    if limited is not None and limited > 0.25:
        return "limited", "ograniczana (pełna bateria albo limit eksportu)"
    if fc is None or fc < 1.0:
        return "none", "prognoza za mała do oceny"
    r = act / fc
    if act < 0.1 * fc:
        return "dead", "prawie brak produkcji mimo prognozy"
    if r < LOW_RATIO:
        return ("snow", "poniżej prognozy, możliwy śnieg") if snowish else ("low", "wyraźnie poniżej prognozy")
    if r < OK_RATIO:
        return "mid", "nieco poniżej prognozy"
    return "ok", "zgodnie z prognozą"


def view(st: dict, fc_by_day: dict[str, dict], today: date, days: int = 14, cold: set[str] | None = None) -> dict[str, Any]:
    """Tabela ostatnich dób: prognoza, wykonanie, stosunek, szczyt mocy, udział stringów, ocena."""
    hist = st.get("days") or {}
    rows = []
    for i in range(1, days + 1):
        k = (today - timedelta(days=i)).isoformat()
        rec = fc_by_day.get(k) or {}
        fc, act, lim = rec.get("pv_fc"), rec.get("pv_act"), rec.get("pv_lim")
        d = hist.get(k) or {}
        e1, e2 = float(d.get("e1", 0.0)), float(d.get("e2", 0.0))
        code, text = status(fc, act, lim, snowish=bool(cold and k in cold))
        if fc is None and act is None and not d:
            continue
        rows.append({"date": k, "forecast": fc, "actual": act, "ratio": None if not fc or act is None else round(act / fc, 2),
                     "peak_w": d.get("peak") or None,
                     "share1": None if e1 + e2 < 0.2 else round(100.0 * e1 / (e1 + e2)), "status": code, "text": text})
    t = hist.get(today.isoformat()) or {}
    now = {"peak_w": t.get("peak") or None, "e1": round(float(t.get("e1", 0.0)), 2), "e2": round(float(t.get("e2", 0.0)), 2),
           "p1_peak": t.get("p1") or None, "p2_peak": t.get("p2") or None, "v1": t.get("v1") or None, "v2": t.get("v2") or None}
    ok_rows = [r for r in rows if r["ratio"] is not None and r["status"] in ("ok", "mid", "low", "snow")]
    avg = None
    if ok_rows:
        f = sum(r["forecast"] for r in ok_rows)
        a = sum(r["actual"] for r in ok_rows)
        avg = round(a / f, 2) if f > 0 else None
    best_peak = max((float(d.get("peak", 0.0)) for d in hist.values()), default=0.0)
    return {"rows": rows, "today": now, "avg_ratio": avg, "best_peak_w": best_peak or None,
            "seen_p1": seen_max(st, "p1", "") or None, "seen_p2": seen_max(st, "p2", "") or None,
            "streak": dict(st.get("streak") or {})}
