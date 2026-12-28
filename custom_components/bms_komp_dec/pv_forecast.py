"""Prognoza PV niezależna od integracji: Solcast albo Forecast.Solar.

Solcast podaje prognozę godzinową w atrybutach encji (detailedHourly / detailedForecast). Forecast.Solar ma
w encjach tylko sumy dzienne, a dane godzinowe udostępnia przez platformę „energy” Home Assistanta
(ta sama funkcja, z której korzysta panel Energia). Tu oba źródła są sprowadzone do jednej postaci:
{'YYYY-MM-DD': [24 wartości kWh/h]} oraz sumy dziennej w kWh.

Kilka wpisów Forecast.Solar (kilka połaci) jest sumowanych.
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .pvweek import PvWeek

_LOGGER = logging.getLogger(__name__)

FS_DOMAIN = "forecast_solar"
OM_DOMAIN = "open_meteo_solar_forecast"      # Open-Meteo Solar Forecast (HACS): ta sama platforma energy co Forecast.Solar
SRC_LABEL = {FS_DOMAIN: "Forecast.Solar", OM_DOMAIN: "Open-Meteo"}
FS_REFRESH_S = 600            # Forecast.Solar odświeża dane co 30–60 min; 10 min wystarczy
SOLCAST_DAY_ENTITIES = [      # (EN, PL) — dni 3–7 tylko Solcast
    ("sensor.solcast_pv_forecast_forecast_today", "sensor.solcast_pv_forecast_prognoza_na_dzisiaj"),
    ("sensor.solcast_pv_forecast_forecast_tomorrow", "sensor.solcast_pv_forecast_prognoza_na_jutro"),
    ("sensor.solcast_pv_forecast_forecast_day_3", "sensor.solcast_pv_forecast_prognoza_na_dzien_3"),
    ("sensor.solcast_pv_forecast_forecast_day_4", "sensor.solcast_pv_forecast_prognoza_na_dzien_4"),
    ("sensor.solcast_pv_forecast_forecast_day_5", "sensor.solcast_pv_forecast_prognoza_na_dzien_5"),
    ("sensor.solcast_pv_forecast_forecast_day_6", "sensor.solcast_pv_forecast_prognoza_na_dzien_6"),
    ("sensor.solcast_pv_forecast_forecast_day_7", "sensor.solcast_pv_forecast_prognoza_na_dzien_7"),
]
_ENERGY_TO_KWH = {"kwh": 1.0, "wh": 0.001, "mwh": 1000.0}


def _finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def state_kwh(hass: HomeAssistant, eid: str | None) -> float | None:
    """Stan encji energii w kWh (przeliczenie z Wh / MWh wg jednostki encji)."""
    st = hass.states.get(eid) if eid else None
    if not st or st.state in ("unknown", "unavailable", ""):
        return None
    try:
        val = float(st.state)
    except (TypeError, ValueError):
        return None
    unit = str((st.attributes or {}).get("unit_of_measurement") or "kWh").strip().lower()
    val *= _ENERGY_TO_KWH.get(unit, 1.0)
    return val if math.isfinite(val) and val >= 0 else None


def solcast_hourly(hass: HomeAssistant, eid: str | None, target: date, key: str | None = None) -> list[float | None] | None:
    """24 wartości kWh/h dla dnia target z atrybutów Solcast (moc średnia w okresie; okresy 30-min uśredniane)."""
    st = hass.states.get(eid) if eid else None
    if not st:
        return None
    attrs = st.attributes or {}
    arr = attrs.get("detailedHourly") or attrs.get("detailedForecast") or attrs.get("forecast")
    if not isinstance(arr, list):
        return None
    sums = [0.0] * 24
    counts = [0] * 24
    for item in arr:
        if not isinstance(item, dict):
            continue
        ps = item.get("period_start") or item.get("datetime")
        if not ps:
            continue
        try:
            dt = dt_util.parse_datetime(str(ps))
            if dt is None:
                continue
            dt = dt_util.as_local(dt)
            if dt.date() != target:
                continue
            if key:
                v = item.get(key)
            else:
                v = item.get("pv_estimate")
                if v is None:
                    v = item.get("estimate")
                if v is None:
                    v = item.get("power")
            if v is None:
                continue
            fv = float(v)
            if not math.isfinite(fv):
                continue
            sums[dt.hour] += fv
            counts[dt.hour] += 1
        except (ValueError, TypeError):
            continue
    hourly: list[float | None] = [(sums[h] / counts[h]) if counts[h] else None for h in range(24)]
    return hourly if any(v is not None for v in hourly) else None


SOLCAST_FULL_DAY_H = 20     # tyle godzin musi mieć prognoza godzinowa, by jej suma zastąpiła stan encji


def solcast_day_sum(hass: HomeAssistant, eid: str | None, d: date, key: str | None = None) -> float | None:
    """Suma dnia (kWh) z prognozy godzinowej Solcast (domyślnie środkowej, pv_estimate). None, gdy encja nie ma pełnej
    doby danych godzinowych. Stan encji Solcast zależy od jej ustawień (może pokazywać wariant pesymistyczny estimate10),
    a prognoza godzinowa zawsze zawiera wszystkie warianty — dlatego sumę dnia liczymy z niej."""
    arr = solcast_hourly(hass, eid, d, key)
    if not arr or sum(1 for v in arr if v is not None) < SOLCAST_FULL_DAY_H:
        return None
    return round(sum(v or 0.0 for v in arr), 2)


def solcast_variant(hass: HomeAssistant, eid: str | None, d: date) -> str | None:
    """Który wariant prognozy pokazuje stan encji Solcast: „estimate10” / „estimate90”, gdy wyraźnie odbiega od
    prognozy środkowej i zgadza się z wariantem skrajnym; None = środkowa albo nie da się ocenić."""
    state = state_kwh(hass, eid)
    mid = solcast_day_sum(hass, eid, d)
    if state is None or mid is None or mid < 0.5 or abs(state - mid) <= 0.1 * mid:
        return None
    for key in ("pv_estimate10", "pv_estimate90"):
        v = solcast_day_sum(hass, eid, d, key)
        if v is not None and abs(state - v) <= max(0.05, 0.03 * max(v, state)):
            return key.replace("pv_", "")
    return None


class PvForecast:
    """Wspólne źródło prognozy PV dla planera, rezerwy i karty."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._fs: dict[str, list[float]] = {}
        self._fs_at = 0.0
        self._fs_entries = 0
        self.fs_error: str | None = None
        self._om: dict[str, list[float]] = {}
        self._om_entries = 0
        self.om_error: str | None = None
        self.week = PvWeek(hass)                   # dni 3–7, gdy źródło podaje tylko dziś i jutro
        self.gaps = False                          # czy ostatnio brakowało któregoś z dni 3–7
        self.ensemble = False                      # przełącznik pv_ensemble: średnia ważona źródeł zamiast jednego
        self.weights: dict[str, float] = {}        # wagi źródeł z błędów ostatnich dni (insights.pv_source_weights)

    # ------------------------------------------------------------- Forecast.Solar
    def _fs_loaded_entries(self, domain: str = FS_DOMAIN) -> list:
        try:
            entries = self.hass.config_entries.async_entries(domain)
        except Exception:  # noqa: BLE001
            return []
        out = []
        for e in entries:
            st = getattr(getattr(e, "state", None), "value", getattr(e, "state", None))
            if st in (None, "loaded"):
                out.append(e)
        return out

    def has_forecast_solar(self) -> bool:
        return bool(self._fs_loaded_entries())

    def has_open_meteo(self) -> bool:
        return bool(self._fs_loaded_entries(OM_DOMAIN))

    async def async_refresh(self, force: bool = False) -> None:
        """Pobiera prognozę godzinową ze wszystkich wpisów Forecast.Solar i Open-Meteo Solar Forecast (co FS_REFRESH_S)."""
        now_ts = dt_util.now().timestamp()
        if self.gaps:
            await self.week.refresh(now_ts)
        if not force and self._fs_at and now_ts - self._fs_at < FS_REFRESH_S:
            return
        self._fs_at = now_ts
        days, used, err = await self._collect(FS_DOMAIN)
        if days is not None:
            self._fs, self._fs_entries, self.fs_error = days, used, err
        elif err:
            self.fs_error = err
        days, used, err = await self._collect(OM_DOMAIN)
        if days is not None:
            self._om, self._om_entries, self.om_error = days, used, err
        elif err:
            self.om_error = err

    async def _collect(self, domain: str) -> tuple[dict[str, list[float]] | None, int, str | None]:
        """(dni → 24 × kWh/h, liczba wpisów z danymi, błąd) dla integracji z platformą energy. days=None: zostają poprzednie dane."""
        entries = self._fs_loaded_entries(domain)
        if not entries:
            return {}, 0, None
        label = SRC_LABEL.get(domain, domain)
        try:
            if domain == FS_DOMAIN:
                from homeassistant.components.forecast_solar.energy import async_get_solar_forecast
            else:
                import importlib
                async_get_solar_forecast = importlib.import_module(f"custom_components.{domain}.energy").async_get_solar_forecast
        except Exception as err:  # noqa: BLE001
            return None, 0, f"brak platformy energy {label}: {err}"
        days: dict[str, list[float]] = {}
        used = 0
        for e in entries:
            try:
                res = await async_get_solar_forecast(self.hass, e.entry_id)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: %s %s: %s", label, e.entry_id, err)
                continue
            wh = (res or {}).get("wh_hours") if isinstance(res, dict) else None
            if not isinstance(wh, dict) or not wh:
                continue
            used += 1
            for ts, val in wh.items():
                try:
                    dt = ts if hasattr(ts, "tzinfo") else dt_util.parse_datetime(str(ts))
                    if dt is None or not _finite(val):
                        continue
                    dt = dt_util.as_local(dt)
                    days.setdefault(dt.date().isoformat(), [0.0] * 24)[dt.hour] += max(0.0, float(val)) / 1000.0
                except (TypeError, ValueError):
                    continue
        err = None if used else f"{label} nie zwrócił prognozy godzinowej"
        if used:
            return {k: [round(x, 4) for x in v] for k, v in days.items()}, used, None
        return None, 0, err

    def fs_hourly(self, d: date) -> list[float | None] | None:
        arr = self._fs.get(d.isoformat())
        return list(arr) if arr and any(x > 0 for x in arr) else None

    def fs_daily(self, d: date) -> float | None:
        arr = self.fs_hourly(d)
        return round(sum(x or 0.0 for x in arr), 2) if arr else None

    def _platform(self, eid: str | None) -> str | None:
        if not eid:
            return None
        try:
            from homeassistant.helpers import entity_registry as er
            ent = er.async_get(self.hass).async_get(eid)
            return ent.platform if ent else None
        except Exception:  # noqa: BLE001
            return None

    def is_fs_entity(self, eid: str | None) -> bool:
        return self._platform(eid) == FS_DOMAIN

    def is_om_entity(self, eid: str | None) -> bool:
        return self._platform(eid) == OM_DOMAIN

    def om_hourly(self, d: date) -> list[float | None] | None:
        arr = self._om.get(d.isoformat())
        return list(arr) if arr and any(x > 0 for x in arr) else None

    def om_daily(self, d: date) -> float | None:
        arr = self.om_hourly(d)
        return round(sum(x or 0.0 for x in arr), 2) if arr else None

    # ------------------------------------------------------------- wspólne API
    def source_hourly(self, eid: str | None, d: date) -> dict[str, list[float | None]]:
        """Godzinowe prognozy ze WSZYSTKICH dostępnych źródeł (Solcast, Forecast.Solar, Open-Meteo) — do zespołu i oceny źródeł."""
        out: dict[str, list[float | None]] = {}
        for label, arr in (("Solcast", solcast_hourly(self.hass, eid, d)), ("Forecast.Solar", self.fs_hourly(d)),
                           ("Open-Meteo", self.om_hourly(d))):
            if arr and len(arr) == 24 and any((x or 0) > 0 for x in arr):
                out[label] = list(arr)
        return out

    def source_daily(self, eid: str | None, d: date) -> dict[str, float]:
        return {k: round(sum(x or 0.0 for x in v), 2) for k, v in self.source_hourly(eid, d).items()}

    def blend_hourly(self, eid: str | None, d: date) -> tuple[list[float | None], str] | None:
        """Średnia ważona źródeł (wagi z błędów ostatnich dni, `self.weights`); None, gdy dostępne jest mniej niż 2 źródła."""
        src = self.source_hourly(eid, d)
        if len(src) < 2:
            return None
        w = {k: max(0.05, float(self.weights.get(k, 1.0))) for k in src}
        tot = sum(w.values())
        out = [round(sum((src[k][h] or 0.0) * w[k] for k in src) / tot, 3) for h in range(24)]
        return out, "Zespół (" + "+".join(f"{k} {w[k] / tot:.0%}" for k in src) + ")"

    def hourly(self, eid: str | None, d: date) -> tuple[list[float | None] | None, str | None]:
        """(24 × kWh/h, źródło) dla dnia d: atrybuty Solcast skonfigurowanej encji, a gdy ich brak — Forecast.Solar."""
        if self.ensemble:
            b = self.blend_hourly(eid, d)
            if b is not None:
                return b
        arr = solcast_hourly(self.hass, eid, d)
        if arr:
            return arr, "Solcast"
        pairs = [(self.fs_hourly, "Forecast.Solar"), (self.om_hourly, "Open-Meteo")]
        if self.is_om_entity(eid):                  # encja z Open-Meteo jako główna → jego profil ma pierwszeństwo przed Forecast.Solar
            pairs.reverse()
        for fn, label in pairs:
            arr = fn(d)
            if arr:
                return arr, label
        return None, None

    def daily_kwh(self, eid: str | None, d: date) -> float | None:
        """Suma dzienna (kWh): encja z konfiguracji (z przeliczeniem jednostki); dla Forecast.Solar — suma wszystkich
        połaci z prognozy godzinowej (encja jednego wpisu pokazuje tylko swoją połać)."""
        if self.ensemble:
            b = self.blend_hourly(eid, d)
            if b is not None:
                return round(sum(x or 0.0 for x in b[0]), 2)
        if self.is_fs_entity(eid) and self._fs_entries > 1:
            v = self.fs_daily(d)
            if v is not None:
                return v
        if self.is_om_entity(eid) and self._om_entries > 1:
            v = self.om_daily(d)
            if v is not None:
                return v
        v = solcast_day_sum(self.hass, eid, d)      # prognoza środkowa niezależnie od ustawień encji Solcast
        if v is not None:
            return v
        v = state_kwh(self.hass, eid)
        if v is None and self.is_fs_entity(eid):
            v = self.fs_daily(d)
        if v is None and self.is_om_entity(eid):
            v = self.om_daily(d)
        return v

    def day_range(self, eid: str | None, d: date) -> tuple[float, float] | None:
        """Pesymistyczna i optymistyczna suma dnia (kWh) z prognozy Solcast (pv_estimate10 / pv_estimate90), jeśli ją ma."""
        lo = solcast_hourly(self.hass, eid, d, "pv_estimate10")
        hi = solcast_hourly(self.hass, eid, d, "pv_estimate90")
        if not lo or not hi:
            return None
        return round(sum(v or 0.0 for v in lo), 2), round(sum(v or 0.0 for v in hi), 2)

    def source(self, eid: str | None) -> str | None:
        today = dt_util.now().date()
        return self.hourly(eid, today)[1] or self.hourly(eid, today + timedelta(days=1))[1] or (
            "Forecast.Solar" if self.is_fs_entity(eid) else "Open-Meteo" if self.is_om_entity(eid) else ("Solcast" if eid and "solcast" in eid else None))

    def card_payload(self, eid_today: str | None, eid_tomorrow: str | None) -> dict[str, Any]:
        """Atrybuty dla karty: prognoza godzinowa dziś/jutro i sumy do 7 dni (ta sama, której używa planer)."""
        today = dt_util.now().date()
        out: dict[str, Any] = {"pv_forecast_source": self.source(eid_today)}
        for key, eid, off in (("pv_hourly_today", eid_today, 0), ("pv_hourly_tomorrow", eid_tomorrow, 1)):
            arr = self.hourly(eid, today + timedelta(days=off))[0]
            out[key] = [None if v is None else round(float(v), 3) for v in arr] if arr else None
        daily = []
        for i in range(7):
            d = today + timedelta(days=i)
            if i == 0:
                v = self.daily_kwh(eid_today, d)
            elif i == 1:
                v = self.daily_kwh(eid_tomorrow, d)
            else:
                v = None
                for cand in SOLCAST_DAY_ENTITIES[i]:
                    v = solcast_day_sum(self.hass, cand, d)
                    if v is None:
                        v = state_kwh(self.hass, cand)
                    if v is not None:
                        break
                if v is None:
                    v = self.fs_daily(d)
                if v is None:
                    v = self.om_daily(d)
            row: dict[str, Any] = {"date": d.isoformat(), "kwh": None if v is None else round(v, 2)}
            eids = [eid_today] if i == 0 else [eid_tomorrow] if i == 1 else list(SOLCAST_DAY_ENTITIES[i])
            for cand in eids:
                rng = self.day_range(cand, d)
                if rng:
                    row["lo"], row["hi"] = rng
                    break
            daily.append(row)
        self.gaps = any(r["kwh"] is None for r in daily[2:])
        if self.gaps:
            self.week.fill(daily, today)
        out["pv_daily"] = daily
        out["pv_entity_variant"] = solcast_variant(self.hass, eid_today, today) or solcast_variant(
            self.hass, eid_tomorrow, today + timedelta(days=1))
        # porównanie źródeł: Solcast (prognoza środkowa) i Forecast.Solar na dziś i jutro
        src = []
        sol = [solcast_day_sum(self.hass, e, today + timedelta(days=i)) for i, e in enumerate((eid_today, eid_tomorrow))]
        if any(v is not None for v in sol):
            src.append({"name": "Solcast", "today": sol[0], "tomorrow": sol[1]})
        fs = [self.fs_daily(today + timedelta(days=i)) for i in (0, 1)]
        if any(v is not None for v in fs):
            src.append({"name": "Forecast.Solar", "today": fs[0], "tomorrow": fs[1]})
        om = [self.om_daily(today + timedelta(days=i)) for i in (0, 1)]
        if any(v is not None for v in om):
            src.append({"name": "Open-Meteo", "today": om[0], "tomorrow": om[1]})
        out["pv_sources"] = src
        return out
