"""Mini karta „Kiedy włączyć?” dla domowników: czy teraz opłaca się ręcznie włączyć zmywarkę, pralkę lub suszarkę i dlaczego.

Czysta logika (bez HA). Niczego nie włącza. Kolejność powodów: nadwyżka PV, tani prąd, słońce z zapasem w baterii,
sam zapas w baterii, a w przeciwnym razie „poczekaj do …”. Zapas w baterii liczymy z planowanego przebiegu SOC: tyle, ile
można dodatkowo zużyć teraz i nie zejść poniżej progu aż do następnego ładowania. Przebieg zawiera zaplanowaną sprzedaż,
więc energia przeznaczona na sprzedaż nie jest „wolna”."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

# kategoria: (nazwa, kWh na cykl, godziny, moc potrzebna z nadwyżki w kW)
DEFAULTS = {
    "dishwasher": ("Zmywarka", 1.0, 2.0, 1.2),
    "washer": ("Pralka", 0.8, 2.0, 1.2),
    "dryer": ("Suszarka", 2.5, 2.0, 1.5),
}
SPARE_MARGIN_KWH = 0.5          # zostawiamy w baterii na niedokładność prognozy
PV_MIN_KW = 0.3                 # mniejszej nadwyżki nie nazywamy słońcem
PV_WINDOW_S = 600.0             # nadwyżka PV musi się utrzymać (mediana z 10 min)
PV_MIN_SPAN_S = 480.0


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def stable_surplus_w(history: list, now_ts: float, pv_w, load_w) -> float:
    """Dopisuje próbkę (PV − dom) i zwraca medianę z ostatnich 10 minut; 0, dopóki historia jest za krótka."""
    pv, load = _num(pv_w), _num(load_w)
    if pv is None or load is None:
        history.clear()
        return 0.0
    history.append((now_ts, pv - load))
    history[:] = [(t, v) for t, v in history if 0 <= now_ts - t <= PV_WINDOW_S]
    if now_ts - history[0][0] < PV_MIN_SPAN_S:
        return 0.0
    vals = sorted(v for _t, v in history)
    return max(0.0, vals[len(vals) // 2])


def _shift(curve: dict | None, now: datetime) -> dict[str, list] | None:
    """Tablice planu od bieżącej godziny (plan mógł powstać godzinę lub dwie wcześniej)."""
    if not curve or not curve.get("start"):
        return None
    try:
        start = datetime.fromisoformat(str(curve["start"]))
        off = int((now - start).total_seconds() // 3600)
    except (ValueError, TypeError):
        return None
    off = max(0, off)
    out = {k: list(curve.get(k) or [])[off:] for k in ("soc", "floor", "pv", "load", "buy", "grid")}
    return out if out["soc"] or out["buy"] else None


def cheap_flags(buy: list) -> list[bool]:
    """Godzina tania: cena ≤ 0 albo w dolnej ćwiartce rozrzutu. Przy cenie prawie stałej żadna nie jest „tania”."""
    vals = [v for v in (_num(b) for b in buy) if v is not None]
    if not vals:
        return [False] * len(buy)
    lo, hi = min(vals), max(vals)
    varied = hi - lo > max(0.05, 0.1 * abs(hi))
    return [(v := _num(b)) is not None and (v <= 0 or (varied and v <= lo + 0.25 * (hi - lo))) for b in buy]


def spare_kwh(c: dict[str, list] | None, cap_kwh: float | None, soc: float | None, reserve_pct: float) -> float:
    cap, soc = _num(cap_kwh), _num(soc)
    if c is None or not cap or soc is None or not c["soc"]:
        return 0.0
    floor = [max(_num(f) or 0.0, reserve_pct) for f in c["floor"]] or [reserve_pct]
    low = soc - floor[0]
    for i, s in enumerate(c["soc"]):
        s = _num(s)
        if s is None:
            continue
        if i and ((i < len(c["grid"]) and c["grid"][i]) or s >= 99.0):
            break                                   # tu bateria się doładuje — dalej deficyt z teraz znika
        low = min(low, s - floor[min(i, len(floor) - 1)])
    return max(0.0, round(low * cap / 100.0 - SPARE_MARGIN_KWH, 2))


def advise(curve: dict | None, now: datetime, cap_kwh, soc, reserve_pct: float, surplus_w: float, grid_w,
           appliances: list[dict[str, Any]]) -> dict[str, Any]:
    """`appliances`: [{id, category, name?, kwh?, kw?, running?}] w kolejności, w jakiej mają dostawać zapas."""
    c = _shift(curve, now)
    cheap = cheap_flags(c["buy"]) if c else []
    spare = spare_kwh(c, cap_kwh, soc, reserve_pct)
    surplus = max(0.0, (_num(surplus_w) or 0.0) / 1000.0)
    grid = _num(grid_w)
    will_fill = bool(c and any((_num(s) or 0.0) >= 98.0 for s in c["soc"][:12]))
    head = {"surplus_kw": round(surplus, 1), "spare_kwh": round(spare, 1), "cheap_now": bool(cheap and cheap[0]),
            "plan": c is not None}
    for a in appliances:                            # pracujące urządzenie zabierze jeszcze swoją energię
        if a.get("running"):
            spare = max(0.0, spare - (_num(a.get("kwh")) or DEFAULTS[a["category"]][1]))
    items, from_batt = [], []
    for a in appliances:
        name, d_kwh, d_h, d_need = DEFAULTS[a["category"]]
        name = a.get("name") or name
        kwh = _num(a.get("kwh")) or d_kwh
        need = min(2.0, max(0.8, _num(a.get("kw")) or d_need))
        item = {"id": a.get("id") or a["category"], "name": name, "category": a["category"], "state": "now",
                "source": None, "from": None}
        if a.get("running"):
            item.update(state="running", reason="pracuje")
        elif surplus >= need and ((grid is not None and grid < -0.6 * need * 1000) or will_fill or spare >= 0.5 * kwh):
            item.update(source="pv", reason="ze słońca")
            surplus -= need
        elif cheap and cheap[0]:
            item.update(source="cheap", reason="tani prąd z sieci")
        elif surplus >= PV_MIN_KW and surplus * d_h + spare >= kwh:
            item.update(source="pv_batt", reason="słońce i zapas w baterii")
            spare = max(0.0, spare - max(0.0, kwh - surplus * d_h))
            surplus = 0.0
        elif spare >= kwh:
            item.update(source="battery", reason=("zmieści się razem: " + ", ".join(from_batt).lower()) if from_batt
                        else "zapas w baterii wystarczy")
            spare -= kwh
            from_batt.append(name)
        else:
            item.update(state="wait", reason="za mało zapasu w baterii" if c else "brak planu EMS")
            if c:
                pv, load = c["pv"], c["load"]
                for i in range(1, max(len(c["buy"]), len(pv))):
                    sunny = i < len(pv) and i < len(load) and (_num(pv[i]) or 0.0) - (_num(load[i]) or 0.0) >= need
                    if sunny or (i < len(cheap) and cheap[i]):
                        at = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=i)
                        item.update({"from": at.isoformat(), "source": "pv" if sunny else "cheap"})
                        item["reason"] += ", potem " + ("słońce" if sunny else "tani prąd")
                        break
        items.append(item)
    return {**head, "items": items, "updated": now.isoformat()}
