"""Licznik gwarancji baterii: zużyte cykle i energia, ile gwarancji zostało i co skończy się najpierw."""
import asyncio, sys
from datetime import date, timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import warranty as W

TODAY = date(2026, 12, 23)
days = {(TODAY - timedelta(days=i)).isoformat(): {"dis": 10.0} for i in range(1, 61)}
days[TODAY.isoformat()] = {"dis": 2.0}                       # dzisiejsza, niepełna doba nie liczy się do średniej
cfg = {"since": "2024-12-23", "years": 10, "cycles": 6000, "mwh": 0}

r = W.compute(cfg, 7000.0, days, 10.0, TODAY)
lim = {x["id"]: x for x in r["limits"]}
check("źródło: licznik falownika", r["source"] == "falownik" and r["used_kwh"] == 7000.0 and r["used_cycles"] == 700.0, r)
check("średnio 10 kWh dziennie z pełnych dób", r["daily_kwh"] == 10.0, r["daily_kwh"])
check("czas: zostało 8 lat, koniec 23.12.2034", abs(lim["years"]["left_years"] - 8.0) < 0.02 and lim["years"]["ends"] == "2034-12-23", lim["years"])
check("cykle: 700 z 6000 (12%), przy tym tempie ~14,5 roku", lim["cycles"]["used"] == 700.0 and lim["cycles"]["pct"] == 12 and abs(lim["cycles"]["left_years"] - 14.5) < 0.1, lim["cycles"])
check("bez limitu energii nie ma takiej pozycji", "mwh" not in lim)
check("pierwszy skończy się czas", r["first"] == "years" and r["expired"] is False, r["first"])

r = W.compute(dict(cfg, cycles=900), 7000.0, days, 10.0, TODAY)
check("mało cykli: skończą się pierwsze", r["first"] == "cycles", r)
r = W.compute(dict(cfg, mwh=6.5), 7000.0, days, 10.0, TODAY)
lim = {x["id"]: x for x in r["limits"]}
check("przekroczona energia: gwarancja wykorzystana", r["expired"] is True and r["first"] == "mwh" and lim["mwh"]["pct"] == 108 and lim["mwh"]["left_years"] == 0.0, r)

r = W.compute(cfg, None, days, 10.0, TODAY)
check("bez licznika falownika: liczone od pierwszej doby EMS (co najmniej)", r["source"] == "ems" and r["used_kwh"] == 602.0 and r["from"] == min(days), r)
r = W.compute(cfg, None, {}, 10.0, TODAY)
check("brak danych: cykle nieznane, czas dalej liczony", r["source"] is None and r["used_cycles"] is None and [x["id"] for x in r["limits"]] == ["years"] and r["first"] == "years", r)
r = W.compute(cfg, 7000.0, {k: v for k, v in list(days.items())[:5]}, 10.0, TODAY)
check("za mało dób na tempo: bez prognozy dla cykli", r["daily_kwh"] is None and {x["id"]: x for x in r["limits"]}["cycles"]["left_years"] is None, r)
r = W.compute({}, 7000.0, days, 10.0, TODAY)
check("nieustawiona: tylko zużycie", r["set"] is False and r["limits"] == [] and r["first"] is None and r["used_cycles"] == 700.0, r)
r = W.compute({"since": "śmieci", "years": "x", "cycles": None}, float("nan"), {"a": 1}, 0.0, TODAY)
check("śmieci w zapisie nie wywracają", r["limits"] == [] and r["used_cycles"] is None, r)

for bad in (dict(since="2030-01-01"), dict(since="01.02.2024"), dict(years=-1), dict(years=60), dict(cycles=10 ** 7), dict(mwh=-2), dict(years="10"), dict(cycles=True)):
    try:
        W.validate({**{"since": "", "years": 0, "cycles": 0, "mwh": 0}, **bad}, TODAY); ok = False
    except ValueError:
        ok = True
    check(f"odrzuca {bad}", ok)


async def main():
    hass, c, opt, rt = build()
    import custom_components.bms_komp_dec as integ
    common.stubs.CLOCK["now"] = at(2026, 12, 23, 12, 0, 0)
    opt.config["battery_capacity_kwh"] = 10.0
    hass.states.set("sensor.inverter_total_battery_discharge", "7.0", {"unit_of_measurement": "MWh"})
    v = rt.warranty_view(common.stubs.CLOCK["now"])
    check("licznik falownika w MWh przeliczony", v["used_kwh"] == 7000.0 and v["source"] == "falownik", v)
    rt.warranty_set({"since": "2024-12-23", "years": 10, "cycles": 6000, "mwh": 0})
    hass.states.set("sensor.inverter_total_battery_discharge", "unavailable")
    v = rt.warranty_view(common.stubs.CLOCK["now"])
    check("licznik chwilowo niedostępny: ostatnia znana wartość", v["set"] and v["used_kwh"] == 7000.0 and v["source"] == "falownik", v)


asyncio.run(main())
print("WARRANTY", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
