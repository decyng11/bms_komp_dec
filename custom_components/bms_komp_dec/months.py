"""Tabela „Miesiąc po miesiącu” w Rachunku: kWh z licznika operatora (pełne miesiące) albo z pomiaru EMS, koszt wg cen EMS.

Czysta logika bez Home Assistanta. Koszt liczy ten sam silnik co Rachunek (energybill), tylko z okresem równym miesiącowi,
więc przy dłuższym okresie rozliczeniowym różni się trochę od faktury (inaczej schodzi depozyt i opłaty stałe)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from . import energybill

LIMIT = 12


def _next(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _meter(days: dict[str, Any], first: date) -> tuple[float, float | None] | None:
    """Suma z licznika operatora, tylko gdy ma każdą dobę miesiąca. Oddanie None, gdy choć jednej doby brakuje."""
    imp, exp, d = 0.0, 0.0, first
    while d < _next(first):
        row = days.get(d.isoformat())
        if not isinstance(row, (list, tuple)) or len(row) < 2 or row[0] is None:
            return None
        imp += float(row[0])
        exp = None if exp is None or row[1] is None else exp + float(row[1])
        d += timedelta(days=1)
    return round(imp, 1), None if exp is None else round(exp, 1)


def table(cfg_raw: Any, hours: dict[str, Any], now: datetime, meter_days: dict[str, Any] | None = None,
          pstryk: dict[str, Any] | None = None, limit: int = LIMIT) -> list[dict[str, Any]]:
    """Miesiące od najnowszego, najwyżej `limit`. Bieżący zawsze z pomiaru EMS (operator publikuje z opóźnieniem)."""
    cfg = dict(cfg_raw if isinstance(cfg_raw, dict) else {}, months=1, start_day=1, readings=[])
    res = energybill.compute(cfg, hours, now)
    this = now.date().replace(day=1).isoformat()[:7]
    raw: dict[str, list[float]] = {}                      # kWh jak na liczniku (bez bilansowania godzinowego)
    cur = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()[:13]
    for k, h in hours.items():
        rec = energybill._rec(h)
        if rec and k < cur:
            x = raw.setdefault(k[:7], [0.0, 0.0])
            x[0] += rec[0]
            x[1] += rec[1]
    rows: dict[str, dict[str, Any]] = {}
    for r in res["history"] + ([res["current"]] if res.get("current") else []):
        month = r["start"][:7]
        if not r["hours"]:
            continue
        first = date.fromisoformat(month + "-01")
        ongoing = month == this
        expected = (now.date().day - 1) * 24 + now.hour if ongoing else (_next(first) - first).days * 24
        rows[month] = {"month": month, "ongoing": ongoing, "src": "ems", "partial": r["hours"] < 0.98 * expected,
                       "import_kwh": round(raw.get(month, [0.0])[0], 1), "export_kwh": round(raw.get(month, [0.0, 0.0])[1], 1),
                       "cost": round(float(r["total"]), 2)}
    days = meter_days if isinstance(meter_days, dict) else {}
    for month in sorted({str(k)[:7] for k in days}):
        if month >= this:
            continue
        got = _meter(days, date.fromisoformat(month + "-01"))
        if got is None:
            continue
        row = rows.setdefault(month, {"month": month, "ongoing": False, "cost": None})
        row.update(src="meter", partial=False, import_kwh=got[0], export_kwh=got[1])
    out = [rows[k] for k in sorted(rows, reverse=True)][:limit]
    for row in out:
        row["pstryk"] = (pstryk or {}).get(row["month"])
    return out
