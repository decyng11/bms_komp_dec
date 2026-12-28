"""Prognoza PV na dni, których nie podaje źródło prognozy (Forecast.Solar za darmo daje tylko dziś i jutro).

Nasłonecznienie każdego dnia (ostatni miesiąc i 7 dni naprzód) jest z Open-Meteo. Ile kWh dają z niego te panele, wychodzi
z ostatnich dni: produkcja / nasłonecznienie, z większą wagą dni świeżych i podobnie jasnych. Zanim zbierze się historia,
wystarcza prognoza na dziś i jutro. To szacunek do podglądu: plan ładowania i sprzedaży liczy dziś i jutro tak jak dotąd."""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any

_LOGGER = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
EVERY_S, RETRY_S = 3 * 3600, 1800
PAST_DAYS = 30
MIN_DAYS = 3
MIN_SUN = 0.3                # MJ/m²: poniżej (śnieg, brak danych) dzień niczego nie uczy
SPREAD = 0.35                # typowy błąd prognozy słońca na kilka dni naprzód


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def parse(raw: Any) -> dict[str, float]:
    """Odpowiedź Open-Meteo → {data: MJ/m² na dobę}."""
    d = raw.get("daily") if isinstance(raw, dict) else None
    if not isinstance(d, dict):
        return {}
    out = {}
    for day, v in zip(d.get("time") or [], d.get("shortwave_radiation_sum") or []):
        x = _num(v)
        if isinstance(day, str) and x is not None and x >= 0:
            out[day[:10]] = x
    return out


def estimate(sun: dict[str, float], made: dict[str, float], known: dict[str, float], day: date, today: date) -> float | None:
    """Produkcja (kWh) dnia `day`: nasłonecznienie × ile kWh z 1 MJ/m² dają te panele (mediana ważona)."""
    s = sun.get(day.isoformat())
    if s is None:
        return None
    pairs = []
    for src, w0 in ((made, 1.0), (known, 0.5)):
        for d, kwh in src.items():
            r, v = sun.get(d), _num(kwh)
            if r is None or r < MIN_SUN or v is None or v <= 0:
                continue
            age = max(0, (today - date.fromisoformat(d)).days)
            pairs.append((v / r, w0 * 0.95 ** age * math.exp(-abs(math.log(r / max(s, MIN_SUN))) / 0.7), src is made))
    if sum(1 for p in pairs if p[2]) < MIN_DAYS:
        pairs = [p for p in pairs if not p[2]]             # za krótka historia: tylko prognoza na dziś i jutro
    if not pairs:
        return None
    pairs.sort()
    half, acc = sum(p[1] for p in pairs) / 2.0, 0.0
    for k, w, _m in pairs:
        acc += w
        if acc >= half:
            return round(s * k, 2)
    return round(s * pairs[-1][0], 2)


class PvWeek:
    def __init__(self, hass, fetch=None) -> None:
        self.hass = hass
        self.sun: dict[str, float] = {}
        self.made = None                                    # funkcja: () -> {data: kWh} z ostatnich dni
        self.error: str | None = None
        self._next = 0.0
        self._fetch = fetch or self._get_json

    async def _get_json(self, params: dict[str, str]) -> Any:
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        import asyncio

        async with asyncio.timeout(20):
            async with async_get_clientsession(self.hass).get(URL, params=params) as r:
                if r.status != 200:
                    raise ValueError(f"serwer odpowiedział kodem {r.status}")
                return await r.json(content_type=None)

    async def refresh(self, ts: float) -> None:
        if ts < self._next:
            return
        c = getattr(self.hass, "config", None)
        try:
            lat, lon = float(c.latitude), float(c.longitude)
        except (AttributeError, TypeError, ValueError):
            return
        if (lat, lon) == (0.0, 0.0):
            return
        self._next = ts + RETRY_S
        try:
            sun = parse(await self._fetch({"latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}", "daily": "shortwave_radiation_sum",
                                           "timezone": "auto", "past_days": str(PAST_DAYS), "forecast_days": "8"}))
            if not sun:
                raise ValueError("pusta odpowiedź")
            self.sun, self.error, self._next = sun, None, ts + EVERY_S
        except Exception as err:  # noqa: BLE001
            self.error = str(err) or type(err).__name__
            _LOGGER.debug("EMS: nasłonecznienie na 7 dni: %s", err)

    def fill(self, daily: list[dict[str, Any]], today: date) -> None:
        """Uzupełnia puste dni 3–7 w wierszach prognozy; dni ze źródła zostają bez zmian."""
        if not self.sun:
            return
        try:
            made = dict(self.made() or {}) if self.made else {}
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: historia PV do prognozy 7 dni: %s", err)
            made = {}
        known = {r["date"]: r["kwh"] for r in daily if r.get("kwh")}
        for i, row in enumerate(daily):
            if i < 2 or row.get("kwh") is not None:
                continue
            v = estimate(self.sun, made, known, today + timedelta(days=i), today)
            if v is not None:
                row.update(kwh=v, wx=True, lo=round(v * (1 - SPREAD), 2), hi=round(v * (1 + SPREAD), 2))
