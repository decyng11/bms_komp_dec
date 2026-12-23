"""Zużycie i koszty z Pstryka — tylko odczyt encji z zainstalowanej integracji Home Assistanta.

EMS celowo nie łączy się z API Pstryka: limit to 3 zapytania na godzinę (drugi klient z tym samym kluczem ryzykuje blokadę),
a regulamin API ogranicza udostępnianie go w cudzych rozwiązaniach. Obsługiwane: „Pstryk Energy” (balgerion/ha_Pstryk)
i „Pstryk AiO” (pstryk_aio).
"""
from __future__ import annotations

import math
from typing import Any

from homeassistant.helpers import entity_registry as er

_FIELDS = ("bought_kwh", "sold_kwh", "cost", "revenue", "balance")
_BALANCE_ATTRS = ("Energy bought", "Energy sold", "Buy cost", "Sell revenue", "Balance")
_AIO = {
    "today": ("consumption_daily_kwh", "production_daily_kwh", "daily_consumption_cost", "daily_production_yield", "billing_balance_daily_pln"),
    "month": ("consumption_monthly_kwh", "production_monthly_kwh", "consumption_monthly_cost_pln", "production_monthly_yield_pln",
              "billing_balance_monthly_pln"),
}
_PERIODS = {"today": "daily", "month": "monthly"}


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return round(x, 3) if math.isfinite(x) else None


def _state(hass, reg, platform: str, uid: str, fallback: str | None = None):
    eid = reg.async_get_entity_id("sensor", platform, uid) or fallback
    st = hass.states.get(eid) if eid else None
    return None if st is None or st.state in ("unknown", "unavailable") else st


def remember(memory: dict[str, Any], data: dict[str, Any] | None, now) -> bool:
    """Zapisuje sumy bieżącego miesiąca (integracja Pstryka nie trzyma poprzednich). True, gdy coś się zmieniło."""
    month = (data or {}).get("month")
    if not month or (now.day == 1 and now.hour == 0):       # tuż po północy encje mogą jeszcze pokazywać stary miesiąc
        return False
    key = f"{now.year:04d}-{now.month:02d}"
    if memory.get(key) == month:
        return False
    memory[key] = month
    for old in sorted(memory)[:-24]:
        del memory[old]
    return True


def summary(hass) -> dict[str, Any] | None:
    reg = er.async_get(hass)
    out: dict[str, Any] = {}
    for name, period in _PERIODS.items():
        st = _state(hass, reg, "pstryk", f"pstryk_financial_balance_{period}", f"sensor.pstryk_{period}_financial_balance")
        if st is not None:
            row = dict(zip(_FIELDS, (_num(st.attributes.get(a)) for a in _BALANCE_ATTRS)))
            if any(v is not None for v in row.values()):
                out[name] = row
    if out:
        return {"source": "Pstryk Energy", "today": out.get("today"), "month": out.get("month")}
    for name, uids in _AIO.items():
        states = [_state(hass, reg, "pstryk_aio", uid) for uid in uids]
        row = dict(zip(_FIELDS, (None if s is None else _num(s.state) for s in states)))
        if any(v is not None for v in row.values()):
            out[name] = row
    return {"source": "Pstryk AiO", "today": out.get("today"), "month": out.get("month")} if out else None
