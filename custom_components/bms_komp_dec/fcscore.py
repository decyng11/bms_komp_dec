"""Uczciwa ocena prognoz na zapisanej historii (czyste funkcje, bez HA).

Dla zużycia, PV, kształtu godzinowego zużycia i SOC liczy błąd w kWh / %, przesunięcie (bias) oraz „umiejętność” (skill) względem
prostego punktu odniesienia: skill = 1 − błąd_modelu / błąd_naiwny (> 0: model jest lepszy od naiwnego, ≤ 0: nic nie dodaje).
Zużycie dzieli na prognozy WYDANE (zapisane dzień wcześniej) i „retro” (policzone wstecz — optymistyczne, bo bez niepewności pogody)."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any, Callable

EVENING = range(17, 24)        # okno, w którym plan decyduje o rozładowaniu baterii


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def skill(model_err: float | None, naive_err: float | None) -> float | None:
    if model_err is None or naive_err is None or naive_err <= 0:
        return None
    return round(1.0 - model_err / naive_err, 3)


def _agg(pairs: list[tuple[float, float]]) -> dict[str, Any] | None:
    """pairs: (prognoza, wykonanie) → n, MAE, WAPE %, bias %."""
    pairs = [(f, a) for f, a in pairs if f is not None and a is not None]
    if not pairs:
        return None
    tot_a = sum(abs(a) for _, a in pairs)
    mae = sum(abs(f - a) for f, a in pairs) / len(pairs)
    return {"n": len(pairs), "mae": round(mae, 3),
            "wape": round(100.0 * sum(abs(f - a) for f, a in pairs) / tot_a, 1) if tot_a > 0 else None,
            "bias": round(100.0 * sum(f - a for f, a in pairs) / tot_a, 1) if tot_a > 0 else None}


# ------------------------------------------------------------------ zużycie dobowe
def load_card(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """rows: wiersze porównania modeli (`LoadForecaster._model_rows`): actual, classic, learned, mixed, naive + src_c/src_l/src_b."""
    out: dict[str, Any] = {}
    for name, tag in (("classic", "c"), ("learned", "l"), ("mixed", "b")):
        res: dict[str, Any] = {}
        for kind in ("issued", "retro"):
            pairs = [(_num(r.get(name)), _num(r.get("actual"))) for r in rows
                     if r.get(f"src_{tag}") == kind and _num(r.get(name)) is not None and not r.get("away")]
            a = _agg(pairs)
            if a:
                nv = [(_num(r.get("naive")), _num(r.get("actual"))) for r in rows
                      if r.get(f"src_{tag}") == kind and _num(r.get(name)) is not None and _num(r.get("naive")) is not None and not r.get("away")]
                na = _agg(nv)
                a["skill"] = skill(a["mae"], na["mae"]) if na and na["n"] >= 3 else None
                a["naive_mae"] = na["mae"] if na else None
                res[kind] = a
        if res:
            out[name] = res
    return out


# ------------------------------------------------------------------ kształt godzinowy zużycia
def _shape_avg(prior: list[list[float]]) -> list[float] | None:
    if not prior:
        return None
    s = [sum(p[h] for p in prior) / len(prior) for h in range(24)]
    t = sum(s)
    return [x / t for x in s] if t > 0 else None


def shape_card(profiles: dict[str, list[float]], is_off: Callable[[date], bool], temps: dict[str, float] | None = None,
               min_prior: int = 4, window: int = 14) -> dict[str, Any]:
    """Błąd KSZTAŁTU doby (udziały godzin; suma = 1) trzech wariantów na dniach z profilem:
    `avg_type` (obecny: średnia dni tego samego typu), `recent3` (3 ostatnie dni tego typu), `similar_temp` (3 dni tego typu o najbliższej
    temperaturze). Wynik: średni błąd bezwzględny udziału godziny w punktach procentowych doby, wszystkie godziny i okno 17–23."""
    temps = temps or {}
    days = sorted(d for d in profiles if isinstance(profiles[d], list) and len(profiles[d]) == 24)
    variants = {"avg_type": [], "recent3": [], "similar_temp": []}
    evening = {k: [] for k in variants}
    n_used = 0
    for d in days:
        try:
            dd = date.fromisoformat(d)
        except ValueError:
            continue
        prior = [(x, profiles[x]) for x in days if x < d and 0 < (dd - date.fromisoformat(x)).days <= window
                 and is_off(date.fromisoformat(x)) == is_off(dd)]
        if len(prior) < min_prior:
            continue
        actual = profiles[d]
        cands: dict[str, list[float] | None] = {
            "avg_type": _shape_avg([p for _, p in prior]),
            "recent3": _shape_avg([p for _, p in prior[-3:]]),
            "similar_temp": None,
        }
        t0 = _num(temps.get(d))
        if t0 is not None:
            tp = [(abs(_num(temps.get(x)) - t0), p) for x, p in prior if _num(temps.get(x)) is not None]
            if len(tp) >= 3:
                tp.sort(key=lambda z: z[0])
                cands["similar_temp"] = _shape_avg([p for _, p in tp[:3]])
        if cands["avg_type"] is None:
            continue
        n_used += 1
        for k, sh in cands.items():
            if sh is None:
                continue
            variants[k].append(sum(abs(sh[h] - actual[h]) for h in range(24)) / 24.0 * 100.0)
            evening[k].append(sum(abs(sh[h] - actual[h]) for h in EVENING) / len(EVENING) * 100.0)
    res = {}
    for k in variants:
        if variants[k]:
            res[k] = {"n": len(variants[k]), "mae_pp": round(sum(variants[k]) / len(variants[k]), 3),
                      "mae_evening_pp": round(sum(evening[k]) / len(evening[k]), 3)}
    base = (res.get("avg_type") or {}).get("mae_pp")
    for k, v in res.items():
        v["skill"] = None if k == "avg_type" else skill(v["mae_pp"], base)
    return {"days": n_used, "variants": res}


# ------------------------------------------------------------------ PV
def pv_card(fc: dict[str, dict], actual_day: Callable[[str], float | None], today: date, days: int = 30) -> list[dict[str, Any]]:
    """Dla każdego horyzontu h (0 = tego samego dnia): błąd prognozy surowej i po korekcie z historii względem wykonania + skill
    względem „tyle co wczoraj”. fc[data] = {'pv_fc_by_h': {h: kWh}, 'pv_adj_by_h': {h: kWh}}."""
    out = []
    for h in range(8):
        raw, adj, naive = [], [], []
        for i in range(1, days + 1):
            d = (today - timedelta(days=i)).isoformat()
            rec = fc.get(d) or {}
            a = _num(actual_day(d))
            if a is None or a < 0.5:
                continue
            r = _num((rec.get("pv_fc_by_h") or {}).get(str(h)))
            if r is None:
                continue
            raw.append((r, a))
            j = _num((rec.get("pv_adj_by_h") or {}).get(str(h)))
            if j is not None:
                adj.append((j, a))
            prev = _num(actual_day((today - timedelta(days=i + 1)).isoformat()))
            if prev is not None:
                naive.append((prev, a))
        ra, aa, na = _agg(raw), _agg(adj), _agg(naive[:len(raw)] if naive else [])
        if not ra:
            continue
        row = {"h": h, "raw": ra, "adj": aa, "naive_mae": na["mae"] if na else None}
        row["skill_raw"] = skill(ra["mae"], na["mae"]) if na and na["n"] >= 5 else None
        row["skill_adj"] = skill(aa["mae"], na["mae"]) if aa and na and na["n"] >= 5 else None
        out.append(row)
    return out


# ------------------------------------------------------------------ SOC planu
def soc_card(fc: dict[str, dict], actual_soc: Callable[[str], list[float | None]], today: date, days: int = 14) -> dict[str, Any] | None:
    """Plan SOC zapisany rano vs SOC rzeczywisty: średni błąd bezwzględny (pkt %) i w oknie 17–23, plus przesunięcie."""
    allp, evp = [], []
    n_days = 0
    for i in range(1, days + 1):
        d = (today - timedelta(days=i)).isoformat()
        plan = (fc.get(d) or {}).get("soc_plan")
        if not isinstance(plan, list):
            continue
        act = actual_soc(d)
        used = False
        for h in range(24):
            p = _num(plan[h]) if h < len(plan) else None
            a = _num(act[h]) if h < len(act) else None
            if p is None or a is None:
                continue
            allp.append((p, a))
            used = True
            if h in EVENING:
                evp.append((p, a))
        n_days += 1 if used else 0
    if not allp:
        return None
    def m(pairs):
        return round(sum(abs(p - a) for p, a in pairs) / len(pairs), 1) if pairs else None
    def b(pairs):
        return round(sum(p - a for p, a in pairs) / len(pairs), 1) if pairs else None
    return {"days": n_days, "mae": m(allp), "bias": b(allp), "mae_evening": m(evp), "bias_evening": b(evp)}
