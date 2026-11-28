"""„Ignoruj plan” 4/8/12/24 h: stan, wygasanie, bramka w auto-stosowaniu i w ticku planu."""
import asyncio, sys
from datetime import timedelta
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import automation
src = open("test_dynamic_tariff.py").read().split("async def main():")[0]
exec(compile(src, "dt", "exec"))

async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 11, 28, 23, 30), soc=40.0, buy=("bankilo", TODAY, TOMOR))
    check("na starcie brak pauzy", rt.plan_pause_until() is None and not rt.plan_pause_view()["active"])
    for bad in (0, 3, 5, 48):
        try:
            rt.plan_pause_set(bad); check(f"{bad} h odrzucone", False)
        except ValueError:
            check(f"{bad} h odrzucone", True)
    v = rt.plan_pause_set(8)
    check("8 h: aktywna, koniec za ~8 h", v["active"] and abs((v["until"] - dt_util_now().timestamp()) - 8 * 3600) < 5, v)
    check("następny dzień (23:30 + 8 h)", v["next_day"] is True and v["until_hm"] == "07:30", v)
    check("stan zapisany w state", rt.state.get("plan_pause", {}).get("hours") == 8)
    res = await automation.async_auto_apply(rt, hass, {"proposals": {}}, source="live")
    check("auto-stosowanie z pauzą: nic nie robi", res.get("paused") and res["applied"] == {} and "ignorowany" in res["skipped"][0], res)
    res = await automation.async_auto_apply(rt, hass, {"proposals": {}}, source="manual")
    check("ręczne zastosowanie nadal działa", not res.get("paused"), res)
    rt.plan_pause_clear()
    check("wznowienie czyści pauzę", rt.plan_pause_until() is None and "plan_pause" not in rt.state)
    res = await automation.async_auto_apply(rt, hass, {"proposals": {}}, source="live")
    check("po wznowieniu auto-stosowanie działa", not res.get("paused"), res)
    rt.plan_pause_set(4)
    rt.state["plan_pause"]["until"] = dt_util_now().timestamp() - 5
    check("wygasła pauza sama znika", rt.plan_pause_until() is None and "plan_pause" not in rt.state)
    print(f"PAUSE PASS={common.PASS} FAIL={common.FAIL}")

def dt_util_now():
    from custom_components.bms_komp_dec import runtime as r
    return r.dt_util.now()
asyncio.run(main())
sys.exit(1 if common.FAIL else 0)
