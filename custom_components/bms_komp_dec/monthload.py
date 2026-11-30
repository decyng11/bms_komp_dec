"""Zużycie domu w miesiącu: realne (do dziś) obok prognozy, suma i szacunek na koniec miesiąca."""
from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Callable


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def build(days: dict[str, float], issued: dict[str, float], predict: Callable[[date], float | None], today: date) -> dict[str, Any]:
    """days: dzienne zużycie (kWh), dziś = dotychczasowe; issued: prognozy wydane z wyprzedzeniem (do porównania z realnym);
    predict(d): prognoza całej doby d (dla dziś: cała doba, nie reszta)."""
    last = calendar.monthrange(today.year, today.month)[1]
    rows, so_far, rest = [], 0.0, 0.0
    n_act = 0
    for dn in range(1, last + 1):
        d = date(today.year, today.month, dn)
        iso = d.isoformat()
        act = _num(days.get(iso)) if d <= today else None
        if d < today:
            fc = _num(issued.get(iso))
        else:
            try:
                fc = _num(predict(d))
            except Exception:  # noqa: BLE001
                fc = None
        if act is not None:
            so_far += act
            n_act += 1
        if d == today:
            rest += max(0.0, (fc or 0.0) - (act or 0.0))
        elif d > today:
            rest += fc or 0.0
        rows.append({"date": iso, "act": None if act is None else round(act, 1), "fc": None if fc is None else round(fc, 1),
                     "today": d == today, "future": d > today})
    py, pm = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    prev = [_num(v) for k, v in days.items() if k[:7] == f"{py:04d}-{pm:02d}"]
    prev = [v for v in prev if v is not None]
    return {
        "rows": rows,
        "so_far": round(so_far, 1), "rest": round(rest, 1), "total": round(so_far + rest, 1),
        "avg_day": round(so_far / n_act, 1) if n_act else None,
        "prev_total": round(sum(prev), 1) if len(prev) >= 20 else None,
        "days_left": last - today.day,
    }
