"""Raport diagnostyczny: sekcja „Wstrzymanie baterii” wskazuje powód, dla którego bateria nie jest trzymana."""
import asyncio, sys
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec.batteryhold import hold_report
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 6, 10, 15), soc=75.0, mode="zone", buy=("g12w",), pv=0.2, load=14.0, sw={"battery_hold": True, "grid_charge_enabled": True, "sell_enabled": True})
    r = hold_report(rt)
    chk("bez programów: powód wskazuje brak encji", "Time of Use" in r["powód_braku_wstrzymania"] and r["programy_Time_of_Use"]["dostępne"] is False, r)
    for k, t in enumerate(("00:30", "01:30", "08:00", "11:00", "14:00", "19:00"), 1):
        hass.states.set(f"time.inverter_program_{k}_time", t)
        hass.states.set(f"number.inverter_program_{k}_soc", 20, {"min": 0, "max": 100})
        hass.states.set(f"select.inverter_program_{k}_charging", "Grid" if k == 3 else "Disabled")
    hass.states.set("select.inverter_time_of_use", "Week")
    r = hold_report(rt)
    chk("aktywny program ładuje z sieci → powód", "ładowanie" in r["powód_braku_wstrzymania"], r["powód_braku_wstrzymania"])
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
