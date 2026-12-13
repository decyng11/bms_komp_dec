"""Plan dnia zamrożony: w ciągu dnia okna się nie zmieniają, o 23:00 stosowany jest plan na jutro (raz)."""
import asyncio, sys
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import automation
from homeassistant.util import dt as dt_util


def pp(cur, new, **kw):
    d = {"skip": False, "proposed": new, "current": cur, "confidence": "high", "reason": "x"}; d.update(kw); return d


def plan(a="11:00", b="13:00"):
    return {"proposals": {"start_grid_charge_2": pp("12:00", a), "stop_grid_charge_2": pp("13:00", b)}}


def setup(lock="on"):
    hass, c, opt, rt = build(); S = hass.states
    S.set("time.bms_start_grid_charge_2", "12:00:00"); S.set("time.bms_stop_grid_charge_2", "13:00:00")
    S.set("switch.bms_auto_apply", "on"); S.set("switch.bms_day_lock", lock); S.set("switch.bms_ladowanie_z_sieci_2", "on")
    return hass, c, opt, rt, S


def cur(S):
    return S.get("time.bms_start_grid_charge_2").state[:5], S.get("time.bms_stop_grid_charge_2").state[:5]


async def main():
    day = dt_util.now().replace(minute=0, second=0, microsecond=0)
    at = lambda h, mi=0: day.replace(hour=h, minute=mi)
    hass, c, opt, rt, S = setup()
    for mi in (0, 15, 45):
        await automation.async_live_apply(rt, hass, plan(), at(10, mi))
    await automation.async_live_apply(rt, hass, plan(), at(14))
    check("w ciągu dnia nic się nie zmienia", cur(S) == ("12:00", "13:00"), cur(S))
    await automation.async_live_apply(rt, hass, plan(), at(8, 0))
    check("o 8:00 jedna poprawka planu", cur(S) == ("11:00", "13:00"), cur(S))
    S.set("time.bms_start_grid_charge_2", "12:00:00")
    await automation.async_live_apply(rt, hass, plan(), at(8, 30))
    check("o 8:30 drugi raz już nie", cur(S) == ("12:00", "13:00"), cur(S))
    await automation.async_live_apply(rt, hass, plan(), at(23, 0))
    check("o 23:00 zastosowano plan na jutro", cur(S) == ("11:00", "13:00"), cur(S))
    check("zapamiętano, że doba załatwiona", (rt.state.get("day_lock") or {}).get("done") == at(23).date().isoformat())
    S.set("time.bms_start_grid_charge_2", "12:00:00")
    await automation.async_live_apply(rt, hass, plan(), at(23, 30))
    check("drugi raz tej nocy: bez zmian", cur(S) == ("12:00", "13:00"), cur(S))
    # blokada wyłączona → stare zachowanie (po 10 min stabilności)
    hass, c, opt, rt, S = setup("off")
    await automation.async_live_apply(rt, hass, plan(), at(10, 0))
    await automation.async_live_apply(rt, hass, plan(), at(10, 11))
    check("blokada wyłączona: zmiana w ciągu dnia działa", cur(S) == ("11:00", "13:00"), cur(S))
    # brak zmian o 23:00 → doba też zamknięta
    hass, c, opt, rt, S = setup()
    same = {"proposals": {"start_grid_charge_2": pp("12:00", "12:00"), "stop_grid_charge_2": pp("13:00", "13:00")}}
    await automation.async_live_apply(rt, hass, same, at(23, 0))
    check("23:00 bez zmian: doba oznaczona", (rt.state.get("day_lock") or {}).get("done") == at(23).date().isoformat())
    # zajęty system → ponawianie do :55
    hass, c, opt, rt, S = setup()
    rt.is_selling = lambda: True
    await automation.async_live_apply(rt, hass, plan(), at(23, 0))
    check("zajęty o 23:00: jeszcze nie zamknięte", not (rt.state.get("day_lock") or {}).get("done"))
    rt.is_selling = lambda: False
    await automation.async_live_apply(rt, hass, plan(), at(23, 10))
    check("po zwolnieniu: zastosowano", cur(S) == ("11:00", "13:00"), cur(S))
    print(f"DAYLOCK PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(main())
