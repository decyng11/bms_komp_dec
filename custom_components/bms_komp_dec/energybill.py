"""Rachunek za prąd w okresie rozliczeniowym operatora (nie w miesiącu kalendarzowym).

Czyste funkcje (bez Home Assistanta). Wszystko konfigurujesz sam: dzień i długość okresu, daty odczytów licznika, przedziały cenowe
(miesiące, dni, godziny), opłaty stałe, VAT, rozliczenie energii oddanej (net-billing z depozytem albo net-metering z magazynem)
i bilansowanie godzinowe. EMS nie zawiera żadnej taryfy — ceny wpisujesz z własnej faktury; bez przedziałów liczymy po cenach
zakupu zapisanych przez EMS. To SYMULACJA: kolejność zaliczania depozytu i zaokrąglenia operatora mogą się nieznacznie różnić.

Dane wejściowe: godziny {"RRRR-MM-DDTHH": [import kWh, eksport kWh, cena zakupu brutto, cena sprzedaży]}."""
from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta
from typing import Any

from .holidays_pl import is_holiday

MODES = ("net_billing", "net_metering", "none")
DAY_KINDS = ("all", "work", "free")
PERIOD_MONTHS = (1, 2, 6, 12)
MAX_ZONES = 12
MAX_READINGS = 60
MAX_PERIODS = 24
PROFILE_DAYS = 14          # ile ostatnich dób uczy prognozę reszty okresu
SIMS = 200                 # symulacje do zakresu prognozy
SIMS_LONG = 40             # dla okresów dłuższych niż 2 miesiące
MIN_PROFILE_DAYS = 2
READING_SNAP_DAYS = 15     # regularna granica bliżej niż tyle dni od odczytu jest pomijana
LOW_Q, HIGH_Q = 0.1, 0.9

DEFAULTS: dict[str, Any] = {
    "start_day": 1, "months": 1, "tariff_start": None, "readings": [],
    "mode": "net_billing", "gross": True, "vat": 23.0, "fixed_month": 0.0, "extra_kwh": 0.0, "start_balance": 0.0,
    "rce": "hourly", "deposit_factor": 1.23, "return_pct": 30.0, "expiry_months": 12, "bank_factor": 0.8,
    "hourly_balance": True, "zones": [],
    "import_entity": "", "export_entity": "", "backfill_sell": 0.25, "compare_import": "", "compare_export": "",
    "fixed_checked": None,
}

# od 1.01.2027 wzrosły opłaty stałe (sieciowa, abonament), a wpisuje je użytkownik: przypominamy do końca marca
FEES_CHANGED = date(2027, 1, 1)
FEES_NOTICE_UNTIL = date(2027, 4, 1)


def fee_notice(cfg: dict | None, today: date) -> bool:
    """Czy przypomnieć o opłatach stałych: rachunek skonfigurowany i ustawień nie zapisano od zmiany stawek."""
    if not cfg or not FEES_CHANGED <= today < FEES_NOTICE_UNTIL:
        return False
    checked = _date(cfg.get("fixed_checked"))
    return checked is None or checked < FEES_CHANGED


def _num(v: Any, lo: float, hi: float, default: float) -> float:
    if isinstance(v, bool):
        return default
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return default
    return min(hi, max(lo, x)) if math.isfinite(x) else default


def _date(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def parse_hours(text: Any) -> set[int] | None:
    """„7-13,16-21”, „22-6” (przez północ), puste = cała doba. Koniec przedziału wyłączony. None = błąd."""
    s = str(text or "").strip().replace(" ", "")
    if not s:
        return set(range(24))
    out: set[int] = set()
    for part in s.split(","):
        a, sep, b = part.partition("-")
        if not sep:
            return None
        try:
            lo, hi = int(a), int(b)
        except ValueError:
            return None
        if not (0 <= lo <= 24 and 0 <= hi <= 24) or lo == hi:
            return None
        h = lo % 24
        while True:
            out.add(h)
            h = (h + 1) % 24
            if h == hi % 24:
                break
    return out


def _list(v: Any) -> list:
    return v if isinstance(v, list) else []


def _clean_zone(z: Any) -> dict[str, Any] | None:
    if not isinstance(z, dict):
        return None
    name = str(z.get("name") or "").strip()[:40]
    if not name or parse_hours(z.get("hours")) is None:
        return None
    months = sorted({int(m) for m in _list(z.get("months")) if str(m).isdigit() and 1 <= int(m) <= 12})
    days = z.get("days") if z.get("days") in DAY_KINDS else "all"
    return {"name": name, "energy": _num(z.get("energy"), 0.0, 100.0, 0.0), "dist": _num(z.get("dist"), 0.0, 100.0, 0.0),
            "months": months if len(months) < 12 else [], "days": days, "hours": str(z.get("hours") or "").replace(" ", "")}


def clean_cfg(raw: Any) -> dict[str, Any]:
    """Odporne na śmieci: nieprawidłowe pola wracają do wartości domyślnych."""
    r = raw if isinstance(raw, dict) else {}
    d = dict(DEFAULTS)
    d["start_day"] = int(_num(r.get("start_day"), 1, 28, 1))
    d["months"] = int(r["months"]) if str(r.get("months")).isdigit() and int(r["months"]) in PERIOD_MONTHS else 1
    d["tariff_start"] = (_date(r.get("tariff_start")) or None) and _date(r.get("tariff_start")).isoformat()
    checked = _date(r.get("fixed_checked"))
    d["fixed_checked"] = checked.isoformat() if checked else None
    rd = sorted({x.isoformat() for x in (_date(v) for v in _list(r.get("readings"))) if x})[-MAX_READINGS:]
    d["readings"] = rd
    d["mode"] = r.get("mode") if r.get("mode") in MODES else "net_billing"
    d["gross"] = bool(r.get("gross", True))
    d["vat"] = _num(r.get("vat"), 0.0, 50.0, 23.0)
    d["fixed_month"] = _num(r.get("fixed_month"), 0.0, 100000.0, 0.0)
    d["extra_kwh"] = _num(r.get("extra_kwh"), 0.0, 100.0, 0.0)
    d["start_balance"] = _num(r.get("start_balance"), 0.0, 10_000_000.0, 0.0)
    d["rce"] = r.get("rce") if r.get("rce") in ("hourly", "monthly") else "hourly"
    d["deposit_factor"] = _num(r.get("deposit_factor"), 0.0, 5.0, 1.23)
    d["return_pct"] = _num(r.get("return_pct"), 0.0, 100.0, 20.0 if d["rce"] == "monthly" else 30.0)
    d["expiry_months"] = int(_num(r.get("expiry_months"), 1, 60, 12))
    d["bank_factor"] = _num(r.get("bank_factor"), 0.0, 5.0, 0.8)
    d["hourly_balance"] = bool(r.get("hourly_balance", True))
    for k in ("import_entity", "export_entity", "compare_import", "compare_export"):
        v = str(r.get(k) or "").strip().lower()[:100]
        d[k] = v if v.startswith("sensor.") and " " not in v else ""
    d["backfill_sell"] = _num(r.get("backfill_sell"), 0.0, 5.0, 0.25)
    zs = [z for z in (_clean_zone(x) for x in _list(r.get("zones"))) if z][:MAX_ZONES]
    d["zones"] = zs
    return d


# ---------------------------------------------------------------- okresy rozliczeniowe
def _boundaries(cfg: dict[str, Any], around: date) -> list[date]:
    anchor = (_date(cfg.get("tariff_start")) or date(around.year, 1, 1)).month if cfg["months"] > 1 else 1
    out: list[date] = []
    for y in range(around.year - 3, around.year + 3):
        for m in range(1, 13):
            if (m - anchor) % cfg["months"] == 0:
                out.append(date(y, m, cfg["start_day"]))
    reads = [x for x in (_date(v) for v in cfg["readings"]) if x]
    out = [b for b in out if not any(abs((b - r).days) <= READING_SNAP_DAYS for r in reads)]
    return sorted(set(out) | set(reads))


def period_bounds(cfg: dict[str, Any], d: date) -> tuple[date, date]:
    """(początek, koniec wyłącznie) okresu zawierającego dzień d."""
    b = _boundaries(cfg, d)
    start = max((x for x in b if x <= d), default=b[0])
    end = min((x for x in b if x > d), default=b[-1])
    return start, end


def period_list(cfg: dict[str, Any], first: date, today: date) -> list[tuple[date, date]]:
    """Kolejne okresy od tego, który zawiera `first`, do bieżącego (najwyżej MAX_PERIODS ostatnich)."""
    out: list[tuple[date, date]] = []
    s, e = period_bounds(cfg, today)
    out.append((s, e))
    while len(out) < MAX_PERIODS and out[0][0] > first:
        ps, pe = period_bounds(cfg, out[0][0] - timedelta(days=1))
        if pe != out[0][0] or ps >= out[0][0]:
            break
        out.insert(0, (ps, pe))
    return out


# ---------------------------------------------------------------- przedziały cenowe
def _zone_rank(z: dict[str, Any]) -> float:
    """Im mniejsza liczba, tym węższy przedział (wygrywa przy nakładaniu)."""
    months = (len(z["months"]) or 12) / 12.0
    days = {"all": 1.0, "work": 0.72, "free": 0.28}[z["days"]]
    return months * days * (len(parse_hours(z["hours"]) or ()) / 24.0)


def zone_for(cfg: dict[str, Any], d: date, hour: int) -> dict[str, Any] | None:
    free = d.weekday() >= 5 or is_holiday(d) or (d.month == 12 and d.day == 24)
    best = None
    for z in cfg["zones"]:
        if z["months"] and d.month not in z["months"]:
            continue
        if (z["days"] == "work" and free) or (z["days"] == "free" and not free):
            continue
        if hour not in (parse_hours(z["hours"]) or ()):
            continue
        if best is None or _zone_rank(z) < _zone_rank(best):
            best = z
    return best


def zone_gaps(cfg: dict[str, Any]) -> list[str]:
    """Które kombinacje (miesiąc, rodzaj dnia, godzina) nie należą do żadnego przedziału — do ostrzeżenia przed zapisem."""
    if not cfg["zones"]:
        return []
    out: list[str] = []
    probe = {"work": date(2026, 1, 7), "free": date(2026, 1, 4)}      # środa i niedziela; miesiąc podmieniamy
    for m in range(1, 13):
        for kind, base in probe.items():
            dd = date(2026, m, 1)
            while dd.weekday() != base.weekday() or is_holiday(dd):
                dd += timedelta(days=1)
            miss = [h for h in range(24) if zone_for(cfg, dd, h) is None]
            if miss:
                out.append(f"{m:02d}, {'dni robocze' if kind == 'work' else 'dni wolne'}: godz. {miss[0]}–{miss[-1] + 1}")
    return out[:6]


# ---------------------------------------------------------------- porównanie z fakturą
MAX_INVOICES = 24


def clean_invoice(raw: Any) -> dict[str, Any] | None:
    """Okres i kWh przepisane z faktury; None, gdy okres albo liczby są błędne (choć jedna z liczb musi być)."""
    r = raw if isinstance(raw, dict) else {}
    d0, d1 = _date(r.get("from")), _date(r.get("to"))
    if not d0 or not d1 or d1 < d0 or (d1 - d0).days > 800:
        return None
    out: dict[str, Any] = {"from": d0.isoformat(), "to": d1.isoformat()}
    if r.get("src") == "pge":
        out["src"] = "pge"                     # faktura pobrana z konta PGE (nie przepisana ręcznie)
    for k in ("import_kwh", "export_kwh"):
        v = r.get(k)
        if v is None or str(v).strip() == "":
            out[k] = None
            continue
        try:
            x = float(str(v).strip().replace(",", "."))
        except ValueError:
            return None
        if not math.isfinite(x) or x < 0 or x > 1e7:
            return None
        out[k] = round(x, 3)
    return None if out["import_kwh"] is None and out["export_kwh"] is None else out


def invoice_compare(hours: dict[str, Any], inv: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Liczniki EMS za okres faktury: surowe i po bilansowaniu godzinowym; różnica = EMS − faktura. Obie daty włącznie."""
    d0, d1 = date.fromisoformat(inv["from"]), date.fromisoformat(inv["to"])
    cur = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()[:13]
    imp = exp = bal_imp = bal_exp = 0.0
    n = 0
    for k, h in hours.items():
        if not (inv["from"] <= k[:10] <= inv["to"]) or k >= cur:
            continue
        rec = _rec(h)
        if rec is None:
            continue
        n += 1
        i, e = rec[0], rec[1]
        imp, exp = imp + i, exp + e
        bal_imp, bal_exp = bal_imp + max(0.0, i - e), bal_exp + max(0.0, e - i)
    today = now.date()
    expected = max(0, (min(d1, today - timedelta(days=1)) - d0).days + 1) * 24 + (now.hour if d0 <= today <= d1 else 0)
    out = dict(inv, hours=n, expected=expected, ems_import=round(imp, 2), ems_export=round(exp, 2),
               bal_import=round(bal_imp, 2), bal_export=round(bal_exp, 2))
    for side, raw, bal in (("import", imp, bal_imp), ("export", exp, bal_exp)):
        ref = inv.get(f"{side}_kwh")
        for tag, val in ((side, raw), (f"bal_{side}", bal)):
            diff = None if ref is None or not n else round(val - ref, 2)
            out[f"diff_{tag}"] = diff
            out[f"pct_{tag}"] = None if diff is None or not ref else round(diff / ref * 100.0, 1)
    return out


# ---------------------------------------------------------------- agregacja godzin
def _rec(h: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(h, (list, tuple)) or len(h) < 2:
        return None
    try:
        imp, exp = float(h[0]), float(h[1])
    except (TypeError, ValueError):
        return None
    buy = float(h[2]) if len(h) > 2 and isinstance(h[2], (int, float)) else 0.0
    sell = float(h[3]) if len(h) > 3 and isinstance(h[3], (int, float)) else 0.0
    if not (math.isfinite(imp) and math.isfinite(exp)) or imp < 0 or exp < 0:
        return None
    return imp, exp, (buy if math.isfinite(buy) else 0.0), (sell if math.isfinite(sell) else 0.0)


def _month_avg_sell(hours: dict[str, Any], d: date) -> float:
    """RCEm: średnia z dziennych średnich cen sprzedaży w miesiącu (z godzin, które EMS zapisał)."""
    per_day: dict[str, list[float]] = {}
    pref = f"{d.year}-{d.month:02d}-"
    for k, v in hours.items():
        if k.startswith(pref):
            r = _rec(v)
            if r and r[3] > -1e6:
                per_day.setdefault(k[:10], []).append(r[3])
    means = [sum(x) / len(x) for x in per_day.values() if x]
    return sum(means) / len(means) if means else 0.0


def _empty_agg() -> dict[str, Any]:
    return {"zones": {}, "imp": 0.0, "exp": 0.0, "sales": 0.0, "hours": 0, "sell_sum": 0.0, "sell_n": 0, "best": []}


def _add_hour(cfg: dict[str, Any], agg: dict[str, Any], d: date, h: int, imp: float, exp: float, buy: float, sell: float,
              track: bool = False) -> None:
    """Dolicza jedną godzinę (po ewentualnym bilansowaniu) do agregatu, zaliczając ją do przedziału cenowego."""
    if cfg["hourly_balance"]:
        net = imp - exp
        imp, exp = max(net, 0.0), max(-net, 0.0)
    vat = 1.0 + cfg["vat"] / 100.0
    z = zone_for(cfg, d, h) if cfg["zones"] else None
    if z is not None:
        e_net = z["energy"] / vat if cfg["gross"] else z["energy"]
        d_net = z["dist"] / vat if cfg["gross"] else z["dist"]
        name = z["name"]
    else:
        e_net, d_net, name = (buy / vat if buy > 0 else 0.0), 0.0, "Cena EMS"
    zz = agg["zones"].setdefault(name, {"imp": 0.0, "energy": 0.0, "dist": 0.0})
    zz["imp"] += imp
    zz["energy"] += imp * e_net
    zz["dist"] += imp * d_net
    agg["imp"] += imp
    agg["exp"] += exp
    agg["sales"] += exp * max(sell, 0.0)
    agg["hours"] += 1
    if track:                                   # statystyki trafiania w drogie godziny (tylko godziny zmierzone)
        agg["sell_sum"] += max(sell, 0.0)
        agg["sell_n"] += 1
        if exp > 0.01:
            agg["best"].append((max(sell, 0.0), exp, f"{d.isoformat()} {h:02d}:00"))


def aggregate(cfg: dict[str, Any], hours: dict[str, Any], start: date, end: date, until: datetime | None = None) -> dict[str, Any]:
    """Suma godzin z okresu [start, end) — tylko godziny przed `until` (domyślnie wszystkie zapisane)."""
    agg = _empty_agg()
    month_sell: dict[tuple[int, int], float] = {}
    for k in sorted(hours):
        d = _date(k)
        if d is None or not (start <= d < end):
            continue
        try:
            h = int(k[11:13])
        except ValueError:
            continue
        if until is not None and datetime(d.year, d.month, d.day, h) >= until:
            continue
        r = _rec(hours[k])
        if r is None:
            continue
        sell = r[3]
        if cfg["rce"] == "monthly":
            key = (d.year, d.month)
            if key not in month_sell:
                month_sell[key] = _month_avg_sell(hours, d)
            sell = month_sell[key]
        _add_hour(cfg, agg, d, h, r[0], r[1], r[2], sell, track=True)
    return agg


# ---------------------------------------------------------------- rozliczenie okresu
def _expire(cfg: dict[str, Any], lots: list[dict[str, Any]], day: date) -> tuple[list[dict[str, Any]], float]:
    keep, lost = [], 0.0
    for lot in lots:
        if (_date(lot["expires"]) or day) <= day:
            lost += float(lot["amount"])
        else:
            keep.append(lot)
    return keep, lost


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, 28))


def settle(cfg: dict[str, Any], agg: dict[str, Any], lots: list[dict[str, Any]], start: date, end: date,
           fixed_frac: float = 1.0) -> dict[str, Any]:
    """Rachunek z agregatu. `lots` = wcześniejsze wpłaty do depozytu (zł) albo do magazynu (kWh), każda z datą ważności.
    Zwraca składniki i nowy stan lotów (po wykorzystaniu od najstarszej, bez wygasłych)."""
    vat = 1.0 + cfg["vat"] / 100.0
    lots, lost = _expire(cfg, [dict(x) for x in lots], start)
    energy = sum(z["energy"] for z in agg["zones"].values()) * vat
    dist = (sum(z["dist"] for z in agg["zones"].values()) + agg["imp"] * cfg["extra_kwh"] / (vat if cfg["gross"] else 1.0)) * vat
    n_months = max(1, round((end - start).days / 30.4375))
    fixed = cfg["fixed_month"] * n_months * (1.0 if cfg["gross"] else vat) * fixed_frac
    covered, value, settled_kwh, refund = 0.0, 0.0, 0.0, 0.0
    if cfg["mode"] == "net_billing":
        value = agg["sales"] * cfg["deposit_factor"]
        if value > 0:
            lots.append({"amount": value, "expires": _add_months(end, cfg["expiry_months"]).isoformat(), "dated": start.isoformat()})
        lots.sort(key=lambda x: x["expires"])
        need = energy
        for lot in lots:
            take = min(float(lot["amount"]), need)
            lot["amount"] = float(lot["amount"]) - take
            need -= take
            covered += take
        lots = [x for x in lots if x["amount"] > 1e-9]
        refund = lost * cfg["return_pct"] / 100.0
    elif cfg["mode"] == "net_metering":
        value = agg["exp"] * cfg["bank_factor"]
        if value > 0:
            lots.append({"amount": value, "expires": _add_months(end, cfg["expiry_months"]).isoformat(), "dated": start.isoformat()})
        lots.sort(key=lambda x: x["expires"])
        need = agg["imp"]
        for lot in lots:
            take = min(float(lot["amount"]), need)
            lot["amount"] = float(lot["amount"]) - take
            need -= take
            settled_kwh += take
        lots = [x for x in lots if x["amount"] > 1e-9]
        share = settled_kwh / agg["imp"] if agg["imp"] > 0 else 0.0
        covered = energy * share
        dist -= (sum(z["dist"] for z in agg["zones"].values()) * vat) * share
        energy -= covered
        covered = 0.0
    energy_due = energy - covered
    total = energy_due + dist + fixed
    return {"energy": energy, "dist": dist, "fixed": fixed, "covered": covered, "total": total, "import_kwh": agg["imp"],
            "export_kwh": agg["exp"], "sales_value": value if cfg["mode"] == "net_billing" else 0.0, "settled_kwh": settled_kwh,
            "refund": refund, "expired": lost, "balance": (value - energy) if cfg["mode"] == "net_billing" else None,
            "by_zone": {k: {"kwh": round(v["imp"], 3), "cost": round((v["energy"] + v["dist"]) * vat, 2)} for k, v in agg["zones"].items()},
            "lots": lots}


def sell_stats(agg: dict[str, Any]) -> dict[str, Any] | None:
    """Średnia cena sprzedaży (zł/kWh, ważona oddaną energią), średnia cena wszystkich godzin okresu, zysk z trafiania w drogie godziny
    (o ile więcej niż przy sprzedaży tych samych kWh po średniej) i 3 najlepsze godziny sprzedaży."""
    if agg["exp"] <= 0.01 or agg["sell_n"] == 0:
        return None
    avg_all = agg["sell_sum"] / agg["sell_n"]
    mine = agg["sales"] / agg["exp"]
    best = sorted(agg["best"], key=lambda x: -x[0])[:3]
    return {"avg_price": round(mine, 4), "period_avg_price": round(avg_all, 4), "timing_gain": round(agg["sales"] - agg["exp"] * avg_all, 2),
            "best_hours": [{"hour": h, "price": round(p, 3), "kwh": round(k, 2)} for p, k, h in best]}


# ---------------------------------------------------------------- prognoza reszty okresu
def _kind(d: date) -> str:
    return "free" if d.weekday() >= 5 or is_holiday(d) else "work"


def _profile(cfg: dict[str, Any], hours: dict[str, Any], now: datetime) -> dict[str, list[dict[str, tuple[float, float, float, float]]]]:
    """{rodzaj dnia: [doba: {godzina: (import, eksport, cena zakupu, cena sprzedaży)}]} z ostatnich PROFILE_DAYS dób."""
    out: dict[str, list[dict[int, tuple[float, float, float, float]]]] = {"work": [], "free": []}
    today = now.date()
    for i in range(1, PROFILE_DAYS + 1):
        d = today - timedelta(days=i)
        rows: dict[int, tuple[float, float, float, float]] = {}
        for h in range(24):
            r = _rec(hours.get(f"{d.isoformat()}T{h:02d}"))
            if r:
                rows[h] = r
        if len(rows) >= 18:
            out[_kind(d)].append(rows)
    return out


def _mean_day(days: list[dict[int, tuple[float, float, float, float]]]) -> dict[int, tuple[float, float, float, float]]:
    out: dict[int, tuple[float, float, float, float]] = {}
    for h in range(24):
        v = [d[h] for d in days if h in d]
        if v:
            out[h] = tuple(sum(x[i] for x in v) / len(v) for i in range(4))  # type: ignore[assignment]
    return out


def forecast(cfg: dict[str, Any], hours: dict[str, Any], start: date, end: date, now: datetime, lots: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Prognoza rachunku za cały okres: zmierzone godziny + typowe godziny doby (osobno dni robocze i wolne) z ostatnich 14 dób.
    Zakres = 10.–90. percentyl z symulacji, w których brakujące doby zastępują losowe, prawdziwe doby z tego samego rodzaju."""
    prof = _profile(cfg, hours, now)
    if len(prof["work"]) + len(prof["free"]) < MIN_PROFILE_DAYS:
        # za mało pełnych dób: skalujemy zmierzone proporcjonalnie do liczby godzin z danymi (bez zakresu)
        cur0 = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
        agg0 = aggregate(cfg, hours, start, end, until=cur0)
        total_h = (end - start).days * 24
        if agg0["hours"] < 6:
            return None
        k = total_h / agg0["hours"]
        scaled = {"zones": {n: {"imp": v["imp"] * k, "energy": v["energy"] * k, "dist": v["dist"] * k} for n, v in agg0["zones"].items()},
                  "imp": agg0["imp"] * k, "exp": agg0["exp"] * k, "sales": agg0["sales"] * k, "hours": total_h, "sell_sum": 0.0, "sell_n": 0, "best": []}
        r0 = settle(cfg, scaled, lots, start, end)
        return {"total": r0["total"], "low": r0["total"], "high": r0["total"], "est_hours": max(0, total_h - agg0["hours"]),
                "est_kwh": round(max(0.0, scaled["imp"] - agg0["imp"]), 1), "result": r0, "scaled": True}
    avg = {k: _mean_day(v) for k, v in prof.items() if v}
    if "work" not in avg:
        avg["work"] = avg["free"]
    if "free" not in avg:
        avg["free"] = avg["work"]
    cur_h = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    base = aggregate(cfg, hours, start, end, until=cur_h)
    est_hours = 0
    targets: list[tuple[date, int]] = []
    t = cur_h
    while t.date() < end:
        targets.append((t.date(), t.hour))
        t += timedelta(hours=1)

    def build(pick: Any) -> dict[str, Any]:
        agg = {"zones": {k: dict(v) for k, v in base["zones"].items()}, "imp": base["imp"], "exp": base["exp"], "sales": base["sales"],
               "hours": base["hours"], "sell_sum": 0.0, "sell_n": 0, "best": []}
        for d, h in targets:
            row = pick(d, h)
            if row is not None:
                _add_hour(cfg, agg, d, h, row[0], row[1], row[2], row[3])
        return agg

    def mean_pick(d: date, h: int) -> tuple[float, float, float, float] | None:
        return avg[_kind(d)].get(h)

    est_hours = sum(1 for d, h in targets if mean_pick(d, h) is not None)
    agg = build(mean_pick)
    res = settle(cfg, agg, lots, start, end)
    rng = random.Random(start.toordinal() * 1000 + now.date().toordinal())
    sims = SIMS if (end - start).days <= 70 else SIMS_LONG
    totals: list[float] = []
    for _ in range(sims):
        choice: dict[date, dict[int, tuple[float, float, float, float]]] = {}

        def pick(d: date, h: int, _c=choice) -> tuple[float, float, float, float] | None:
            if d not in _c:
                pool = prof[_kind(d)] or prof["work"] or prof["free"]
                _c[d] = rng.choice(pool) if pool else {}
            return _c[d].get(h) or avg[_kind(d)].get(h)

        totals.append(settle(cfg, build(pick), lots, start, end)["total"])
    totals.sort()
    lo = totals[int(LOW_Q * (len(totals) - 1))]
    hi = totals[int(math.ceil(HIGH_Q * (len(totals) - 1)))]
    return {"total": res["total"], "low": min(lo, res["total"]), "high": max(hi, res["total"]), "est_hours": est_hours,
            "est_kwh": round(max(0.0, agg["imp"] - base["imp"]), 1), "result": res}


# ---------------------------------------------------------------- całość: okresy, historia, bieżący okres
def _first_hour_date(hours: dict[str, Any]) -> date | None:
    ds = [_date(k) for k in hours]
    ds = [d for d in ds if d]
    return min(ds) if ds else None


def compute(cfg_raw: Any, hours: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Bieżący okres (do tej pory + prognoza), historia zamkniętych okresów i stan depozytu/magazynu."""
    cfg = clean_cfg(cfg_raw)
    today = now.date()
    first = _first_hour_date(hours)
    out: dict[str, Any] = {"cfg": cfg, "ok": False, "gaps": zone_gaps(cfg), "history": [], "current": None, "forecast": None}
    if first is None:
        out["reason"] = "Brak zapisanych godzin — dane zbiera się od włączenia modułu."
        return out
    periods = period_list(cfg, first, today)
    lots: list[dict[str, Any]] = []
    if cfg["start_balance"] > 0 and cfg["mode"] != "none":
        lots.append({"amount": cfg["start_balance"], "expires": _add_months(periods[0][0], cfg["expiry_months"]).isoformat(),
                     "dated": periods[0][0].isoformat()})
    hist: list[dict[str, Any]] = []
    for s, e in periods[:-1]:
        agg = aggregate(cfg, hours, s, e)
        if agg["hours"] == 0 and not hist and not lots:
            continue
        r = settle(cfg, agg, lots, s, e)
        lots = r.pop("lots")
        r.update({"start": s.isoformat(), "end": (e - timedelta(days=1)).isoformat(), "hours": agg["hours"],
                  "complete": agg["hours"] >= 0.9 * 24 * (e - s).days})
        hist.append(r)
    s, e = periods[-1]
    cur_h = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    agg = aggregate(cfg, hours, s, e, until=cur_h)
    days_total = max(1, (e - s).days)
    frac = min(1.0, max(0.0, ((cur_h.date() - s).days + cur_h.hour / 24.0) / days_total))
    sofar = settle(cfg, agg, lots, s, e, fixed_frac=frac)
    fc = forecast(cfg, hours, s, e, now, lots)
    cur_lots = sofar.pop("lots")
    sofar["sell"] = sell_stats(agg)
    out.update({"ok": True, "history": hist[-MAX_PERIODS:], "lots": cur_lots,
                "current": dict(sofar, start=s.isoformat(), end=(e - timedelta(days=1)).isoformat(), days=days_total,
                                elapsed=round(frac, 3), hours=agg["hours"])})
    if fc:
        fr = fc["result"]
        out["forecast"] = {"total": round(fc["total"], 2), "low": round(fc["low"], 2), "high": round(fc["high"], 2),
                           "est_kwh": fc["est_kwh"], "est_hours": fc["est_hours"], "energy": round(fr["energy"], 2),
                           "dist": round(fr["dist"], 2), "fixed": round(fr["fixed"], 2), "covered": round(fr["covered"], 2),
                           "balance": None if fr["balance"] is None else round(fr["balance"], 2),
                           "import_kwh": round(fr["import_kwh"], 1), "export_kwh": round(fr["export_kwh"], 1)}
    for k in ("energy", "dist", "fixed", "covered", "total", "import_kwh", "export_kwh", "sales_value", "settled_kwh", "refund", "expired"):
        out["current"][k] = round(float(out["current"][k]), 3 if k.endswith("kwh") else 2)
    for r in out["history"]:
        for k in ("energy", "dist", "fixed", "covered", "total", "import_kwh", "export_kwh", "sales_value", "settled_kwh", "refund", "expired"):
            r[k] = round(float(r[k]), 3 if k.endswith("kwh") else 2)
        if r.get("balance") is not None:
            r["balance"] = round(float(r["balance"]), 2)
    return out
