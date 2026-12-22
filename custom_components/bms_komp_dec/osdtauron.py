"""Tauron Dystrybucja, eLicznik: godzinowy pobór i oddanie energii. Nieoficjalnie — Tauron może to w każdej chwili zmienić.

Logowanie, adresy i format zapytań na podstawie Home-Assistant-custom-components-Tauron-AMIplus
(https://github.com/PiotrMachowski/Home-Assistant-custom-components-Tauron-AMIplus), Copyright (c) 2023 Piotr Machowski,
licencja MIT — pełny tekst w THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from typing import Any
from urllib.parse import urljoin, urlsplit

from . import osd

NAME = "Tauron"
LOGIN = "https://logowanie.tauron-dystrybucja.pl/login"
SERVICE = "https://elicznik.tauron-dystrybucja.pl"
DOMAINS = ("tauron-dystrybucja.pl", "tauron.pl")
PAUSE_S = 0.5                                   # przerwa między zapytaniami o kolejne doby
_HEADERS = {"cache-control": "no-cache"}
_LIMIT_TEXT = "Przekroczono maksymalną liczbę logowań"
_FORM = 'id="kc-form-login"'


def _allowed(url: str) -> bool:
    if "\\" in url or "@" in url.split("?")[0]:
        return False
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return (parts.scheme == "https" and parts.netloc.lower() in (host, host + ":443")
            and any(host == d or host.endswith("." + d) for d in DOMAINS))


async def _follow(request, method: str, url: str, data: dict | None = None) -> tuple[int, str]:
    """Żądanie z ręcznie sprawdzanymi przekierowaniami: tylko adresy Taurona po https, hasło nigdy nie jest powtarzane."""
    for _ in range(12):
        status, text, location = await osd.call(request, NAME, method, url, data=data, headers=_HEADERS)
        if not (300 <= status < 400 and location):
            return status, text
        url = urljoin(url, location)
        if not _allowed(url) or (status in (307, 308) and data is not None):
            raise osd.OsdError("Tauron przekierował pod nieznany adres — przerwałem")
        method, data = "GET", None
    raise osd.OsdError("Tauron: zbyt wiele przekierowań")


def _meters(page: str) -> list[dict[str, str]]:
    out = []
    for m in re.finditer(r"""<option\b([^>]*data-data='\{[^']*\}'[^>]*)>(.*?)</option>""", page):
        ident = re.search(r'value="([\d_]+)"', m.group(1))
        kind = re.search(r'"type":\s*"([^"]*)"', m.group(1))
        if ident:
            label = " ".join(html.unescape(m.group(2)).split())[:120]
            out.append({"id": ident.group(1), "label": label or ident.group(1), "kind": kind.group(1) if kind else ""})
    return out


async def _login(request, user: str, password: str) -> list[dict[str, str]]:
    status, page = await _follow(request, "GET", f"{LOGIN}?service={SERVICE}")
    form = re.search(r'<form[^>]+id="kc-form-login"[^>]+action="([^"]+)"', page)
    if status != 200 or not form:
        raise osd.OsdError("Tauron nie pokazał formularza logowania (przerwa albo zmiana strony)")
    action = html.unescape(form.group(1))
    if not _allowed(action):
        raise osd.OsdError("Formularz logowania wskazuje nieznany adres — hasła nie wysłałem")
    status, page = await _follow(request, "POST", action, {"username": user, "password": password, "credentialId": ""})
    if _LIMIT_TEXT in page:
        raise osd.OsdLimitError("Tauron: przekroczono liczbę logowań")
    if _FORM in page or status in (401, 403):
        raise osd.OsdAuthError("Tauron odrzucił logowanie")
    if status != 200:
        raise osd.OsdError(f"Tauron odpowiedział błędem {status}")
    found = _meters(page)
    if not found:
        raise osd.OsdError("Po zalogowaniu Tauron nie pokazał żadnego licznika")
    return found


async def meters(request, user: str, password: str) -> list[dict[str, str]]:
    return await _login(request, user, password)


async def _day(request, url: str, day: date, direction: str) -> dict[int, float]:
    text_day = day.strftime("%d.%m.%Y")
    status, text = await _follow(request, "POST", url, {"from": text_day, "to": text_day, "profile": "full time",
                                                        "type": direction, "energy": "1" if direction == "consum" else "2"})
    if _LIMIT_TEXT in text:
        raise osd.OsdLimitError("Tauron: przekroczono liczbę logowań")
    if status != 200:
        raise osd.OsdError(f"Tauron odpowiedział błędem {status}")
    try:
        body: Any = json.loads(text)
        rows = body["data"]["allData"] if body.get("success") is True else []
    except (ValueError, TypeError, KeyError, AttributeError):
        return {}
    out: dict[int, float] = {}
    for n, row in enumerate(rows if isinstance(rows, list) else []):
        if isinstance(row, dict) and row.get("Status") is not None:
            kwh = osd.value(row.get("EC"))
            if kwh is not None:
                out[n] = kwh
    return out


async def fetch(request, user: str, password: str, meter_id: str, days: list[date], pause) -> dict[str, Any]:
    found = await _login(request, user, password)
    meter = next((m for m in found if m["id"] == meter_id), None)
    if meter is None:
        raise osd.OsdError("wybrany licznik zniknął z konta — połącz ponownie")
    status, text = await _follow(request, "POST", f"{SERVICE}/ustaw_punkt", {"site[client]": meter_id})
    if status != 200:
        raise osd.OsdError(f"Tauron odpowiedział błędem {status}")
    tariff = re.search(r"[^_]Tariff: '(.*?)'", text)
    url = SERVICE + ("/energia/wo/api" if meter["kind"] == "WO" else "/energia/api")
    out: dict[str, Any] = {"tariff": tariff.group(1) if tariff else "", "days": {}}
    try:
        for day in days:
            imp = await _day(request, url, day, "consum")
            await pause(PAUSE_S)
            exp = await _day(request, url, day, "oze")
            await pause(PAUSE_S)
            row = osd.day_row(imp, exp)
            if row:
                out["days"][day.isoformat()] = row
    except osd.OsdError as err:
        err.partial = out
        raise
    return out
