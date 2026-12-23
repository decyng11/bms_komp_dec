"""Strażnik pompy ciepła: grzałka i dużo większe zużycie niż zwykle przy podobnej temperaturze. Niczym nie steruje.

Czujniki HeishaMon (Panasonic Aquarea) wykrywamy po końcówce nazwy, więc przedrostek MQTT może być dowolny. Moc z zakładki
„Urządzenia” (kategorie pompy ciepła) ma pierwszeństwo, bo to prawdziwy licznik, a HeishaMon podaje szacunek w skokach."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .devices import _POWER_UNITS, _unit_scaled
from .helpers import is_num

_HEATERS = ("_main_internal_heater_state", "_main_external_heater_state")
_STERIL = "_main_sterilization_state"
_POWER = ("_main_heat_power_consumption", "_main_dhw_power_consumption", "_main_cool_power_consumption")
_OUTSIDE = "_main_outside_temp"
_METER_CATEGORIES = ("heat_pump", "heat_pump_dhw")

HEATER_MIN_S = 300                 # krótsze załączenia to zwykle odszranianie
MAX_GAP_S = 300                    # dłuższa przerwa w odczytach nie jest liczona
MIN_COVER_S = 20 * 3600            # doba z większą dziurą nie wchodzi do porównań
HIST_DAYS = 120
SIMILAR_T = 2.0                    # ± °C
MIN_SIMILAR = 5
MIN_EXTRA_KWH = 3.0                # mniejsza różnica to szum
REPORT_HOUR = 8                    # o zużyciu z wczoraj mówimy rano, nie o północy


def sources(hass, devices: list) -> dict[str, Any]:
    def ends(domain: str, tail: str) -> list[str]:
        return sorted(e for e in hass.states.async_entity_ids(domain) if e.endswith(tail))

    power = [e for tail in _POWER for e in ends("sensor", tail)]
    meters = []
    for d in devices or []:
        eid = d.get("power_eid") if isinstance(d, dict) and d.get("category") in _METER_CATEGORIES else None
        if eid and eid not in meters:
            meters.append(eid)
    temp = ends("sensor", _OUTSIDE)
    return {"power": meters or power, "meter": bool(meters),
            "heater": [e for tail in _HEATERS for e in ends("binary_sensor", tail)],
            "ster": ends("switch", _STERIL) or ends("binary_sensor", _STERIL),
            "temp": temp[0] if temp else None}


def _on(hass, eids: list[str]) -> bool:
    return any((st := hass.states.get(e)) is not None and st.state == "on" for e in eids)


def outside_temp(hass, src: dict) -> float | None:
    if src.get("temp"):
        st = hass.states.get(src["temp"])
        raw = None if st is None else st.state
    else:
        ids = sorted(hass.states.async_entity_ids("weather"))
        st = hass.states.get(ids[0]) if ids else None
        raw = None if st is None else st.attributes.get("temperature")
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if -60.0 < v < 60.0 else None


def _power_w(hass, src: dict) -> float | None:
    vals = [_unit_scaled(hass, e, _POWER_UNITS, "W") for e in src["power"]]
    vals = [v for v in vals if v is not None]
    return max(0.0, sum(vals)) if vals else None


def _close_day(st: dict, days: list, pct: float) -> None:
    """Zamyka zebraną dobę i przygotowuje komunikat na rano, jeśli zużycie odbiega od dni o podobnej temperaturze."""
    if not st.get("day") or float(st.get("cover") or 0) < MIN_COVER_S or not st.get("t_n"):
        return
    rec = {"d": st["day"], "kwh": round(float(st.get("wh") or 0.0) / 1000.0, 2), "t": round(st["t_sum"] / st["t_n"], 1), "ster": bool(st.get("ster"))}
    base = sorted(x["kwh"] for x in days if not x.get("ster") and is_num(x.get("kwh")) and is_num(x.get("t")) and abs(x["t"] - rec["t"]) <= SIMILAR_T)
    days.append(rec)
    del days[:-HIST_DAYS]
    if rec["ster"] or len(base) < MIN_SIMILAR:
        return
    n = len(base)
    usual = base[n // 2] if n % 2 else (base[n // 2 - 1] + base[n // 2]) / 2.0
    if rec["kwh"] > usual * (1.0 + pct / 100.0) and rec["kwh"] - usual >= MIN_EXTRA_KWH:
        st["msg_day"] = rec["d"]
        st["msg"] = (f"Wczoraj pompa zużyła {rec['kwh']:.0f} kWh, a przy podobnej temperaturze (ok. {rec['t']:.0f} °C) zwykle {usual:.0f} kWh "
                     f"(mediana z {n} dni). Sprawdź, czy nie pracowała grzałka, oraz ustawienia temperatur i krzywą grzewczą.")


def step(state: dict, hass, src: dict, now: datetime, pct: float) -> list[tuple[str, str, str]]:
    """Jeden krok (co 30 s). Zwraca komunikaty do wysłania: (klucz, tytuł, treść)."""
    if not src["power"] and not src["heater"]:
        return []
    out: list[tuple[str, str, str]] = []
    st = state.get("hp_watch")
    if not isinstance(st, dict):
        st = state["hp_watch"] = {}
    days = state.get("hp_days")
    if not isinstance(days, list):
        days = state["hp_days"] = []
    ts, today = now.timestamp(), now.date().isoformat()
    temp = outside_temp(hass, src)

    if st.get("day") != today:
        _close_day(st, days, pct)
        st.update(day=today, wh=0.0, cover=0.0, t_sum=0.0, t_n=0, ster=False)

    ster = _on(hass, src["ster"])
    if ster:
        st["ster"] = True

    last = st.get("last")
    st["last"] = ts
    watts = _power_w(hass, src)
    if watts is not None and is_num(last) and 0 < ts - last <= MAX_GAP_S:
        dt = ts - last
        st["wh"] = float(st.get("wh") or 0.0) + watts * dt / 3600.0
        if temp is not None:
            st["cover"] = float(st.get("cover") or 0.0) + dt
            st["t_sum"] = float(st.get("t_sum") or 0.0) + temp
            st["t_n"] = int(st.get("t_n") or 0) + 1

    if _on(hass, src["heater"]) and not ster:
        if not is_num(st.get("heater_since")):
            st["heater_since"] = ts
        elif ts - st["heater_since"] >= HEATER_MIN_S and st.get("heater_day") != today:
            st["heater_day"] = today
            cold = f" Na zewnątrz {temp:.0f} °C." if temp is not None else ""
            out.append(("hp_heater", "🔥 EMS: włączyła się grzałka pompy ciepła",
                        f"Grzałka elektryczna pracuje od 5 min.{cold} Daje 1 kWh ciepła z 1 kWh prądu, a sprężarka zwykle 2–4 razy więcej."))
    else:
        st["heater_since"] = None

    yesterday = (now.date() - timedelta(days=1)).isoformat()
    if st.get("msg") and now.hour >= REPORT_HOUR:
        if st.get("msg_day") == yesterday:
            out.append(("hp_usage", "♨️ EMS: pompa ciepła zużyła więcej niż zwykle", st["msg"]))
        st["msg"] = st["msg_day"] = None
    return out
