"""Widoki planu dla panelu: tabela godzina po godzinie (13), „Dlaczego?” (17), historia SOC z oknami (20).

Same funkcje czyste (bez HA) — liczą na danych, które plan i Insights już mają."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from . import gcreport

# kolejność pól koszyka Insights (zgodna z insights.py: LOAD, PV, IMP, EXP, BCH, BDIS, BUY_S, BUY_T, SELL_S, SELL_T, SOC)
_LOAD, _PV, _IMP, _EXP, _BCH, _BDIS, _BUY_S, _BUY_T, _SELL_S, _SELL_T, _SOC = range(11)

ACTIONS = {
    "grid": "Ładuj z sieci",
    "sell": "Sprzedaj z baterii",
    "pv": "Ładuj z PV",
    "home": "Bateria zasila dom",
    "hold": "Bateria wstrzymana",
    "gridhome": "Dom z sieci",       # okno ładowania z sieci, ale bateria już pełna: dom jedzie z taniej sieci, bateria stoi
    "idle": "Bez zmian",
}
MOVE_KWH = 0.05          # zmiana energii w baterii poniżej tego progu w godzinie = „bez zmian”


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def plan_table(curve: dict | None, cap_kwh: float) -> dict[str, Any]:
    """Tabela planu z krzywej: godzina, akcja, ceny, PV, zużycie, SOC i szacunkowy koszt godziny (zł; ujemny = przychód).

    Koszt = (import × cena zakupu) − (eksport × cena sprzedaży), gdzie przepływ z siecią wynika z bilansu godziny:
    PV − zużycie − zmiana energii w baterii. To SZACUNEK z planu (bez strat i opłat stałych)."""
    if not isinstance(curve, dict) or not curve.get("soc"):
        return {"rows": [], "totals": None}
    try:
        t0 = datetime.fromisoformat(str(curve.get("start")))
    except (TypeError, ValueError):
        return {"rows": [], "totals": None}
    soc = [_num(x) for x in curve["soc"]]
    n = len(soc)

    def col(name: str) -> list:
        arr = curve.get(name) or []
        return list(arr) + [None] * (n - len(arr))

    pv, load, buy, sell = col("pv"), col("load"), col("buy"), col("sell")
    peak, grid, sale, floor, hold = col("peak"), col("grid"), col("sale"), col("floor"), col("hold")
    prev = _num(curve.get("soc_now"))
    cap = max(0.1, float(cap_kwh or 0.1))
    rows: list[dict[str, Any]] = []
    tot = {"import_kwh": 0.0, "export_kwh": 0.0, "cost": 0.0, "grid_kwh": 0.0, "sell_kwh": 0.0}
    for i in range(n):
        s = soc[i]
        if s is None:
            continue
        d_kwh = 0.0 if prev is None else (s - prev) / 100.0 * cap
        prev = s
        p, l = _num(pv[i]) or 0.0, _num(load[i]) or 0.0
        flow = p - l - d_kwh                       # > 0 = nadwyżka do sieci, < 0 = pobór z sieci
        imp, exp = max(0.0, -flow), max(0.0, flow)
        b, sl = _num(buy[i]), _num(sell[i])
        cost = (imp * b if b is not None else 0.0) - (exp * sl if sl is not None else 0.0)
        if grid[i]:
            kind = "grid"
        elif sale[i]:
            kind = "sell"
        elif d_kwh > MOVE_KWH:
            kind = "pv" if p > l else "grid" if imp > 0.2 else "pv"
        elif d_kwh < -MOVE_KWH:
            kind = "home"
        else:
            kind = "idle"
        if kind == "grid" and d_kwh <= MOVE_KWH and imp > 0.05:
            kind = "gridhome"                          # nic się nie ładuje — bateria pełna, dom z sieci
        if hold[i] and kind in ("idle", "home"):
            kind = "hold"                              # bateria stoi, dom z sieci (tryb wstrzymania)
        if kind == "grid":
            tot["grid_kwh"] += max(0.0, d_kwh)
        if kind == "sell":
            tot["sell_kwh"] += max(0.0, -d_kwh)
        tot["import_kwh"] += imp
        tot["export_kwh"] += exp
        tot["cost"] += cost
        t = t0 + timedelta(hours=i)
        rows.append({
            "t": t.isoformat(), "h": t.hour, "day": t.date().isoformat(),
            "action": kind, "label": ACTIONS[kind], "peak": bool(peak[i]),
            "buy": b, "sell": sl, "pv": round(p, 2), "load": round(l, 2),
            "soc": round(s, 1), "floor": _num(floor[i]),
            "import_kwh": round(imp, 2), "export_kwh": round(exp, 2), "cost": round(cost, 2),
        })
    return {"rows": rows, "totals": {k: round(v, 2) for k, v in tot.items()}}


MATCH_OK_PP = 5.0     # „Wczoraj”: odchyłka SOC od planu z rana, do której godzina liczy się jako zgodna z planem
MATCH_MID_PP = 12.0   # …i do której jako częściowo zgodna (powyżej: inaczej niż plan)


def yesterday_rows(buckets: list | None, day: str, soc_plan: list | None = None, upto: int = 24) -> dict[str, Any]:
    """Tabela „Wczoraj” z RZECZYWISTYCH koszyków godzinowych Insights (te same pola co wiersze planu).

    Akcja wynika z liczników: ładowanie z sieci = pobór ≥ 0,3 kWh przy ładowaniu baterii ≥ 0,3 kWh; sprzedaż = oddanie
    ≥ 0,3 kWh przy rozładowaniu ≥ 0,3 kWh. Koszt godziny = pobór × cena zakupu − oddanie × cena sprzedaży.
    `upto`: tylko godziny 0…upto−1 (dla bieżącej doby — godziny, które już minęły)."""
    rows: list[dict[str, Any]] = []
    tot = {"import_kwh": 0.0, "export_kwh": 0.0, "cost": 0.0}
    match = {"ok": 0, "mid": 0, "bad": 0}
    for h in range(max(0, min(24, int(upto)))):
        x = buckets[h] if buckets and h < len(buckets) else None
        if x is None:
            continue
        soc = _num(x[_SOC])
        imp, exp, bch, bdis, pv, load = x[_IMP], x[_EXP], x[_BCH], x[_BDIS], x[_PV], x[_LOAD]
        buy = x[_BUY_S] / x[_BUY_T] if x[_BUY_T] > 0 else None
        sell = x[_SELL_S] / x[_SELL_T] if x[_SELL_T] > 0 else None
        d = bch - bdis
        if imp >= 0.3 and bch >= 0.3:
            kind = "grid"
        elif exp >= 0.3 and bdis >= 0.3 and pv < exp:
            kind = "sell"
        elif d > MOVE_KWH:
            kind = "pv"
        elif d < -MOVE_KWH:
            kind = "home"
        elif imp >= 0.3 and bdis < 0.05:
            kind = "gridhome"                          # bateria stoi, dom z sieci
        else:
            kind = "idle"
        cost = (imp * buy if buy is not None else 0.0) - (exp * sell if sell is not None else 0.0)
        tot["import_kwh"] += imp
        tot["export_kwh"] += exp
        tot["cost"] += cost
        # zgodność z planem z rana: odchyłka SOC (pp) między planem a odczytem z końca godziny; ≤ 5 pp zgodnie, ≤ 12 pp częściowo
        plan_soc = _num(soc_plan[h]) if isinstance(soc_plan, list) and h < len(soc_plan) else None
        grade = None
        if plan_soc is not None and soc is not None:
            dev = abs(soc - plan_soc)
            grade = "ok" if dev <= MATCH_OK_PP else ("mid" if dev <= MATCH_MID_PP else "bad")
            match[grade] += 1
        rows.append({"h": h, "day": day, "action": kind, "soc_plan": None if plan_soc is None else round(plan_soc, 1), "match": grade, "label": ACTIONS[kind], "peak": False,
                     "buy": None if buy is None else round(buy, 3), "sell": None if sell is None else round(sell, 3),
                     "pv": round(pv, 2), "load": round(load, 2), "soc": None if soc is None else round(soc, 1),
                     "import_kwh": round(imp, 2), "export_kwh": round(exp, 2), "cost": round(cost, 2)})
    n_match = sum(match.values())
    return {"rows": rows, "totals": {k: round(v, 2) for k, v in tot.items()} if rows else None,
            "match": dict(match, n=n_match) if n_match else None}


def soc_history(buckets_by_day: dict[str, list], plan_by_day: dict[str, list | None] | None = None,
                days: int = 7, today: date | None = None) -> list[dict[str, Any]]:
    """Godzinowy SOC z kilku ostatnich dób wraz ze znacznikami: ładowanie z sieci / sprzedaż (z koszyków Insights).

    Ładowanie z sieci = import ≥ 0,3 kWh i ładowanie baterii ≥ 0,3 kWh w tej godzinie; sprzedaż = eksport ≥ 0,3 kWh
    przy rozładowaniu baterii ≥ 0,3 kWh i produkcji PV poniżej eksportu. To oszacowanie z liczników godzinowych."""
    today = today or date.today()
    out = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        b = buckets_by_day.get(d) or [None] * 24
        soc, grid, sale = [], [], []
        for h in range(24):
            x = b[h] if h < len(b) else None
            if x is None:
                soc.append(None); grid.append(0); sale.append(0)
                continue
            s = _num(x[_SOC])
            soc.append(None if s is None else round(s, 1))
            grid.append(1 if x[_IMP] >= 0.3 and x[_BCH] >= 0.3 else 0)
            sale.append(1 if x[_EXP] >= 0.3 and x[_BDIS] >= 0.3 and x[_PV] < x[_EXP] else 0)
        if not any(v is not None for v in soc):
            out.append({"date": d, "soc": soc, "grid": grid, "sale": sale, "plan": None, "empty": True})
            continue
        plan = (plan_by_day or {}).get(d)
        out.append({"date": d, "soc": soc, "grid": grid, "sale": sale,
                    "plan": plan if isinstance(plan, list) else None, "empty": False})
    return out


def why_now(rt: Any, now: datetime) -> dict[str, Any]:
    """Jedno zdanie: co EMS teraz robi i dlaczego (+ krótkie powody poboczne). Kolejność = ważność."""
    parts: list[str] = []
    kind, text = "idle", ""

    def add(p: str | None) -> None:
        if p:
            parts.append(p)

    soc = None
    try:
        soc = rt.soc()
    except Exception:  # noqa: BLE001
        pass
    ovr = rt.override_active(now) if hasattr(rt, "override_active") else []
    selling = grid_chg = False
    try:
        selling, grid_chg = bool(rt.is_selling()), bool(rt.grid_charging_on())
    except Exception:  # noqa: BLE001
        pass
    block = None
    try:
        block = rt.sell_block_reason(strict_grid=False)
    except Exception:  # noqa: BLE001
        pass
    for o in ovr:
        add(rt.override_text(o))
    add(gcreport.last_line(rt, now))        # „dlaczego nie naładowało” z ostatniego okna
    if getattr(rt, "failsafe_active", lambda: False)():
        kind, text = "idle", "Tryb awaryjny: brak danych z falownika — wstrzymałem sterowanie, wrócę do planu po odzyskaniu połączenia."
    elif getattr(rt, "mismatch_active", lambda: False)():
        kind, text = "grid", "Uwaga: falownik ładuje z sieci poza planem (żadne okno ani komenda tego nie zleciły) — sprawdź ustawienia falownika."
    elif rt.vacation_active():
        kind, text = "vacation", "Tryb urlopowy: ograniczam zużycie, bateria pracuje oszczędnie."
    elif selling:
        px = rt.sell_price()
        kind = "sell"
        text = "Sprzedaję energię z baterii do sieci" + ((" (cena " + f"{px:.2f}".replace(".", ",") + " zł/kWh)") if px is not None else "") + \
               " — to najdroższe godziny, a plan zostawia rezerwę na noc."
    elif grid_chg:
        kind = "grid"
        tgt = rt.grid_target(now)
        owner = None
        try:
            owner = rt.grid_charge_owner(now)
        except Exception:  # noqa: BLE001
            pass
        why = {"wymuszenie": "wymusiłeś ładowanie", "komenda": "włączono je ręcznie"}.get(owner or "", "teraz prąd jest tani")
        text = f"Ładuję baterię z sieci, bo {why}" + (f" — do {tgt:.0f}%." if isinstance(tgt, (int, float)) else ".")
    else:
        pvw = None
        try:
            pvw = float((rt.coordinator.data or {}).get("pv_power"))
        except (TypeError, ValueError):
            pass
        if soc is not None and pvw is not None and pvw > 300 and soc < 99:
            kind, text = "pv", "Ładuję baterię z własnej produkcji PV; nadwyżka trafi do sieci dopiero po naładowaniu."
        elif soc is not None and soc >= 99:
            kind, text = "full", "Bateria jest pełna — dom korzysta z PV, nadwyżka idzie do sieci."
        else:
            kind, text = "home", "Bateria zasila dom; czekam na tanie godziny albo okno sprzedaży z planu."
    if block and not selling:
        add("Sprzedaż zablokowana: " + str(block) + ".")
    gb = None
    try:
        gb = rt.grid_batt_kwh()
    except Exception:  # noqa: BLE001
        pass
    if gb and gb >= 0.5 and not block:
        add(f"W baterii jest ~{gb:.1f} kWh energii z sieci — nie sprzedaję jej.")
    nxt = None
    try:
        nxt = rt.next_window_text(now)
    except Exception:  # noqa: BLE001
        pass
    if nxt:
        add(nxt)
    return {"kind": kind, "text": text, "details": parts[:5], "soc": None if soc is None else round(float(soc), 1)}


def _runs(rows: list[dict[str, Any]], action: str) -> list[tuple[int, int, float]]:
    """Ciągłe serie godzin z daną akcją: (godzina startu, godzina końca wyłącznie, SOC po ostatniej godzinie)."""
    out: list[tuple[int, int, float]] = []
    cur: list[dict[str, Any]] = []
    for r in rows:
        if r.get("action") == action and (not cur or r["h"] == (cur[-1]["h"] + 1) % 24):
            cur.append(r)
            continue
        if cur:
            out.append((cur[0]["h"], (cur[-1]["h"] + 1) % 24, cur[-1]["soc"]))
        cur = [r] if r.get("action") == action else []
    if cur:
        out.append((cur[0]["h"], (cur[-1]["h"] + 1) % 24, cur[-1]["soc"]))
    return out


def day_sentence(rows: list[dict[str, Any]] | None, today_iso: str, hour: int) -> str:
    """Jedno zdanie „co plan zrobi dziś” (od bieżącej godziny do końca doby), np. „Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00”."""
    mine = [r for r in (rows or []) if r.get("day") == today_iso and isinstance(r.get("h"), int) and r["h"] >= hour]
    if not mine:
        return ""
    fmt = lambda a, b: f"{a:02d}:00–{b:02d}:00"  # noqa: E731
    parts = [f"ładuję {fmt(a, b)} do {round(s)}%" for a, b, s in _runs(mine, "grid")]
    sells = _runs(mine, "sell")
    if sells:
        parts.append("sprzedaję " + ", ".join(fmt(a, b) for a, b, _s in sells))
    if not parts:
        return "Reszta dnia bez ładowania z sieci i sprzedaży — dom na PV i baterii."
    text = ", ".join(parts)
    return text[0].upper() + text[1:] + "."
