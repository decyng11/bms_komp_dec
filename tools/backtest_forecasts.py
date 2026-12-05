#!/usr/bin/env python3
"""Backtest prognoz EMS komp-dec na własnej historii (poza Home Assistantem).

Wczytuje dwa pliki z katalogu `.storage` Home Assistanta i dla każdego z ostatnich dni liczy prognozę tak, jak
zostałaby wydana dzień (lub kilka dni) wcześniej, czyli tylko z danych sprzed tego dnia. Potem porównuje ją z tym, co
naprawdę się stało. Używa prawdziwego kodu integracji (te same klasy co w HA, na atrapach z tests/python/stubs.py),
więc wynik mówi o tym, jak działa wersja, którą masz zainstalowaną, a nie o jej uproszczeniu.

Użycie:
    python tools/backtest_forecasts.py --export ems_dane_prognoz_202611201200.json
    python tools/backtest_forecasts.py --load bms_komp_dec_load_history --insights bms_komp_dec_insights
    python tools/backtest_forecasts.py --export plik.json --days 45 --no-tune --json wynik.json

Dane: najprościej plik z karty EMS (Ustawienia → Kopie i profile → „Dane do analizy prognoz”), czyli --export.
Można też wziąć surowe pliki `/config/.storage/bms_komp_dec_load_history` (zużycie) i `.../bms_komp_dec_insights` (PV)
i podać je jako --load i --insights; wystarczy jeden z nich. Skrypt niczego nie zapisuje poza opcjonalnym plikiem --json i niczego nie wysyła.

Co mierzy:
  ZUŻYCIE  dobowe MAE (kWh), WAPE (suma błędów / suma zużycia), obciążenie (średnio za dużo / za mało), trafienia ±20%
           dla modeli klasycznego / uczącego się / mieszanego oraz prostych punktów odniesienia (wczoraj, tydzień temu,
           średnia 7 dni). Do tego błąd rozkładu na godziny.
  PV       błąd dla każdego horyzontu 0–6 dni: surowa prognoza, to co EMS faktycznie pokazał (po korekcie), korekta
           liczona dzisiejszym kodem i warianty alternatywne (okna 7/14/30 dni, korekta zależna od poziomu prognozy,
           wspólna dla wszystkich horyzontów). Dla dzisiejszej doby także źródła osobno i ich średnia. Do tego kształt
           godzinowy.

Ograniczenia, o których trzeba pamiętać przy czytaniu wyników:
  • temperatury i zachmurzenie dnia docelowego są brane z zapisu (nie ma w nim osobno „prognozy wydanej wcześniej”),
    więc prognoza zużycia ma tu lekką przewagę nad prawdziwą;
  • prognoza „na jutro” używa dni do wczoraj włącznie bez bieżącego, jak w prawdziwym działaniu;
  • ostatni dzień w pliku pomijam (zwykle jest niepełny).
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "python"))
import stubs  # noqa: E402

stubs.install()
sys.path.insert(0, str(ROOT))
import importlib  # noqa: E402

importlib.import_module("custom_components.bms_komp_dec")
from custom_components.bms_komp_dec import insights as INS  # noqa: E402
from custom_components.bms_komp_dec import load_forecast as LF  # noqa: E402

TZ = stubs.TZ
MODELS = ("classic", "learned", "mixed")
MODEL_NAMES = {"classic": "Klasyczny", "learned": "Uczący się", "mixed": "Mieszany"}
HIT = 0.20


# ------------------------------------------------------------------ wczytywanie
def load_storage(path: str | Path) -> dict:
    """Plik .storage HA ma kopertę {"version", "key", "data": {...}}; przyjmuję też sam słownik z danymi."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        return raw["data"]
    if isinstance(raw, dict):
        return raw
    raise ValueError(f"{path}: oczekiwano słownika JSON")


def _d(k: str) -> date | None:
    try:
        return date.fromisoformat(k)
    except (TypeError, ValueError):
        return None


def _set_now(day: date, hour: int = 12) -> None:
    stubs.CLOCK["now"] = datetime(day.year, day.month, day.day, hour, 0, 0, tzinfo=TZ)


# ------------------------------------------------------------------ statystyki
class Stat:
    """Pary (prognoza, rzeczywistość) i podstawowe miary błędu."""

    def __init__(self) -> None:
        self.pairs: list[tuple[float, float]] = []

    def add(self, pred: float | None, actual: float | None) -> None:
        if pred is None or actual is None or not math.isfinite(pred) or not math.isfinite(actual):
            return
        self.pairs.append((float(pred), float(actual)))

    def summary(self) -> dict:
        n = len(self.pairs)
        if not n:
            return {"n": 0}
        err = [p - a for p, a in self.pairs]
        sa = sum(a for _p, a in self.pairs)
        return {
            "n": n,
            "mae": round(sum(abs(e) for e in err) / n, 3),
            "wape": round(100.0 * sum(abs(e) for e in err) / sa, 1) if sa > 0 else None,
            "bias_kwh": round(sum(err) / n, 3),
            "bias_pct": round(100.0 * sum(err) / sa, 1) if sa > 0 else None,
            "hit": round(100.0 * sum(1 for p, a in self.pairs if a > 0 and abs(p - a) <= HIT * a) / n),
        }


def _fmt(v, spec: str = "{:.2f}", none: str = "-") -> str:
    return none if v is None else spec.format(v)


def _table(title: str, rows: list[tuple[str, dict]], note: str | None = None) -> str:
    lines = [f"\n{title}", "-" * len(title)]
    lines.append(f"{'wariant':<44}{'n':>4}{'MAE kWh':>9}{'WAPE %':>8}{'obciąż. %':>10}{'±20% %':>8}")
    best = min((r[1]["mae"] for r in rows if r[1].get("n", 0) >= 3), default=None)
    for name, s in rows:
        if not s.get("n"):
            lines.append(f"{name:<44}{'0':>4}  (brak danych)")
            continue
        mark = " ◀ najlepszy" if best is not None and s["n"] >= 3 and s["mae"] == best else ""
        lines.append(f"{name:<44}{s['n']:>4}{_fmt(s['mae']):>9}{_fmt(s['wape'], '{:.1f}'):>8}"
                     f"{_fmt(s['bias_pct'], '{:+.1f}'):>10}{s['hit']:>8}{mark}")
    if note:
        lines.append(note)
    return "\n".join(lines)


# ------------------------------------------------------------------ zużycie
def _make_lf(data: dict, issued: date, target: date, tune: bool) -> "LF.LoadForecaster":
    """Prognozator widzący tylko to, co było znane w dniu `issued` (prognoza „na jutro”: target = issued + 1)."""
    hass = stubs.FakeHass()
    lf = LF.LoadForecaster(hass, lambda: None)
    lf._loaded = True
    _set_now(issued)
    for k, v in (data.get("days") or {}).items():
        d = _d(k)
        if d is not None and d < issued and isinstance(v, (int, float)):
            lf.days[k] = float(v)
    for k, v in (data.get("profiles") or {}).items():
        d = _d(k)
        if d is not None and d < issued and isinstance(v, list) and len(v) == 24:
            lf.profiles[k] = [float(x) for x in v]
    for key, dst, last in (("temperatures", lf.temperatures, target), ("clouds", lf.clouds, target)):
        for k, v in (data.get(key) or {}).items():
            d = _d(k)
            if d is not None and d <= last and isinstance(v, (int, float)):
                dst[k] = float(v)
    for k in data.get("away") or []:
        d = _d(k)
        if d is not None and d < issued:
            lf.away.add(k)
    lf._fit_temperature_coefficients()
    lf._compute_seasonal_factors()
    if tune:
        lf._autotune(issued)
    return lf


def _baselines(hist: dict[date, float], issued: date, target: date) -> dict[str, float | None]:
    last = hist.get(issued - timedelta(days=1))
    week = hist.get(target - timedelta(days=7))
    recent = [hist[d] for d in sorted(hist, reverse=True)[:7]]
    off = target.weekday() >= 5
    typed = [hist[d] for d in sorted(hist, reverse=True) if (d.weekday() >= 5) == off][:4]
    return {
        "wczoraj (pełna doba)": last,
        "tydzień temu": week,
        "średnia z 7 dni": sum(recent) / len(recent) if len(recent) >= 3 else None,
        "średnia 4 dni tego samego typu": sum(typed) / len(typed) if len(typed) >= 2 else None,
    }


def run_load_backtest(data: dict, days: int = 30, tune: bool = True, models: tuple[str, ...] = MODELS,
                      progress=None) -> dict:
    """Prognoza „na jutro” (wydana dzień wcześniej) dla każdego z ostatnich `days` poprawnych dni."""
    all_days = {k: v for k, v in (data.get("days") or {}).items() if _d(k) is not None and isinstance(v, (int, float))}
    if len(all_days) < 8:
        return {"error": "za mało dni historii zużycia (min. 8)", "days_in_file": len(all_days)}
    last_day = max(_d(k) for k in all_days)
    _set_now(last_day)
    full = _make_lf(dict(data, days={k: v for k, v in all_days.items() if _d(k) < last_day}), last_day, last_day, False)
    valid = full._valid_history_before(last_day)                       # poprawne, nie podejrzane, bez ostatniego dnia
    away = set(data.get("away") or [])
    eval_days = [d for d in sorted(valid) if d.isoformat() not in away][-days:]
    stats: dict[str, Stat] = {}
    stats_off: dict[str, Stat] = {}
    stats_work: dict[str, Stat] = {}
    shape_err: dict[str, list[float]] = {m: [] for m in models}
    hour_mae: dict[str, list[float]] = {m: [] for m in models}
    skipped = 0
    used_variants: list[str] = []
    for i, target in enumerate(eval_days):
        issued = target - timedelta(days=1)
        actual = valid[target]
        lf = _make_lf(data, issued, target, tune)
        _set_now(issued)
        if tune:
            used_variants.append(lf.tune.get("variant") or "-")
        hist = lf._valid_history_before(issued)
        off = target.weekday() >= 5
        preds: dict[str, float | None] = {}
        for m in models:
            try:
                preds[MODEL_NAMES[m]] = lf.predict_model(m, target, issued, live=False)
            except Exception:  # noqa: BLE001
                preds[MODEL_NAMES[m]] = None
        preds.update(_baselines(hist, issued, target))
        if all(v is None for v in preds.values()):
            skipped += 1
            continue
        for name, p in preds.items():
            stats.setdefault(name, Stat()).add(p, actual)
            (stats_off if off else stats_work).setdefault(name, Stat()).add(p, actual)
        prof = (data.get("profiles") or {}).get(target.isoformat())
        if isinstance(prof, list) and len(prof) == 24 and sum(prof) > 0:
            tot = sum(prof)
            prof = [x / tot for x in prof]
            for m in models:
                p = preds.get(MODEL_NAMES[m])
                try:
                    sh = lf._shape(target, m)
                except Exception:  # noqa: BLE001
                    sh = None
                if p is None or not sh:
                    continue
                shape_err[m].append(50.0 * sum(abs(a - b) for a, b in zip(sh, prof)))
                hour_mae[m].append(sum(abs(p * a - actual * b) for a, b in zip(sh, prof)) / 24.0)
        if progress:
            progress(i + 1, len(eval_days))
    return {
        "n_days": len(eval_days) - skipped,
        "from": eval_days[0].isoformat() if eval_days else None,
        "to": eval_days[-1].isoformat() if eval_days else None,
        "overall": {k: v.summary() for k, v in stats.items()},
        "workdays": {k: v.summary() for k, v in stats_work.items()},
        "offdays": {k: v.summary() for k, v in stats_off.items()},
        "shape_misplaced_pct": {MODEL_NAMES[m]: round(sum(v) / len(v), 1) for m, v in shape_err.items() if v},
        "hour_mae_kwh": {MODEL_NAMES[m]: round(sum(v) / len(v), 3) for m, v in hour_mae.items() if v},
        "tune_variants": {v: used_variants.count(v) for v in sorted(set(used_variants))} if used_variants else {},
    }


def report_load(res: dict) -> str:
    if res.get("error"):
        return f"\nZUŻYCIE: {res['error']}"
    order = lambda d: sorted(d.items(), key=lambda kv: (kv[1].get("mae") is None, kv[1].get("mae", 0)))  # noqa: E731
    out = [f"\n=== PROGNOZA ZUŻYCIA (doba z wyprzedzeniem 1 dnia), {res['n_days']} dni: {res['from']} … {res['to']} ==="]
    out.append(_table("Wszystkie dni", order(res["overall"])))
    out.append(_table("Dni robocze", order(res["workdays"])))
    out.append(_table("Weekendy", order(res["offdays"])))
    if res["shape_misplaced_pct"]:
        out.append("\nRozkład na godziny (średnio, ile % energii doby model kładzie w złej godzinie / błąd godzinowy kWh):")
        for k, v in res["shape_misplaced_pct"].items():
            out.append(f"  {k:<14}{v:>6.1f} %    {res['hour_mae_kwh'].get(k, 0):.3f} kWh na godzinę")
    ov = res["overall"]
    ours = [ov[MODEL_NAMES[m]] for m in MODELS if MODEL_NAMES[m] in ov and ov[MODEL_NAMES[m]].get("n")]
    simple = [v for k, v in ov.items() if k not in MODEL_NAMES.values() and v.get("n")]
    if ours and simple:
        b_model, b_simple = min(ours, key=lambda v: v["mae"]), min(simple, key=lambda v: v["mae"])
        gain = 100.0 * (b_simple["mae"] - b_model["mae"]) / b_simple["mae"] if b_simple["mae"] else 0.0
        out.append(f"\nNajlepszy model EMS jest o {gain:+.0f}% dokładniejszy (MAE) niż najlepszy prosty punkt odniesienia."
                   + (" Jeśli to blisko 0 albo ujemne, skomplikowany model nic nie daje." if gain < 5 else ""))
    if res["tune_variants"]:
        out.append("\nWarianty wybrane przez samostrojenie w tym okresie:")
        for k, v in sorted(res["tune_variants"].items(), key=lambda kv: -kv[1]):
            out.append(f"  {v:>3}×  {k}")
    return "\n".join(out)


# ------------------------------------------------------------------ PV
def _make_ins(data: dict) -> "INS.Insights":
    ins = INS.Insights(stubs.FakeHass())
    for k, v in (data.get("fc") or {}).items():
        if isinstance(v, dict):
            ins.fc[str(k)] = v
    for k, v in (data.get("hours") or {}).items():
        if isinstance(v, list) and len(v) == INS._BUCKET_LEN:                      # noqa: SLF001
            ins.hours[str(k)] = [(INS._f(x) or 0.0) for x in v[:10]] + [INS._f(v[10])]   # noqa: SLF001
    return ins


def _raw_fc(rec: dict, h: int) -> float | None:
    v = INS._f((rec.get("pv_fc_by_h") or {}).get(str(h)))                          # noqa: SLF001
    if v is None and h == 0:
        v = INS._f(rec.get("pv_fc"))                                               # noqa: SLF001
    return v


def _clamp(x: float) -> float:
    return min(INS.PV_MODEL_HI, max(INS.PV_MODEL_LO, x))


def _ratio_variants(ins: "INS.Insights", h: int, issued: date, raw: float) -> dict[str, float | None]:
    """Prognoza skorygowana różnymi sposobami, każdy tylko z dni znanych w dniu `issued`."""
    dated = ins._pv_pairs_dated(h, issued)                                          # noqa: SLF001
    out: dict[str, float | None] = {}
    for win in INS.PV_TUNE_WINDOWS:
        pairs = [(f, a) for age, f, a in dated if age <= win]
        r = ins._pv_ratio(pairs, "median") if len(pairs) >= INS.PV_MODEL_MIN_DAYS else None    # noqa: SLF001
        out[f"korekta: mediana z {win} dni"] = None if r is None else raw * _clamp(r)
    pairs30 = [(f, a) for _age, f, a in dated]
    if len(pairs30) >= 2 * INS.PV_MODEL_MIN_DAYS:
        cut = statistics.median(f for f, _a in pairs30)
        same = [(f, a) for f, a in pairs30 if (f >= cut) == (raw >= cut)]
        pool = same if len(same) >= INS.PV_MODEL_MIN_DAYS else pairs30
        r = ins._pv_ratio(pool, "median")                                           # noqa: SLF001
        out["korekta zależna od poziomu prognozy (30 dni)"] = None if r is None else raw * _clamp(r)
    else:
        out["korekta zależna od poziomu prognozy (30 dni)"] = None
    rs = []
    for hh in range(INS.PV_HORIZONS):
        rs += [a / f for age, f, a in ins._pv_pairs_dated(hh, issued) if age <= 14 and f > 0]   # noqa: SLF001
    out["korekta wspólna dla horyzontów (14 dni)"] = raw * _clamp(statistics.median(rs)) if len(rs) >= 2 * INS.PV_MODEL_MIN_DAYS else None
    return out


def run_pv_backtest(data: dict, days: int = 45) -> dict:
    ins = _make_ins(data)
    fc = ins.fc
    dated = sorted(d for d in (_d(k) for k in fc) if d is not None)
    if len(dated) < 8:
        return {"error": "za mało dni z prognozami PV (min. 8)", "days_in_file": len(dated)}
    last = dated[-1]
    cand = [d for d in dated if d < last and INS._f(fc[d.isoformat()].get("pv_act")) is not None][-days:]    # noqa: SLF001
    by_h: dict[int, dict[str, Stat]] = {h: {} for h in range(INS.PV_HORIZONS)}
    src_stats: dict[str, Stat] = {}
    shape_raw: list[float] = []
    shape_fix: list[float] = []
    limited = 0
    for D in cand:
        rec = fc[D.isoformat()]
        act = INS._f(rec.get("pv_act"))                                             # noqa: SLF001
        lim = INS._f(rec.get("pv_lim"))                                             # noqa: SLF001
        if act is None:
            continue
        if lim is not None and lim > INS.PV_DAY_LIMITED_SHARE:
            limited += 1                       # PV było ucięte (bateria pełna): wynik nie mówi nic o prognozie
            continue
        for h in range(INS.PV_HORIZONS):
            raw = _raw_fc(rec, h)
            if raw is None or raw < INS.PV_CORR_MIN_FC:
                continue
            T = D - timedelta(days=h)
            ins._pv_tune_cache = {}                                                 # noqa: SLF001
            res = {"surowa prognoza": raw}
            adj = INS._f((rec.get("pv_adj_by_h") or {}).get(str(h)))                # noqa: SLF001
            if adj is not None:
                res["to, co EMS pokazał (po korekcie)"] = adj
            try:
                res["korekta dzisiejszym kodem"] = raw * ins.pv_horizon_factor(h, T)[0]
            except Exception:  # noqa: BLE001
                res["korekta dzisiejszym kodem"] = None
            res.update(_ratio_variants(ins, h, T, raw))
            for name, p in res.items():
                by_h[h].setdefault(name, Stat()).add(p, act)
        src = rec.get("pv_src")
        if isinstance(src, dict) and len(src) >= 2:
            vals = {k: INS._f(v) for k, v in src.items()}                           # noqa: SLF001
            vals = {k: v for k, v in vals.items() if v is not None}
            if len(vals) >= 2 and act >= 1.0:
                for k, v in vals.items():
                    src_stats.setdefault(f"źródło: {k}", Stat()).add(v, act)
                src_stats.setdefault("średnia źródeł", Stat()).add(sum(vals.values()) / len(vals), act)
                w = ins.pv_source_weights(D)
                ws = {k: w[k] for k in vals if k in w}
                if len(ws) >= 2:
                    src_stats.setdefault("średnia ważona błędem z 14 dni", Stat()).add(
                        sum(vals[k] * ws[k] for k in ws) / sum(ws.values()), act)
        fh = rec.get("pv_fc_h")
        bs = ins._buckets(D.isoformat())                                            # noqa: SLF001
        if isinstance(fh, list) and len(fh) == 24 and all(b is not None for b in bs):
            f = [INS._f(x) or 0.0 for x in fh]                                      # noqa: SLF001
            a = [b[INS.PV] for b in bs]
            if sum(f) > 0.5 and sum(a) > 0.5:
                shape, nd = ins.pv_shape(D)
                if nd >= INS.PV_MODEL_MIN_DAYS:
                    g = [x * s for x, s in zip(f, shape)]
                    k1, k2 = sum(a) / sum(f), sum(a) / max(1e-9, sum(g))                   # ta sama suma doby: mierzę sam kształt
                    shape_raw.append(sum(abs(x * k1 - y) for x, y in zip(f, a)))
                    shape_fix.append(sum(abs(x * k2 - y) for x, y in zip(g, a)))
    return {
        "n_days": len(cand) - limited,
        "limited_days_skipped": limited,
        "from": cand[0].isoformat() if cand else None,
        "to": cand[-1].isoformat() if cand else None,
        "by_horizon": {h: {k: v.summary() for k, v in d.items()} for h, d in by_h.items() if d},
        "sources": {k: v.summary() for k, v in src_stats.items()},
        "shape_hourly_misplaced_kwh": {
            "surowy kształt": round(sum(shape_raw) / len(shape_raw), 3) if shape_raw else None,
            "z korektą kształtu": round(sum(shape_fix) / len(shape_fix), 3) if shape_fix else None,
            "n": len(shape_raw)},
    }


def report_pv(res: dict) -> str:
    if res.get("error"):
        return f"\nPV: {res['error']}"
    out = [f"\n=== PROGNOZA PV, {res['n_days']} dni: {res['from']} … {res['to']} "
           f"(pominięto {res['limited_days_skipped']} dni z ucięciem produkcji) ==="]
    for h, rows in res["by_horizon"].items():
        title = "Dziś (prognoza z rana)" if h == 0 else f"Prognoza wydana {h} {'dzień' if h == 1 else 'dni'} wcześniej"
        order = sorted(rows.items(), key=lambda kv: (kv[1].get("mae") is None, kv[1].get("mae", 0)))
        out.append(_table(title, order))
    if res["sources"]:
        order = sorted(res["sources"].items(), key=lambda kv: (kv[1].get("mae") is None, kv[1].get("mae", 0)))
        out.append(_table("Źródła prognozy na dziś", order))
    sh = res["shape_hourly_misplaced_kwh"]
    if sh["n"]:
        out.append(f"\nKształt godzinowy ({sh['n']} dni, ta sama suma doby): średnio {sh['surowy kształt']} kWh źle ułożone "
                   f"w godzinach, po korekcie kształtu {sh['z korektą kształtu']} kWh.")
    return "\n".join(out)


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Backtest prognoz EMS komp-dec na własnej historii.")
    ap.add_argument("--export", help="plik pobrany z karty EMS (Ustawienia → Kopie i profile → Dane do analizy prognoz)")
    ap.add_argument("--load", help="plik .storage/bms_komp_dec_load_history (prognoza zużycia)")
    ap.add_argument("--insights", help="plik .storage/bms_komp_dec_insights (prognoza PV)")
    ap.add_argument("--days", type=int, default=30, help="ile ostatnich dni ocenić (domyślnie 30)")
    ap.add_argument("--no-tune", action="store_true", help="bez codziennego samostrojenia zużycia (szybciej, mniej wiernie)")
    ap.add_argument("--models", default=",".join(MODELS), help="modele zużycia: classic,learned,mixed")
    ap.add_argument("--json", help="zapisz wynik także jako JSON")
    a = ap.parse_args(argv)
    if not a.export and not a.load and not a.insights:
        ap.error("podaj --export albo --load i/lub --insights")
    result: dict = {}
    try:
        load_data: dict | None = None
        pv_data: dict | None = None
        if a.export:
            doc = load_storage(a.export)
            if doc.get("format") != "bms_komp_dec_forecast_export":
                raise ValueError(f"{a.export}: to nie jest plik z karty EMS (brak znacznika formatu)")
            load_data, pv_data = doc.get("load") or None, doc.get("insights") or None
        if a.load:
            load_data = load_storage(a.load)
        if a.insights:
            pv_data = load_storage(a.insights)
        if load_data:
            models = tuple(m for m in a.models.split(",") if m in MODELS) or MODELS
            data = load_data

            def prog(i, n):
                if i % 5 == 0 or i == n:
                    print(f"  zużycie: dzień {i}/{n}", file=sys.stderr, flush=True)
            result["load"] = run_load_backtest(data, a.days, not a.no_tune, models, prog)
            print(report_load(result["load"]))
        if pv_data:
            result["pv"] = run_pv_backtest(pv_data, a.days)
            print(report_pv(result["pv"]))
        if not result:
            print("Plik nie zawiera danych do oceny (ani zużycia, ani prognoz PV).", file=sys.stderr)
            return 2
    except (OSError, ValueError) as err:
        print(f"Błąd: {err}", file=sys.stderr)
        return 2
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nZapisano {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
