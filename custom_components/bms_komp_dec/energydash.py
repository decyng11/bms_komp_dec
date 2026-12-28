"""Dane dla ekranu „Energia” w karcie: złotówki i prognoza PV dla wybranego zakresu dni.

Energię (kWh) karta bierze wprost ze statystyk recordera. Tu jest tylko to, czego tam nie ma: przychód i koszt
(księga EMS — 400 dni, godziny z Insights — 62 dni) oraz prognoza PV zapisana rano danego dnia (90 dni) i bieżąca
na dziś i jutro. Funkcje są czyste — dostają gotowe słowniki.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

MAX_DAYS = 1100          # tyle dni najwyżej w jednym zapytaniu
HOUR_DAYS = 2            # godziny tylko dla krótkich zakresów (tak jak wykres godzinowy w karcie)
_IMP, _EXP, _BUY_S, _BUY_T, _SELL_S, _SELL_T = 2, 3, 6, 7, 8, 9      # pola koszyka godzinowego Insights


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def parse_range(start: Any, end: Any, today: date) -> tuple[date, date]:
    def one(v: Any) -> date | None:
        try:
            return date.fromisoformat(str(v)[:10])
        except (TypeError, ValueError):
            return None
    a, b = one(start), one(end)
    a = a or b or today
    b = b or a
    if b < a:
        a, b = b, a
    if (b - a).days >= MAX_DAYS:
        a = b - timedelta(days=MAX_DAYS - 1)
    return a, b


def _hour_money(x: list | None) -> list[float] | None:
    if not x:
        return None
    imp, exp = _num(x[_IMP]) or 0.0, _num(x[_EXP]) or 0.0
    buy = x[_BUY_S] / x[_BUY_T] if x[_BUY_T] > 0 else 0.0
    sell = x[_SELL_S] / x[_SELL_T] if x[_SELL_T] > 0 else 0.0
    return [round(exp * sell, 3), round(imp * buy, 3)]


def _hour_series(x: list | None) -> list[float | None] | None:
    """[zużycie, PV, eksport (kWh w godzinie = średnie kW), SOC na koniec godziny, cena sprzedaży] do wykresu mocy z wielu dni."""
    if not x:
        return None
    sell = x[_SELL_S] / x[_SELL_T] if x[_SELL_T] > 0 else None
    return [None if v is None else round(v, 3) for v in (_num(x[0]), _num(x[1]), _num(x[_EXP]), _num(x[10]), sell)]


def _hours24(v: Any) -> list[float | None] | None:
    if not isinstance(v, list) or len(v) != 24:
        return None
    out = [None if _num(x) is None else round(float(x), 3) for x in v]
    return out if any(x is not None for x in out) else None


def build(ledger_days: dict[str, dict], buckets_of: Callable[[str], list], fc: dict[str, dict], today: date,
          start: date, end: date, live_fc: Callable[[int], list | None], series: bool = False) -> dict[str, Any]:
    """{"money": {"days": {dzień: [przychód, koszt]}, "hours": {dzień: [[przychód, koszt] | None] * 24}},
    "forecast": {"days": {dzień: kWh}, "hours": {dzień: [kWh | None] * 24}}}."""
    money_days: dict[str, list[float]] = {}
    money_hours: dict[str, list] = {}
    fc_days: dict[str, float] = {}
    fc_hours: dict[str, list] = {}
    n = (end - start).days + 1
    for i in range(n):
        d = start + timedelta(days=i)
        k = d.isoformat()
        row = ledger_days.get(k)
        if row:
            money_days[k] = [round(_num(row.get("revenue")) or 0.0, 3), round(_num(row.get("cost")) or 0.0, 3)]
        rec = fc.get(k) or {}
        hourly = _hours24(rec.get("pv_fc_h"))
        daily = _num(rec.get("pv_fc"))
        offset = (d - today).days
        if offset in (0, 1) and (hourly is None or offset == 1):
            try:
                hourly = _hours24(live_fc(offset)) or hourly
            except Exception:  # noqa: BLE001  — brak prognozy nie może zepsuć całego ekranu
                pass
        if daily is None and hourly is not None:
            daily = sum(x for x in hourly if x is not None)
        if daily is not None and offset <= 1:
            fc_days[k] = round(daily, 2)
        if n <= HOUR_DAYS:
            if d <= today:
                hours = [_hour_money(x) for x in buckets_of(k)]
                if any(x is not None for x in hours):
                    money_hours[k] = hours
            if hourly is not None and offset <= 1:
                fc_hours[k] = hourly
    out = {"money": {"days": money_days, "hours": money_hours}, "forecast": {"days": fc_days, "hours": fc_hours}}
    if series:
        rows = {(start + timedelta(days=i)).isoformat(): None for i in range(n) if start + timedelta(days=i) <= today}
        out["series"] = {k: v for k in rows if (v := [_hour_series(x) for x in buckets_of(k)]) and any(x is not None for x in v)}
    return out
