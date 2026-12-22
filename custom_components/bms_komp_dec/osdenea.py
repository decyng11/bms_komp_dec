"""Enea Operator, Portal Odbiorcy: godzinowy pobór i oddanie energii (tylko liczniki zdalnego odczytu). Nieoficjalnie.

Adresy i rozbiór odpowiedzi na podstawie home-assistant-enea (https://github.com/PanSzelescik/home-assistant-enea),
Copyright (c) 2026 PanSzelescik, licencja MIT — pełny tekst w THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from . import osd

NAME = "Enea"
BASE = "https://portalodbiorcy.operator.enea.pl/portalOdbiorcy/api"
_CONSUMED, _RETURNED, _HOURLY = 1, 5, 2
_WAW = ZoneInfo("Europe/Warsaw")


async def _json(request, method: str, url: str, body: Any = None) -> Any:
    status, text, _ = await osd.call(request, NAME, method, url, json=body)
    if status != 200:
        raise osd.OsdError(f"Enea odpowiedziała błędem {status}")
    try:
        return json.loads(text)
    except ValueError:
        raise osd.OsdError("Enea odpowiedziała w nieznanym formacie (przerwa albo zmiana portalu)") from None


async def _login(request, user: str, password: str) -> list[dict[str, str]]:
    status, _, _ = await osd.call(request, NAME, "POST", f"{BASE}/auth/login", json={"username": user, "password": password})
    if status in (401, 403):
        raise osd.OsdAuthError("Enea odrzuciła logowanie")
    if status != 200:
        raise osd.OsdError(f"Enea odpowiedziała błędem {status}")
    raw = await _json(request, "GET", f"{BASE}/user/ppes")
    out = []
    for m in raw if isinstance(raw, list) else []:
        if not isinstance(m, dict) or not str(m.get("id", "")).isdigit():
            continue
        group = m.get("tariffGroup")
        tariff = str((group or {}).get("name") or "") if isinstance(group, dict) else ""
        code = str(m.get("code") or m["id"])[:40]
        out.append({"id": str(m["id"]), "label": f"PPE {code}" + (f" ({tariff})" if tariff else ""), "tariff": tariff})
    if not out:
        raise osd.OsdError("na tym koncie Enei nie ma licznika do odczytu")
    return out


async def meters(request, user: str, password: str) -> list[dict[str, str]]:
    return await _login(request, user, password)


def _hours(body: Any) -> dict[str, dict[tuple, float]]:
    """{doba: {godzina: kWh}} z odpowiedzi zakresowej: godziny są w dłuższej z list, powtórzona godzina zimowa osobno."""
    if not isinstance(body, dict):
        return {}
    table, plain = body.get("valuesToTable") or [], body.get("values") or []
    use_table = len(table) > len(plain)
    lists = ((False, table if use_table else plain),
             (True, body.get("valuesWinterToTable" if use_table else "valuesWinter") or []))
    out: dict[str, dict[tuple, float]] = {}
    for winter, rows in lists:
        for row in rows if isinstance(rows, list) else []:
            try:
                end = datetime.fromtimestamp(float(row["integrationEnd"]) / 1000, timezone.utc)
                values = [x for x in (osd.value(i.get("value")) for i in row["items"]) if x is not None]
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
                continue
            if values:
                day = (end - timedelta(hours=1)).astimezone(_WAW).date().isoformat()
                out.setdefault(day, {})[(row.get("timeId"), winter)] = sum(values)
    return out


async def fetch(request, user: str, password: str, meter_id: str, days: list[date], pause) -> dict[str, Any]:
    found = await _login(request, user, password)
    meter = next((m for m in found if m["id"] == meter_id), None)
    if meter is None:
        raise osd.OsdError("wybrany licznik zniknął z konta — połącz ponownie")
    out: dict[str, Any] = {"tariff": meter["tariff"], "days": {}}
    if not days:
        return out
    first, last = min(days), max(days)
    got = {}
    for kind in (_CONSUMED, _RETURNED):
        got[kind] = _hours(await _json(request, "GET", f"{BASE}/consumption/{int(meter_id)}/{first}/{last}/{kind}/{_HOURLY}"))
    for day in days:
        key = day.isoformat()
        row = osd.day_row(got[_CONSUMED].get(key, {}), got[_RETURNED].get(key, {}))
        if row:
            out["days"][key] = row
    return out
