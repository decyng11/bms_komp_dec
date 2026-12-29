"""„Doładuj z sieci do X%”: pokazuje, kiedy bateria dojdzie do celu, a nie limit bezpieczeństwa; po osiągnięciu celu nadpisanie znika."""
import asyncio, sys
from datetime import timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import chargelearn as CL

check("67→90% baterii 26,7 kWh przy 8 kW ≈ 46 min", abs(CL.minutes_to(67, 90, 26.7, 8.0) - 46.06) < 0.1)
check("końcówka 95–100% liczona wolniej", CL.minutes_to(95, 100, 20, 10) == 2 * CL.minutes_to(90, 95, 20, 10))
check("cel osiągnięty = 0", CL.minutes_to(80, 60, 10, 5) == 0)
check("bez SOC, mocy albo pojemności nie zgadujemy", all(CL.minutes_to(*a) is None for a in ((None, 90, 10, 5), (50, 90, 10, 0), (50, 90, 0, 5), (50, None, 10, 5))))
st = {}
for _ in range(60): CL.note_seen(st, 8.0)
CL.note_seen(st, -3.0); CL.note_seen(st, None)
check("zmierzona moc zapamiętana, rozładowanie jej nie psuje", CL.seen_kw(st) == 8.0, st)
check("śmieci w pliku stanu", CL.seen_kw({"seen_kw": "x"}) is None and CL.seen_kw(None) is None)


async def main():
    hass, c, sched = await mk((2026, 12, 29, 14, 17), 67)
    t0 = common.stubs.CLOCK["now"]
    rt = rtm.BmsRuntime(hass, c, sched); c.runtime = rt
    sched.config.update({"battery_capacity_kwh": 26.7, "max_charge_power_w": 5000})
    rt.state["charge_learn"] = {"seen_kw": 8.0}
    rt.override_add("charge", t0.timestamp(), t0.timestamp() + 6 * 3600, 90, until_target=True)
    o = rt.override_list()[0]; txt = rt.override_text(o)
    check("tekst: gotowe ok. 15:05, bez 20:17", "do 90%" in txt and "15:05" in txt and "20:17" not in txt, txt)
    line = [e for e in list(rt.log.entries) if "Nadpisanie planu" in str(e)][:1]
    check("dziennik: godzina celu i limit", "15:05" in str(line) and "20:17" in str(line), line)
    await rt.override_tick(t0)
    check("ładowanie włączone", rt.grid_charging_on())
    hass.states.set(c.config["soc"], 90)
    t1 = at(2026, 12, 29, 15, 2); await rt.override_tick(t1)
    check("cel osiągnięty: ładowanie stop, nadpisanie znika", not rt.grid_charging_on() and rt.override_list() == [], rt.override_list())
    hass.states.set(c.config["soc"], 85); t2 = at(2026, 12, 29, 15, 30); await rt.override_tick(t2)
    check("spadek SOC nie wznawia ładowania", not rt.grid_charging_on())
    rt.override_add("charge", t2.timestamp(), t2.timestamp() + 600, 100)
    check("za krótkie okno: pokazujemy jego koniec", "15:40" in rt.override_text(rt.override_list()[0]), rt.override_text(rt.override_list()[0]))
    rt.override_remove(None)
    rt.override_add("no_sell", t2.timestamp(), t2.timestamp() + 3600)
    check("inne nadpisania bez zmian", rt.override_text(rt.override_list()[0]).endswith("nie sprzedaję do 16:30."))

asyncio.run(main())
print("CHARGE_ETA", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
