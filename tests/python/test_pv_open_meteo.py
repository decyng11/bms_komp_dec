"""0.9.6.7: Open-Meteo Solar Forecast (HACS) jako główna prognoza PV: profil godzinowy z platformy energy, pierwszeństwo przed Forecast.Solar."""
import asyncio, sys, types
from datetime import date, datetime, timedelta, timezone
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec import pv_forecast as PF, load_forecast as LF, presets as PR
PASS = FAIL = 0
def check(name, cond, info=""):
    global PASS, FAIL
    if cond: PASS += 1; print("ok  ", name)
    else: FAIL += 1; print("FAIL", name, info)
TZ1 = timezone(timedelta(hours=1))
FS_DAY = {7: 120, 8: 480, 9: 900, 10: 1300, 11: 1500, 12: 1450, 13: 1200, 14: 800, 15: 350, 16: 60}   # Wh w godzinie (od początku okresu)

def install_om(hass, per_entry, fs=0):
    ents = [types.SimpleNamespace(entry_id="om0", state=types.SimpleNamespace(value="loaded"), domain="open_meteo_solar_forecast")]
    fents = [types.SimpleNamespace(entry_id=f"fs{i}", state=types.SimpleNamespace(value="loaded"), domain="forecast_solar") for i in range(fs)]
    hass.config_entries = types.SimpleNamespace(async_entries=lambda dom=None: ents if dom == "open_meteo_solar_forecast" else fents if dom == "forecast_solar" else [], async_get_entry=lambda i: None)
    m = types.ModuleType("custom_components.open_meteo_solar_forecast.energy")
    async def get(h, eid):
        return per_entry(eid)
    m.async_get_solar_forecast = get
    sys.modules["custom_components.open_meteo_solar_forecast"] = types.ModuleType("custom_components.open_meteo_solar_forecast")
    sys.modules["custom_components.open_meteo_solar_forecast.energy"] = m
    if fs:
        fm = types.ModuleType("homeassistant.components.forecast_solar.energy")
        async def fget(h, eid):
            return {"wh_hours": wh_hours([date(2026, 11, 4), date(2026, 11, 5)], 0.5)}
        fm.async_get_solar_forecast = fget
        sys.modules["homeassistant.components.forecast_solar"] = types.ModuleType("homeassistant.components.forecast_solar")
        sys.modules["homeassistant.components.forecast_solar.energy"] = fm
    reg = {"sensor.energy_production_today": "open_meteo_solar_forecast", "sensor.energy_production_tomorrow": "open_meteo_solar_forecast"}
    sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda h: types.SimpleNamespace(
        async_get=lambda e: types.SimpleNamespace(platform=reg[e]) if e in reg else None, entities={}, async_get_entity_id=lambda *a: None)

def wh_hours(days, scale=1.0):
    out = {}
    for d in days:
        for h, v in FS_DAY.items():
            out[datetime(d.year, d.month, d.day, h, tzinfo=TZ1).isoformat()] = v * scale
    return out

async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 11, 4, 20, 30), soc=60.0, mode="zone", buy=("g12w",), pv=1.2)
    for e in ("sensor.solcast_pv_forecast_forecast_today", "sensor.solcast_pv_forecast_forecast_tomorrow"):
        hass.states._d.pop(e, None) if hasattr(hass.states, "_d") else None
    sch.config["pv_forecast_today"] = "sensor.energy_production_today"; sch.config["pv_forecast_tomorrow"] = "sensor.energy_production_tomorrow"
    hass.states.set("sensor.energy_production_today", 8.16, {"unit_of_measurement": "kWh"})
    hass.states.set("sensor.energy_production_tomorrow", 8.16, {"unit_of_measurement": "kWh"})
    install_om(hass, lambda eid: {"wh_hours": wh_hours([d0, d1])})
    await sch.pv_fc.async_refresh(force=True)
    h1 = sch._read_pv_hourly(1)
    check("OM: prognoza godzinowa jutro (kWh/h)", h1 and abs(h1[11] - 1.5) < 1e-9 and h1[3] == 0.0, h1)
    check("OM: suma godzin = suma dzienna", h1 and abs(sum(h1) - 8.16) < 1e-6, h1 and sum(h1))
    check("OM: źródło w danych karty", sch.pv_card_payload()["pv_forecast_source"] == "Open-Meteo", sch.pv_card_payload()["pv_forecast_source"])
    check("OM: porównanie źródeł zawiera Open-Meteo", any(x["name"] == "Open-Meteo" for x in sch.pv_card_payload()["pv_sources"]))
    res = await sch.suggest()
    check("OM: założenia planu podają źródło Open-Meteo", res["assumptions"]["pv_source"] == "Open-Meteo" and res["assumptions"]["pv_hourly_tomorrow"], res["assumptions"])
    check("OM: krzywa planu ma PV jutro w dzień", max(res["curve"]["pv"]) > 1.0)
    install_om(hass, lambda eid: {"wh_hours": wh_hours([d0, d1])}, fs=1)
    await sch.pv_fc.async_refresh(force=True)
    h2 = sch._read_pv_hourly(1)
    check("OM + Forecast.Solar: encja Open-Meteo jako główna → jego profil, bez mieszania (nie 1,5 + 0,75)", h2 and abs(h2[11] - 1.5) < 1e-9, h2 and h2[11])
    async def boom(h, eid): raise RuntimeError("x")
    install_om(hass, lambda eid: (_ for _ in ()).throw(RuntimeError("x")))
    await sch.pv_fc.async_refresh(force=True)
    check("OM: błąd platformy nie psuje planu (zostają poprzednie dane) i jest zgłoszony", sch._read_pv_hourly(1) is not None and sch.pv_fc.om_error, sch.pv_fc.om_error)
    print(f"PV-OM PASS={PASS} FAIL={FAIL}")
    sys.exit(1 if FAIL else 0)
asyncio.run(main())
