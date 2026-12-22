"""Strategie jednym wyborem: Bezpieczna / Zrównoważona / Maks. zysk (profile z grupy „strategy”)."""
import asyncio, sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import profiles as P

S3 = [p for p in P.PROFILES if p.get("group") == "strategy"]
check("trzy strategie", [p["id"] for p in S3] == ["safe", "balanced", "profit"], S3)
check("każda ustawia te same ustawienia", len({tuple(sorted(p["set"])) for p in S3}) == 1)
check("wartości mieszczą się w zakresach encji", all(P.check_value(k, v) is not None and P.same(P.check_value(k, v), v) for p in S3 for k, v in p["set"].items()))
a, b, c = (p["set"] for p in S3)
for key in ("reserve_floor_soc", "dawn_margin_soc", "pv_plan_pessimism_pct", "min_soc_for_sell", "min_sell_margin"):
    check(f"od ostrożnej do zysku maleje: {key}", a[key] > b[key] > c[key], (a[key], b[key], c[key]))
check("bezpieczna nie sprzedaje z baterii", a["sell_enabled"] is False and b["sell_enabled"] and c["sell_enabled"])

def nv(S, eid): return float(S.get(eid).state)

async def main():
    hass, co, opt, rt = build(); S = hass.states
    base = nv(S, "number.bms_reserve_floor_soc"), S.get("switch.bms_sell_enabled").state
    res = await rt.apply_profile("profit")
    check("maks. zysk: zastosowana bez pominięć", res["ok"] and res["skipped"] == [] and nv(S, "number.bms_reserve_floor_soc") == 10.0, res)
    res = await rt.apply_profile("safe")
    check("zmiana strategii: nowe wartości", nv(S, "number.bms_reserve_floor_soc") == 30.0 and S.get("switch.bms_sell_enabled").state == "off", res)
    await rt.revert_profile()
    check("powrót daje ustawienia sprzed pierwszej strategii", (nv(S, "number.bms_reserve_floor_soc"), S.get("switch.bms_sell_enabled").state) == base, base)
    check("widok podaje grupę", [p["group"] for p in rt.profile_view()["profiles"]][-3:] == ["strategy"] * 3)
asyncio.run(main())
print(f"STRATEGY PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
