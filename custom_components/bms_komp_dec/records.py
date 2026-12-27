"""Rekordy i serie z historii EMS. Czyste funkcje; liczą się tylko zakończone doby, dla których są dane."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

MIN_DAYS = 7                    # przy krótszej historii „rekord” nic nie znaczy
PEAK_FREE_KWH = 0.3             # tyle poboru w drogich godzinach pomijamy (zapłon grzałki, pomiar)
SELF_SHARE = 0.10               # „na swoim”: z sieci najwyżej 10% zużycia


def _v(day: dict | None, key: str) -> float | None:
    x = (day or {}).get(key)
    return float(x) if isinstance(x, (int, float)) and x == x else None


def _best(rows: list[tuple[str, float]], low: bool = False) -> dict[str, Any] | None:
    if not rows:
        return None
    d, v = (min if low else max)(rows, key=lambda r: r[1])
    return {"date": d, "value": round(v, 2)}


def streak(days: dict[str, bool], until: date) -> dict[str, Any]:
    """`days`: doba → czy warunek spełniony; brak danych przerywa serię. Zwraca obecną serię (kończącą się `until`) i najdłuższą."""
    now, d = 0, until
    while days.get(d.isoformat()):
        now += 1
        d -= timedelta(days=1)
    best, best_end, run, prev = 0, None, 0, None
    for k in sorted(days):
        cur = date.fromisoformat(k)
        run = (run + 1 if prev is not None and cur - prev == timedelta(days=1) else 1) if days[k] else 0
        prev = cur
        if run > best:
            best, best_end = run, k
    return {"now": now, "best": best, "best_end": best_end}


def compute(ledger: dict[str, dict], stats: dict[str, dict], today: date, zones: bool) -> dict[str, Any]:
    """`zones`: taryfa ma drogie i tanie godziny (seria „bez drogiego prądu” ma wtedy sens)."""
    t = today.isoformat()
    first = min(ledger, default=None)
    led = {k: v for k, v in ledger.items() if k < t and k != first and isinstance(v, dict)}       # pierwszy dzień jest zwykle niepełny
    st = {k: v for k, v in stats.items() if k < t and isinstance(v, dict)}
    n = max(len(led), len(st))
    out: dict[str, Any] = {"days": n, "ready": n >= MIN_DAYS, "records": [], "streaks": []}
    if not out["ready"]:
        return out
    pv = [(k, x) for k, v in st.items() if (x := _v(v, "pv")) is not None and x > 0]
    net = [(k, (_v(v, "revenue") or 0) - (_v(v, "cost") or 0)) for k, v in led.items()]
    exp = [(k, x) for k, v in led.items() if (x := _v(v, "export_kwh")) and x > 0.1]
    sold = [(k, x) for k, v in led.items() if (x := _v(v, "revenue")) and x > 0.01]
    imp = [(k, x) for k, v in led.items() if (x := _v(v, "import_kwh")) is not None and (_v(st.get(k), "load") or 0) >= 1]
    for key, name, unit, best in (("pv", "Najwięcej ze słońca", "kWh", _best(pv)), ("net", "Najlepszy dzień w złotówkach", "zł", _best(net)),
                                  ("sold", "Największa sprzedaż", "zł", _best(sold)), ("exp", "Najwięcej oddane do sieci", "kWh", _best(exp)),
                                  ("imp", "Najmniejszy pobór z sieci", "kWh", _best(imp, low=True))):
        if best:
            out["records"].append({"key": key, "name": name, "unit": unit, **best})
    y = today - timedelta(days=1)
    if zones and any((_v(v, "peak_import_kwh") or 0) > 0 for v in led.values()):
        out["streaks"].append({"key": "peak", "name": "Dni bez drogiego prądu", **streak({k: (_v(v, "peak_import_kwh") or 0) <= PEAK_FREE_KWH for k, v in led.items()}, y)})
    own = {k: x <= SELF_SHARE * float(st[k]["load"]) for k, x in imp}
    if any(own.values()):
        out["streaks"].append({"key": "own", "name": "Dni prawie bez sieci", **streak(own, y)})
    plus = {k: v > 0 for k, v in net}
    if any(plus.values()):
        out["streaks"].append({"key": "plus", "name": "Dni na plusie", **streak(plus, y)})
    return out


def fresh(res: dict[str, Any], yesterday: str) -> list[dict[str, Any]]:
    """Rekordy pobite wczoraj (do jednego powiadomienia)."""
    return [r for r in res.get("records") or [] if r["date"] == yesterday]
