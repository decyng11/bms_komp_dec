"""Strażnik pompy ciepła (punkt 14): grzałka i dużo większe zużycie niż zwykle przy podobnej temperaturze."""
import asyncio
from datetime import timedelta

import common
from common import build, check, at, stubs
from custom_components.bms_komp_dec import notify_cfg as N, state_guard

E = "panasonic_heat_pump_main"
HEAT, DHW, TOUT = f"sensor.{E}_heat_power_consumption", f"sensor.{E}_dhw_power_consumption", f"sensor.{E}_outside_temp"
HINT, STER = f"binary_sensor.{E}_internal_heater_state", f"switch.{E}_sterilization_state"


def pn(h): return [c[2] for c in h.services.calls if c[0] == "persistent_notification" and c[1] == "create" and c[2].get("notification_id") == "bms_heat_pump_watch"]


def env(entities=True, prefix=E):
    hass, c, opt, rt = build()
    hass.states.set("switch.bms_notifications_enabled", "on")
    rt.state["notify_cfg"] = N.effective({"phone_level": "all"})
    S = hass.states
    if entities:
        for eid, v in ((HEAT, "500"), (DHW, "0"), (TOUT, "-2"), (HINT, "off"), (STER, "off")):
            S.set(eid.replace(E, prefix), v)
    return hass, c, rt


async def day(rt, hass, d, watts, temp, hours=24, ster_at=None):
    """Symuluje dobę co 2 min; na końcu nic — rozliczenie robi pierwszy krok następnej doby."""
    hass.states.set(HEAT, str(watts)); hass.states.set(TOUT, str(temp))
    t = at(d.year, d.month, d.day, 0, 0)
    end = t + timedelta(hours=hours)
    while t < end:
        stubs.CLOCK["now"] = t
        if ster_at is not None:
            hass.states.set(STER, "on" if t.hour == ster_at else "off")
        await rt.monitor._heat_pump(t)
        t += timedelta(seconds=120)


async def run():
    d0 = at(2026, 11, 1, 0, 0).date()
    D = lambda i: d0 + timedelta(days=i)

    # ---------------- grzałka
    hass, c, rt = env()
    await rt.monitor._heat_pump(at(2026, 12, 23, 10, 0))
    hass.states.set(HINT, "on")
    await rt.monitor._heat_pump(at(2026, 12, 23, 10, 1))
    await rt.monitor._heat_pump(at(2026, 12, 23, 10, 3))
    check("grzałka: nie od razu (odszranianie)", not pn(hass))
    await rt.monitor._heat_pump(at(2026, 12, 23, 10, 6, 30))
    m = pn(hass)
    check("grzałka po 5 min: komunikat z temperaturą", len(m) == 1 and "grzałka" in m[0]["title"].lower() and "-2 °C" in m[0]["message"], m)
    hass.states.set(HINT, "off"); await rt.monitor._heat_pump(at(2026, 12, 23, 12, 0))
    hass.states.set(HINT, "on")
    for mm in (0, 3, 7, 12):
        await rt.monitor._heat_pump(at(2026, 12, 23, 14, mm))
    check("grzałka: najwyżej raz na dobę", len(pn(hass)) == 1)

    hass, c, rt = env()
    hass.states.set(STER, "on"); hass.states.set(HINT, "on")
    for mm in (0, 3, 7, 12):
        await rt.monitor._heat_pump(at(2026, 12, 23, 14, mm))
    check("sterylizacja (wygrzewanie CWU): grzałka nie alarmuje", not pn(hass))

    # ---------------- zużycie: 7 zwykłych dni, potem dwa razy więcej
    hass, c, rt = env()
    for i in range(7):
        await day(rt, hass, D(i), 500, -2 + (i % 2))
    await day(rt, hass, D(7), 1100, -2)
    check("w trakcie doby jeszcze nic", not pn(hass))
    await rt.monitor._heat_pump(at(D(8).year, D(8).month, D(8).day, 0, 1))
    check("nie budzimy w nocy", not pn(hass))
    await rt.monitor._heat_pump(at(D(8).year, D(8).month, D(8).day, 8, 5))
    m = pn(hass)
    check("rano: zużycie wczoraj wobec zwykłego", len(m) == 1 and "26" in m[0]["message"] and "12" in m[0]["message"] and "-2 °C" in m[0]["message"], m)
    await rt.monitor._heat_pump(at(D(8).year, D(8).month, D(8).day, 9, 0))
    check("bez powtórek", len(pn(hass)) == 1)
    check("historia dób zapisana", len(rt.state["hp_days"]) == 8 and abs(rt.state["hp_days"][0]["kwh"] - 12.0) < 0.3, rt.state["hp_days"][:2])

    # ---------------- mróz to nie usterka: brak podobnych dni → bez oceny
    hass, c, rt = env()
    for i in range(7):
        await day(rt, hass, D(i), 500, 8)
    await day(rt, hass, D(7), 1500, -10)
    await rt.monitor._heat_pump(at(D(8).year, D(8).month, D(8).day, 8, 5))
    check("inna temperatura: cisza", not pn(hass), pn(hass))

    # ---------------- doba z dziurą w danych nie wchodzi do historii
    hass, c, rt = env()
    await day(rt, hass, D(0), 500, -2, hours=12)
    await rt.monitor._heat_pump(at(D(1).year, D(1).month, D(1).day, 8, 0))
    check("niepełna doba pominięta", not rt.state.get("hp_days"), rt.state.get("hp_days"))

    # ---------------- doba ze sterylizacją nie alarmuje i nie zawyża „zwykłego” zużycia
    hass, c, rt = env()
    for i in range(7):
        await day(rt, hass, D(i), 500, -2)
    await day(rt, hass, D(7), 1100, -2, ster_at=3)
    await rt.monitor._heat_pump(at(D(8).year, D(8).month, D(8).day, 8, 5))
    check("dzień sterylizacji: cisza", not pn(hass), pn(hass))

    # ---------------- inny przedrostek MQTT i licznik z zakładki „Urządzenia” mają pierwszeństwo
    hass, c, rt = env(prefix="aquarea_main")
    from custom_components.bms_komp_dec import heatwatch
    s = heatwatch.sources(hass, [])
    check("wykrywanie po końcówce nazwy", s["power"] == ["sensor.aquarea_main_heat_power_consumption", "sensor.aquarea_main_dhw_power_consumption"] and s["temp"] == "sensor.aquarea_main_outside_temp" and s["heater"] == ["binary_sensor.aquarea_main_internal_heater_state"], s)
    hass.states.set("sensor.licznik_pompy", "2000", {"unit_of_measurement": "W"})
    s = heatwatch.sources(hass, [{"category": "heat_pump", "power_eid": "sensor.licznik_pompy"}, {"category": "heat_pump_dhw", "power_eid": "sensor.licznik_pompy"}, {"category": "washer", "power_eid": "sensor.pralka"}])
    check("licznik z „Urządzeń” zamiast szacunku HeishaMon, bez podwójnego liczenia", s["power"] == ["sensor.licznik_pompy"] and s["meter"], s)

    # ---------------- brak pompy → nic się nie dzieje
    hass, c, rt = env(entities=False)
    await rt.monitor._heat_pump(at(2026, 12, 23, 10, 0)); await rt.monitor._heat_pump(at(2026, 12, 23, 10, 10))
    check("bez pompy: żadnego stanu i komunikatów", "hp_watch" not in rt.state and not pn(hass), rt.state.get("hp_watch"))

    d = N.effective(None)["kinds"]["heat_pump_watch"]
    check("domyślnie na telefon, próg 35%", d["on"] and d["phone"] and d["thr"] == 35.0, d)
    check("wpięte w tick monitora", "_heat_pump" in __import__("inspect").getsource(type(rt.monitor).tick))
    bad = {"hp_watch": [1], "hp_days": "x"}
    state_guard.sanitize(bad)
    check("uszkodzony zapis jest naprawiany", bad == {"hp_watch": {}, "hp_days": []}, bad)

    print(f"HEATWATCH PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(run())


async def health():
    from custom_components.bms_komp_dec.health import health_check
    hass, c, rt = env()
    item = [x for x in health_check(rt)["checks"] if x["id"] == "heat_pump"]
    check("kreator pokazuje, co strażnik wykrył", len(item) == 1 and item[0]["status"] == "ok" and "-2 °C" in item[0]["detail"], item)
    hass, c, rt = env(entities=False)
    check("bez pompy brak pozycji w kreatorze", not [x for x in health_check(rt)["checks"] if x["id"] == "heat_pump"])
    print(f"HEATWATCH-HEALTH PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(health())
