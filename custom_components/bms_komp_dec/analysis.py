"""Analizy dla strony „Analizy i narzędzia”: porównanie taryf na własnym poborze (11) i symulacja roczna / zwrot z inwestycji (12).

Wszystko to SZACUNKI z godzinowych koszyków i dziennych kosztów Insights (a nie z faktur): bez opłat stałych,
bez zmiany zachowania EMS przy innej taryfie."""
from __future__ import annotations


from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from .tariff import TariffProfile, parse_peaks

_LOAD, _PV, _IMP, _EXP, _BCH, _BDIS, _BUY_S, _BUY_T, _SELL_S, _SELL_T, _SOC = range(11)
MIN_DAYS_SIM = 3
# Udział miesiąca w rocznej produkcji PV w Polsce (typowo, instalacja południowa): styczeń–grudzień, suma 100 %.
PV_MONTH_SHARE = (2.5, 4.5, 8.0, 11.0, 13.5, 14.0, 14.5, 12.0, 8.5, 5.5, 3.5, 2.0)
FULL_YEAR_DAYS = 330


def _f(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


# górne granice ustawień analiz: cena zł/kWh, nakład zł
_CFG_MAX = {"g11": 20.0, "dyn_markup": 20.0, "invest_pv": 5_000_000.0, "invest_batt": 5_000_000.0, "batt_zl_kwh": 100_000.0}


def clean_cfg(raw: dict | None) -> dict[str, Any]:
    """Ustawienia użytkownika (ceny alternatyw, nakłady) — tylko poprawne liczby."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    for k in ("g11", "invest_pv", "invest_batt", "dyn_markup", "batt_zl_kwh"):
        v = _f(raw.get(k))
        if v is not None and 0 <= v <= _CFG_MAX[k]:      # absurdalne wartości (1e308, inf) odrzucamy zamiast liczyć z nimi
            out[k] = round(v, 4)
    z = raw.get("zone")
    if isinstance(z, dict):
        peak, off = _f(z.get("peak")), _f(z.get("off"))
        if peak is not None and off is not None and 0 < peak <= _CFG_MAX["g11"] and 0 < off <= _CFG_MAX["g11"]:
            txt = str(z.get("windows") or "6-13,15-22")
            peaks, err = parse_peaks(txt)
            if err is None:
                out["zone"] = {"peak": round(peak, 4), "off": round(off, 4), "windows": txt,
                               "weekend_offpeak": bool(z.get("weekend_offpeak", True)),
                               "holiday_offpeak": bool(z.get("holiday_offpeak", True))}
    return out


# Ceny orientacyjne (brutto, zł/kWh) — żeby porównania działały od razu; Ty wpisujesz swoje, a strefowa i dynamiczna liczą się z Twoich danych.
DEFAULT_G11 = 1.10     # PGE G11 2026, cena końcowa brutto (energia + dystrybucja + opłaty zmienne + akcyza + VAT)
DEFAULT_ZONE = {"peak": 1.25, "off": 0.61, "windows": "6-13,15-22", "weekend_offpeak": True, "holiday_offpeak": True}


def with_defaults(cfg: dict | None, auto: dict | None = None) -> tuple[dict[str, Any], list[str]]:
    """Ustawienia do porównań: wpisane przez Ciebie > wyliczone z Twoich danych > ceny orientacyjne.
    Zwraca (ustawienia, lista kluczy wziętych z cen orientacyjnych) — panel pokazuje wtedy ostrzeżenie „ustaw swoje”."""
    eff = {**(auto or {}), **clean_cfg(cfg)}
    assumed: list[str] = []
    if "g11" not in eff:
        eff["g11"] = DEFAULT_G11
        assumed.append("g11")
    if "zone" not in eff:
        eff["zone"] = dict(DEFAULT_ZONE)
        assumed.append("zone")
    return eff, assumed


def auto_cfg(buckets_by_day: dict[str, list], peaks_txt: str, weekend_offpeak: bool = True, holiday_offpeak: bool = True,
             min_hours: int = 48) -> dict[str, Any]:
    """Stawki do porównania taryf wyliczone z Twoich danych, gdy ich nie wpisałeś: strefowa (mediana ceny zakupu w godzinach
    szczytu i poza nim wg okien z konfiguracji) i narzut dynamicznej (mediana: cena zakupu − cena sprzedaży/RCE).
    G11 i nakładów nie da się odgadnąć z danych — te zostają do wpisania. Za mało danych → pole pomijamy."""
    out: dict[str, Any] = {}
    peaks, err = parse_peaks(peaks_txt or "")
    pk: list[float] = []
    off: list[float] = []
    mk: list[float] = []
    prof = TariffProfile(peaks or (), weekend_offpeak, holiday_offpeak) if peaks and err is None else None
    for k, bs in buckets_by_day.items():
        try:
            d = date.fromisoformat(k)
        except ValueError:
            continue
        for h, b in enumerate(bs or []):
            if b is None or not b[_BUY_T] or b[_BUY_T] < 1800:
                continue
            buy = _f(b[_BUY_S] / b[_BUY_T])
            if buy is None or buy <= 0:
                continue
            if prof is not None:
                (pk if prof.is_peak(datetime(d.year, d.month, d.day, h)) else off).append(buy)
            sell = _f(b[_SELL_S] / b[_SELL_T]) if b[_SELL_T] and b[_SELL_T] >= 1800 else None
            if sell is not None:
                mk.append(buy - max(0.0, sell))
    if prof is not None and len(pk) >= 12 and len(off) >= 12:
        p, o = median(pk), median(off)
        if 0 < o < p <= _CFG_MAX["g11"]:
            out["zone"] = {"peak": round(p, 4), "off": round(o, 4), "windows": peaks_txt,
                           "weekend_offpeak": bool(weekend_offpeak), "holiday_offpeak": bool(holiday_offpeak)}
    if len(mk) >= min_hours:
        m = median(mk)
        if 0 <= m <= _CFG_MAX["dyn_markup"]:
            out["dyn_markup"] = round(m, 4)
    return out


def tariff_compare(buckets_by_day: dict[str, list], cfg: dict, today: date, days: int = 30) -> dict[str, Any]:
    """Ile zapłaciłbyś za TEN SAM pobór z sieci (godzina po godzinie) przy innej taryfie."""
    cfg = clean_cfg(cfg)
    keys = [(today - timedelta(days=i)).isoformat() for i in range(days, 0, -1)]
    keys = [k for k in keys if k in buckets_by_day and any(x is not None for x in buckets_by_day[k])]
    n_days = len(keys)
    imp_total = actual = 0.0
    alt = {"g11": 0.0, "zone": 0.0, "g12": 0.0, "dyn": 0.0, "top": 0.0, "low": 0.0}
    zprof = g12prof = None
    z = cfg.get("zone")
    if z:
        zprof = TariffProfile(parse_peaks(z["windows"])[0] or (), z["weekend_offpeak"], z["holiday_offpeak"])
        if z["weekend_offpeak"] or z["holiday_offpeak"]:      # G12 „zwykła”: weekendy i święta bez obniżki (G12w ma je tanie)
            g12prof = TariffProfile(parse_peaks(z["windows"])[0] or (), False, False)
    dyn_ok = dyn_n = 0
    for k in keys:
        d = date.fromisoformat(k)
        prices = sorted(p for p in (_f(b[_BUY_S] / b[_BUY_T]) if b is not None and b[_BUY_T] else None
                                    for b in buckets_by_day[k]) if p is not None)
        n6 = min(6, len(prices))
        top_p = sum(prices[-n6:]) / n6 if n6 else None
        low_p = sum(prices[:n6]) / n6 if n6 else None
        for h, b in enumerate(buckets_by_day[k]):
            if b is None or b[_IMP] <= 0:
                continue
            imp = b[_IMP]
            buy = _f(b[_BUY_S] / b[_BUY_T]) if b[_BUY_T] else None
            if buy is None:
                continue
            imp_total += imp
            actual += imp * buy
            alt["top"] += imp * (top_p if top_p is not None else buy)
            alt["low"] += imp * (low_p if low_p is not None else buy)
            if "g11" in cfg:
                alt["g11"] += imp * cfg["g11"]
            if zprof is not None:
                alt["zone"] += imp * (z["peak"] if zprof.is_peak(datetime(d.year, d.month, d.day, h)) else z["off"])
            if g12prof is not None:
                alt["g12"] += imp * (z["peak"] if g12prof.is_peak(datetime(d.year, d.month, d.day, h)) else z["off"])
            if "dyn_markup" in cfg:
                rce = _f(b[_SELL_S] / b[_SELL_T]) if b[_SELL_T] else None
                dyn_n += 1
                if rce is not None:
                    dyn_ok += 1
                    alt["dyn"] += imp * (max(0.0, rce) + cfg["dyn_markup"])
                else:
                    alt["dyn"] += imp * buy
    scale = 30.0 / n_days if n_days else 0.0
    rows = [{"key": "actual", "name": "Twoja obecna taryfa (rzeczywiste ceny)", "cost": round(actual, 2), "diff": 0.0}]
    if "g11" in cfg:
        rows.append({"key": "g11", "name": f"Jedna stawka (G11) {cfg['g11']:.2f} zł/kWh", "cost": round(alt["g11"], 2),
                     "diff": round(alt["g11"] - actual, 2)})
    if zprof is not None:
        rows.append({"key": "zone", "name": f"{'G12w' if (z['weekend_offpeak'] or z['holiday_offpeak']) else 'G12'} / strefowa: szczyt {z['peak']:.2f} / poza {z['off']:.2f} zł/kWh ({z['windows']})",
                     "cost": round(alt["zone"], 2), "diff": round(alt["zone"] - actual, 2)})
    if g12prof is not None:
        rows.append({"key": "g12", "name": f"G12: szczyt {z['peak']:.2f} / poza {z['off']:.2f} zł/kWh, weekendy bez obniżki",
                     "cost": round(alt["g12"], 2), "diff": round(alt["g12"] - actual, 2)})
    if "dyn_markup" in cfg and dyn_n and dyn_ok / dyn_n >= 0.8:
        rows.append({"key": "dyn", "name": f"Dynamiczna: giełda (RCE) + {cfg['dyn_markup']:.2f} zł/kWh", "cost": round(alt["dyn"], 2),
                     "diff": round(alt["dyn"] - actual, 2)})
    best = min(rows, key=lambda r: r["cost"]) if len(rows) > 1 else None
    if imp_total > 0:   # scenariusze „co by było, gdyby” — nie są taryfą do wyboru, więc poza `best`
        rows.append({"key": "top", "name": "Gdyby cały pobór wypadał w 6 najdroższych godzinach doby",
                     "cost": round(alt["top"], 2), "diff": round(alt["top"] - actual, 2), "what_if": True})
        rows.append({"key": "low", "name": "Gdyby cały pobór wypadał w 6 najtańszych godzinach doby",
                     "cost": round(alt["low"], 2), "diff": round(alt["low"] - actual, 2), "what_if": True})
    for r in rows:
        r["per_month"] = round(r["cost"] * scale, 2)
        r["diff_month"] = round(r["diff"] * scale, 2)
    return {"days": n_days, "import_kwh": round(imp_total, 1), "rows": rows,
            "best": best["key"] if best and best["key"] != "actual" else None, "cfg": cfg,
            "note": "Szacunek: ten sam pobór z sieci co do godziny; bez opłat stałych i bez zmiany zachowania EMS przy innej taryfie."}


def plain_house(buckets_by_day: dict[str, list], cfg: dict, today: date, days: int = 30) -> dict[str, Any] | None:
    """„Zwykły dom”: ile kosztowałoby CAŁE Twoje zużycie (godzina po godzinie), gdybyś nie miał PV ani baterii i płacił wg
    G11, G12, G12w albo dynamicznej — obok tego, ile naprawdę płacisz z PV, baterią i EMS (zakup − sprzedaż)."""
    cfg = clean_cfg(cfg)
    keys = [(today - timedelta(days=i)).isoformat() for i in range(days, 0, -1)]
    keys = [k for k in keys if k in buckets_by_day and any(x is not None for x in buckets_by_day[k])]
    if not keys:
        return None
    z = cfg.get("zone")
    peaks = (parse_peaks(z["windows"])[0] or ()) if z else ()
    g12 = TariffProfile(peaks, False, False) if z else None
    g12w = TariffProfile(peaks, True, True) if z else None
    cost = {"g11": 0.0, "g12": 0.0, "g12w": 0.0, "real": 0.0, "dyn": 0.0}
    load_total = net = 0.0
    dyn_ok = dyn_n = 0
    for k in keys:
        d = date.fromisoformat(k)
        for h, b in enumerate(buckets_by_day[k]):
            if b is None:
                continue
            load = max(0.0, b[_LOAD])
            buy = _f(b[_BUY_S] / b[_BUY_T]) if b[_BUY_T] else None
            sell = _f(b[_SELL_S] / b[_SELL_T]) if b[_SELL_T] else None
            if buy is None or load <= 0 and b[_IMP] <= 0 and b[_EXP] <= 0:
                continue
            load_total += load
            net += b[_IMP] * buy - b[_EXP] * (sell if sell is not None else 0.0)
            cost["real"] += load * buy
            if "g11" in cfg:
                cost["g11"] += load * cfg["g11"]
            if z:
                t = datetime(d.year, d.month, d.day, h)
                cost["g12"] += load * (z["peak"] if g12.is_peak(t) else z["off"])
                cost["g12w"] += load * (z["peak"] if g12w.is_peak(t) else z["off"])
            if "dyn_markup" in cfg:
                dyn_n += 1
                if sell is not None:
                    dyn_ok += 1
                    cost["dyn"] += load * (max(0.0, sell) + cfg["dyn_markup"])
                else:
                    cost["dyn"] += load * buy
    if load_total <= 0.5:
        return None
    scale = 30.0 / len(keys)
    rows = []
    if "g11" in cfg:
        rows.append(("g11", f"Taryfa jednostrefowa G11 ({cfg['g11']:.2f} zł/kWh)", cost["g11"]))
    if z:
        rows.append(("g12", f"G12: szczyt {z['peak']:.2f} / poza {z['off']:.2f} zł/kWh", cost["g12"]))
        rows.append(("g12w", "G12w: to samo, weekendy i święta tanie", cost["g12w"]))
    if "dyn_markup" in cfg and dyn_n and dyn_ok / dyn_n >= 0.8:
        rows.append(("dyn", f"Dynamiczna: giełda (RCE) + {cfg['dyn_markup']:.2f} zł/kWh", cost["dyn"]))
    rows.append(("real", "Twoja obecna taryfa (rzeczywiste ceny)", cost["real"]))
    out_rows = [{"key": k, "name": n, "cost": round(c, 2), "per_month": round(c * scale, 2),
                 "saving": round(c - net, 2), "saving_month": round((c - net) * scale, 2)} for k, n, c in rows]
    return {"days": len(keys), "load_kwh": round(load_total, 1), "actual": round(net, 2), "actual_month": round(net * scale, 2),
            "rows": out_rows, "best_plain": min(out_rows, key=lambda r: r["cost"])["key"],
            "note": "Szacunek z godzinowych cen i zużycia; bez opłat stałych i dystrybucyjnych. „Zysk” = ile mniej płacisz niż zwykły dom bez PV i baterii."}


MIN_HOURS_NEG = 20            # doba z co najmniej tyloma godzinami danych (jak „pełna doba” w Insights)


def neg_price_day(buckets: list) -> dict[str, float] | None:
    """Godziny z UJEMNĄ ceną sprzedaży / zakupu w jednej dobie (z godzinowych koszyków; tylko prawdziwe ceny godziny).

    sell_cost  — ile realnie dopłacono za eksport w tych godzinach (kWh × |cena|);
    buy_gain   — ile „zarobiono” na poborze z sieci przy ujemnej cenie zakupu;
    nobat_sell_cost / nopv_buy_gain — to samo w scenariuszach symulacji „Samo PV” i „Bez PV” (tłumaczą, czemu
    „Samo PV” może wyjść drożej niż „Bez PV”). None, gdy doba ma za mało danych."""
    out = {"hours": 0, "sell_h": 0, "sell_kwh": 0.0, "sell_cost": 0.0, "buy_h": 0, "buy_kwh": 0.0, "buy_gain": 0.0,
           "nobat_sell_cost": 0.0, "nopv_buy_gain": 0.0}
    for b in buckets:
        if b is None or len(b) < 10:
            continue
        out["hours"] += 1
        buy = b[_BUY_S] / b[_BUY_T] if b[_BUY_T] > 0 else None
        sell = b[_SELL_S] / b[_SELL_T] if b[_SELL_T] > 0 else None
        load, pv = max(0.0, b[_LOAD]), max(0.0, b[_PV])
        if sell is not None and sell < 0:
            out["sell_h"] += 1
            out["sell_kwh"] += max(0.0, b[_EXP])
            out["sell_cost"] += max(0.0, b[_EXP]) * -sell
            out["nobat_sell_cost"] += max(0.0, pv - load) * -sell
        if buy is not None and buy < 0:
            out["buy_h"] += 1
            out["buy_kwh"] += max(0.0, b[_IMP])
            out["buy_gain"] += max(0.0, b[_IMP]) * -buy
            out["nopv_buy_gain"] += load * -buy
    return out if out["hours"] >= MIN_HOURS_NEG else None


def neg_summary(days_buckets: dict[str, list]) -> dict[str, Any] | None:
    """Suma ujemnych cen z wielu dób (klucz = data) + przeliczenie na rok. None, gdy brak pełnych dób."""
    rows = [r for r in (neg_price_day(b) for _k, b in sorted(days_buckets.items())) if r is not None]
    if not rows:
        return None
    m = len(rows)
    tot = {k: sum(r[k] for r in rows) for k in rows[0]}
    k = 365.0 / m
    return {
        "days": m, "sell_days": sum(1 for r in rows if r["sell_h"] > 0), "buy_days": sum(1 for r in rows if r["buy_h"] > 0),
        "sell_h": int(tot["sell_h"]), "sell_kwh": round(tot["sell_kwh"], 2), "sell_cost": round(tot["sell_cost"], 2),
        "buy_h": int(tot["buy_h"]), "buy_kwh": round(tot["buy_kwh"], 2), "buy_gain": round(tot["buy_gain"], 2),
        "nobat_sell_cost": round(tot["nobat_sell_cost"], 2), "nopv_buy_gain": round(tot["nopv_buy_gain"], 2),
        "sell_cost_year": round(tot["sell_cost"] * k, 2), "extrapolated": m < FULL_YEAR_DAYS,
    }


def year_sim(insight_days: dict[str, dict], cfg: dict, avg_buy: float | None) -> dict[str, Any] | None:
    """Cztery scenariusze kosztu energii na pełnych dobach: bez PV i baterii / samo PV / PV + bateria bez planera / z EMS.

    Wynik skalowany do roku; gdy danych jest mało, zaznaczamy, że to ekstrapolacja (sezonowość!)."""
    cfg = clean_cfg(cfg)
    rows = [r for k, r in sorted(insight_days.items()) if isinstance(r, dict) and r.get("complete")]
    n = len(rows)
    if n < MIN_DAYS_SIM:
        return None
    nopv = 0.0
    keys_ok = [k for k, r in sorted(insight_days.items()) if isinstance(r, dict) and r.get("complete")]
    for r in rows:
        v = _f(r.get("nopv"))
        if v is None:
            load = _f(r.get("load_kwh")) or 0.0
            v = load * avg_buy if avg_buy else None
        if v is None:
            return None
        nopv += v
    nobat = sum(_f(r.get("nobat")) or 0.0 for r in rows)
    simple = sum(_f(r.get("simple")) or 0.0 for r in rows)
    actual = sum(_f(r.get("actual")) or 0.0 for r in rows)
    k = 365.0 / n
    # PV ma silną sezonowość (grudzień ≈ 2 % rocznej produkcji, czerwiec ≈ 14 %), więc oszczędność z PV skalujemy wagą miesięcy
    # pokrytych danymi, a nie liniowo „× 365/dni”. Zużycie, bateria i EMS zostają liniowe.
    cov = 0.0
    for key in keys_ok:
        try:
            d = date.fromisoformat(key)
        except ValueError:
            continue
        dim = (date(d.year + (d.month == 12), d.month % 12 + 1, 1) - date(d.year, d.month, 1)).days
        cov += PV_MONTH_SHARE[d.month - 1] / 100.0 / dim
    pv_period = nopv - nobat
    pv_year = pv_period / cov if cov >= 0.01 and len(keys_ok) == n else pv_period * k
    batt_year = (nobat - simple) * k
    ems_year = (simple - actual) * k
    nopv_year = nopv * k
    nobat_year = nopv_year - pv_year
    simple_year = nobat_year - batt_year
    actual_year = simple_year - ems_year
    sc = [
        {"key": "nopv", "name": "Bez PV i bez baterii", "period": nopv, "year": nopv_year},
        {"key": "nobat", "name": "Samo PV (bez baterii)", "period": nobat, "year": nobat_year},
        {"key": "simple", "name": "PV + bateria, prosta strategia (bez planera)", "period": simple, "year": simple_year},
        {"key": "ems", "name": "PV + bateria + EMS (rzeczywiście)", "period": actual, "year": actual_year},
    ]
    for s_ in sc:
        s_["period"] = round(s_["period"], 2)
        s_["year"] = round(s_["year"], 2)
    total_year = pv_year + batt_year + ems_year
    out: dict[str, Any] = {
        "days": n, "scenarios": sc, "extrapolated": n < FULL_YEAR_DAYS,
        "savings_year": {"pv": round(pv_year, 2), "battery": round(batt_year, 2), "ems": round(ems_year, 2),
                         "total": round(total_year, 2)},
        "cfg": cfg,
        "note": ("Szacunek z danych godzinowych: " + (f"{n} dób, wynik przeliczony na rok; oszczędność z PV ważona porą roku (grudzień daje ok. 2 % rocznej produkcji), zużycie, bateria i EMS liniowo: sezonowość nadal może zmienić wynik."
                                                          if n < FULL_YEAR_DAYS else f"{n} dób.")),
    }
    pay: dict[str, Any] = {}
    ip, ib = cfg.get("invest_pv"), cfg.get("invest_batt")
    if ip and pv_year > 0:
        pay["pv_years"] = round(ip / pv_year, 1)
    if ib and (batt_year + ems_year) > 0:
        pay["battery_years"] = round(ib / (batt_year + ems_year), 1)
    if ip and ib and total_year > 0:
        pay["total_years"] = round((ip + ib) / total_year, 1)
    if pay:
        out["payback"] = pay
    return out


BATT_EXTRAS = (5.0, 10.0)      # o ile kWh większą baterię sprawdzamy
BATT_MIN_DAYS = 5


def battery_size(buckets_by_day: dict[str, list], params: dict, cfg: dict, day_costs_fn, soc0_fn=None,
                 extras: tuple = BATT_EXTRAS) -> dict[str, Any] | None:
    """Ile więcej zaoszczędziłbyś z większą baterią: ta sama doba godzina po godzinie, prosta strategia (bateria ładuje się
    z nadwyżki PV i rozładowuje na dom, bez planera) dla obecnej pojemności i powiększonej o `extras` kWh.

    To dolna granica: EMS z arbitrażem cenowym może zyskać więcej, a prosta strategia nie zna cen. Wynik skalowany do roku
    (przy mniej niż roku danych to ekstrapolacja). `day_costs_fn` to insights.day_costs (przekazane, żeby moduł został czysty)."""
    cfg = clean_cfg(cfg)
    try:
        cap = float(params.get("cap", 10.0))
        base_kw = dict(eff=float(params.get("eff", 0.9)), floor_pct=float(params.get("floor", 10.0)),
                       max_chg_kw=float(params.get("max_chg_kw", 5.0)), max_dis_kw=float(params.get("max_dis_kw", 5.0)))
    except (TypeError, ValueError):
        return None
    if cap <= 0:
        return None
    sums = {e: 0.0 for e in extras}
    n = 0
    for k in sorted(buckets_by_day):
        b = buckets_by_day[k]
        if not b or not any(x is not None for x in b):
            continue
        soc0 = soc0_fn(k) if soc0_fn else None
        try:
            base = day_costs_fn(b, cap_kwh=cap, soc0=soc0, **base_kw)
            if not base or not base.get("complete"):
                continue
            alt = {e: day_costs_fn(b, cap_kwh=cap + e, soc0=soc0, **base_kw) for e in extras}
        except Exception:  # noqa: BLE001
            continue
        if any(a is None for a in alt.values()):
            continue
        n += 1
        for e in extras:
            sums[e] += base["simple"] - alt[e]["simple"]
    if n < BATT_MIN_DAYS:
        return None
    scale = 365.0 / n
    price = cfg.get("batt_zl_kwh")
    rows = []
    for e in extras:
        year = sums[e] * scale
        row = {"extra_kwh": e, "cap_kwh": round(cap + e, 1), "saving_period": round(sums[e], 2), "saving_year": round(year, 2)}
        if price and year > 0:
            row["payback_years"] = round(price * e / year, 1)
        rows.append(row)
    return {"days": n, "cap_kwh": round(cap, 1), "rows": rows, "extrapolated": n < FULL_YEAR_DAYS,
            "note": ("Dolna granica: prosta strategia bez planera i bez arbitrażu cenowego; EMS może zyskać z większej baterii więcej. "
                     + (f"{n} dób, wynik przeliczony na rok — sezonowość może go mocno zmienić." if n < FULL_YEAR_DAYS else f"{n} dób."))}


def tariff_rank(buckets_by_day: dict[str, list], today: date, days: int = 30, current: str | None = None) -> dict[str, Any] | None:
    """Ranking WSZYSTKICH gotowych taryf (tariff_presets) na Twoim poborze z sieci godzina po godzinie.

    Strefowe: pobór × cena strefy z godziny; dynamiczne: pobór × (a × RCE z godziny + b). Bez opłat stałych (zł/mies.), które
    różnią się między taryfami, i bez zmiany zachowania EMS — to szacunek do porównania, nie wycena z faktury."""
    from . import tariff_presets as tp
    from .tariff import profile_from_config
    keys = [(today - timedelta(days=i)).isoformat() for i in range(days, 0, -1)]
    keys = [k for k in keys if k in buckets_by_day and any(x is not None for x in buckets_by_day[k])]
    if not keys:
        return None
    hours: list[tuple[datetime, float, float | None]] = []      # (godzina, pobór kWh, cena sprzedaży/RCE)
    imp_total = 0.0
    sell_ok = 0
    for k in keys:
        d = date.fromisoformat(k)
        for h, b in enumerate(buckets_by_day[k]):
            if b is None or b[_IMP] <= 0:
                continue
            rce = _f(b[_SELL_S] / b[_SELL_T]) if b[_SELL_T] and b[_SELL_T] >= 1800 else None
            sell_ok += rce is not None
            hours.append((datetime(d.year, d.month, d.day, h), b[_IMP], rce))
            imp_total += b[_IMP]
    if imp_total < 1.0:
        return None
    scale = 30.0 / len(keys)
    prices = [r for _t, _i, r in hours if r is not None]
    # RCE z Twoich danych musi być zmienne w czasie (przy stałej cenie sprzedaży wycena dynamiczna byłaby bez sensu)
    dyn_ok = sell_ok / len(hours) >= 0.8 and bool(prices) and max(prices) - min(prices) >= 0.05
    rows = []
    for key in tp.PRESETS:
        v = tp.get(key, today)                       # ceny obowiązujące dziś (od 2027 nowe)
        if v.get("dynamic"):
            if not dyn_ok:
                continue
            fit = tp.dynamic_fit({"tariff_preset": key}, today)
            cost = sum(imp * (fit["a"] * max(0.0, rce if rce is not None else 0.0) + fit["b"][t.hour]) for t, imp, rce in hours)
            kind = "dynamiczna (szacunek z RCE)"
        else:
            prof = profile_from_config({"tariff_preset": key})
            cost = sum(imp * (v["peak"] if prof.is_peak(t) else v["off"]) for t, imp, _r in hours)
            kind = "strefowa" if v["peak"] != v["off"] else "jednostrefowa"
        rows.append({"key": key, "name": v["label"], "kind": kind, "cost": round(cost, 2), "per_month": round(cost * scale, 2),
                     "avg": round(cost / imp_total, 3), "current": key == current})
    rows.sort(key=lambda r: r["cost"])
    return {"days": len(keys), "import_kwh": round(imp_total, 1), "rows": rows, "best": rows[0]["key"] if rows else None,
            "dynamic_included": dyn_ok,
            "note": ("Szacunek: ten sam pobór z sieci co do godziny, ceny końcowe brutto z listy taryf; bez opłat stałych (różnią się między taryfami) "
                     "i bez zmiany zachowania EMS (przy innej taryfie planer ładowałby inaczej, więc zysk może być większy). "
                     + ("" if dyn_ok else "Taryfy dynamiczne pominięte: za mało godzin ze zmienną ceną RCE."))}
