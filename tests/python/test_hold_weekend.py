"""Plan wstrzymania widzi poza jutro: 48 h tanich cen (weekend G12w) i słabe PV → bateria stoi do poniedziałkowego szczytu, zamiast cyklu rozładuj–doładuj."""
import asyncio, sys
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec import batteryhold as bh
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1

def hrs(n, buy, load=0.6, pv=0.0, grid=False):
    return [{"buy": buy(i), "sell": 0.2, "pv": pv, "load": load, "floor": 10.0, "grid": grid, "sale": False, "target": 90.0} for i in range(n)]

async def main():
    # czysty plan: 40 h taniej + szczyt na końcu; bateria 90 %, 10 kWh
    h = hrs(60, lambda i: 0.62 if i < 40 else 1.29)
    idx = bh.plan_hold(h, 90.0, 10.0, 0.9, 0.0, 3.0)
    chk("wstrzymanie wybrane w długim tanim oknie", len(idx) >= 10, idx)
    chk("żadna godzina szczytu nie jest wstrzymana", all(i < 40 for i in idx), idx)
    # ceny stałe → nic
    chk("stałe ceny → brak wstrzymania", bh.plan_hold(hrs(60, lambda i: 0.62), 90.0, 10.0, 0.9, 0.0, 3.0) == [])
    # scenariusz pełny: sobota 08:10, weekend tani, poniedziałek szczyt
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 5, 8, 10), soc=90.0, mode="zone", buy=("g12w",), pv=0.2, load=14.0, sw={"battery_hold": True, "grid_charge_enabled": True, "sell_enabled": True})
    for k, t in enumerate(("00:30", "01:30", "08:00", "11:00", "14:00", "19:00"), 1):
        hass.states.set(f"time.inverter_program_{k}_time", t)
        hass.states.set(f"number.inverter_program_{k}_soc", 20, {"min": 0, "max": 100})
        hass.states.set(f"select.inverter_program_{k}_charging", "Disabled")
    hass.states.set("select.inverter_time_of_use", "Week")
    res = await sch.suggest()
    hh = res.get("hold_hours") or []
    chk("scenariusz weekendu: plan wstrzymuje baterię w tanich godzinach", len(hh) >= 20, len(hh))
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
