"""0.9.6.9: plan (suggest) zawiera godziny wstrzymania baterii: krzywa, tabela, godziny dla sterownika; bez programów Time of Use w falowniku — brak."""
import asyncio, sys
from datetime import date, datetime, timedelta
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec import planview
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1

async def run(with_entity, sw=None):
    hass, c, sch, rt, d0, d1 = await env((2026, 11, 4, 22, 30), soc=90.0, mode="zone", buy=("g12w",), pv=0.3, load=14.0, sw=sw)
    if with_entity:
        for k, t in enumerate(("00:30", "01:30", "08:00", "11:00", "14:00", "19:00"), 1):
            hass.states.set(f"time.inverter_program_{k}_time", t)
            hass.states.set(f"number.inverter_program_{k}_soc", 20, {"min": 0, "max": 100})
            hass.states.set(f"select.inverter_program_{k}_charging", "Disabled")
        hass.states.set("select.inverter_time_of_use", "Week")
    return await sch.suggest(), sch

async def main():
    res, sch = await run(True, sw={"battery_hold": True})
    cur = res["curve"]
    from custom_components.bms_komp_dec import batteryhold as BHm
    chk("programy Time of Use wykryte w falowniku", BHm.programs_available(sch.hass))
    chk("plan zawiera listę godzin wstrzymania i krzywa ma pole hold", isinstance(res.get("hold_hours"), list) and isinstance(cur.get("hold"), list) and len(cur["hold"]) == len(cur["soc"]), res.get("hold_hours"))
    print("hold:", res.get("hold_hours"))
    if res["hold_hours"]:
        tbl = planview.plan_table(cur, 10.0)
        kinds = [r["action"] for r in tbl["rows"]]
        chk("tabela planu ma wiersze „Bateria wstrzymana”", "hold" in kinds, kinds)
        hh = {int(x[11:13]) for x in res["hold_hours"]}
        rows = {r["t"][:13]: r for r in tbl["rows"]}
        ordered = tbl["rows"]
        bad = [r["t"] for k, r in enumerate(ordered) if r["action"] == "hold" and k > 0 and r["soc"] < ordered[k - 1]["soc"] - 0.01]
        chk("w godzinach wstrzymania SOC się nie zmniejsza", not bad, bad)
    res2, sch2 = await run(False)
    chk("bez programów: capability wyłączona", not BHm.programs_available(sch2.hass))
    chk("bez programów Time of Use: brak wstrzymania", res2.get("hold_hours") == [] and not any((res2["curve"] or {}).get("hold") or []), res2.get("hold_hours"))
    res3, _ = await run(True, sw={"battery_hold": False})
    chk("przełącznik wyłączony: brak wstrzymania", res3.get("hold_hours") == [], res3.get("hold_hours"))
    print(f"HOLD-PLAN PASS FAIL={fails}")
    sys.exit(1 if fails else 0)
asyncio.run(main())
