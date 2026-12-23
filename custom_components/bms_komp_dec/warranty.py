"""Licznik gwarancji baterii: ile cykli i energii bateria już oddała i który warunek gwarancji (czas, cykle, energia) skończy się pierwszy.

Cykl = energia oddana równa pojemności ustawionej w konfiguracji. To szacunek dla właściciela — producent liczy po swojemu."""
from __future__ import annotations

import math
import statistics
from datetime import date, timedelta
from typing import Any

AVG_DAYS = 90
MIN_DAYS = 14                        # tyle pełnych dób potrzeba, żeby mówić o tempie zużycia
LIMITS = {"years": 40, "cycles": 100_000, "mwh": 10_000}
NAMES = {"years": "lata gwarancji", "cycles": "liczba cykli", "mwh": "energia (MWh)"}


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _date(v: Any) -> date | None:
    try:
        return date.fromisoformat(v) if isinstance(v, str) and len(v) == 10 else None
    except ValueError:
        return None


def validate(data: dict[str, Any], today: date) -> dict[str, Any]:
    """Ustawienia z panelu; ValueError z opisem po polsku."""
    since = data.get("since") or ""
    if since:
        d = _date(since)
        if d is None or d.year < 2000 or d > today:
            raise ValueError("data uruchomienia w formacie RRRR-MM-DD, nie z przyszłości")
    out: dict[str, Any] = {"since": since}
    for key, top in LIMITS.items():
        v = _num(data.get(key, 0))
        if v is None or not 0 <= v <= top:
            raise ValueError(f"{NAMES[key]}: liczba od 0 do {top}")
        out[key] = int(v) if key == "cycles" else round(v, 2)
    return out


def _add_years(start: date, years: float) -> date:
    if years == int(years):
        try:
            return start.replace(year=start.year + int(years))
        except ValueError:                                  # 29 lutego
            return start.replace(year=start.year + int(years), day=28)
    return start + timedelta(days=round(years * 365.25))


def compute(cfg: Any, total_kwh: float | None, days: dict[str, Any], cap_kwh: float, today: date) -> dict[str, Any]:
    cfg = cfg if isinstance(cfg, dict) else {}
    since = _date(cfg.get("since"))
    want = {k: max(0.0, _num(cfg.get(k)) or 0.0) for k in LIMITS}
    dis = {d: _num(v.get("dis")) for d, v in (days or {}).items() if _date(d) and isinstance(v, dict)}
    dis = {d: v for d, v in dis.items() if v is not None and v >= 0}
    recent = [v for d, v in dis.items() if (today - timedelta(days=AVG_DAYS)).isoformat() <= d < today.isoformat()]
    daily = statistics.fmean(recent) if len(recent) >= MIN_DAYS else None

    total, source, since_data = _num(total_kwh), None, None
    if total is not None and total > 0:
        source = "falownik"
    elif sum(dis.values()) > 0:
        total, source, since_data = sum(dis.values()), "ems", min(dis)      # tylko to, co EMS widział: „co najmniej”
    else:
        total = None
    cap = _num(cap_kwh) or 0.0
    cycles = total / cap if total is not None and cap > 0 else None

    limits: list[dict[str, Any]] = []

    def add(lid: str, limit: float, used: float, left: float | None, ends: date | None = None) -> None:
        if ends is None and left is not None and left < 100:
            ends = today + timedelta(days=round(left * 365.25))
        limits.append({"id": lid, "limit": limit, "used": round(used, 1), "pct": round(used / limit * 100),
                       "left_years": None if left is None else round(max(0.0, left), 2), "ends": ends.isoformat() if ends else None})

    def by_pace(remaining_kwh: float) -> float | None:
        if remaining_kwh <= 0:
            return 0.0
        return remaining_kwh / daily / 365.25 if daily else None

    if want["years"] and since:
        used = max(0, (today - since).days) / 365.25
        add("years", want["years"], used, want["years"] - used, _add_years(since, want["years"]))
    if want["cycles"] and cycles is not None:
        add("cycles", int(want["cycles"]), cycles, by_pace((want["cycles"] - cycles) * cap))
    if want["mwh"] and total is not None:
        add("mwh", want["mwh"], total / 1000.0, by_pace(want["mwh"] * 1000.0 - total))

    known = [x for x in limits if x["left_years"] is not None]
    return {
        "set": bool((want["years"] and since) or want["cycles"] or want["mwh"]),
        "cfg": {"since": since.isoformat() if since else "", "years": want["years"], "cycles": int(want["cycles"]), "mwh": want["mwh"]},
        "source": source, "from": since_data,
        "used_kwh": None if total is None else round(total, 1),
        "used_cycles": None if cycles is None else round(cycles, 1),
        "daily_kwh": None if daily is None else round(daily, 1),
        "limits": limits,
        "first": min(known, key=lambda x: x["left_years"])["id"] if known else None,
        "expired": any(x["left_years"] == 0.0 for x in known),
    }
