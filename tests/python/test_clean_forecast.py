"""0.9.6.8: przełącznik „Czysta prognoza” wyłącza wszystkie korekty prognoz (PV, zużycie na żywo, samokorekta zużycia)."""
import asyncio, sys, types
from datetime import date, datetime, timedelta
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import load_forecast as lfm, helpers


async def main():
    hass, c, opt0, rt = build()
    cfg = dict(const.SCHEDULER_DEFAULTS); cfg.update({"battery_capacity_kwh": 12.6})
    at(2026, 11, 7, 6, 31)
    sched = scheduler.ScheduleOptimizer(hass, c, cfg)
    check("domyślnie czysta prognoza wyłączona", helpers.clean_forecast(hass) is False)
    check("korekta PV domyślnie włączona", sched._pv_corr_on() is True)

    # korekta zużycia na żywo
    c.load_forecast = types.SimpleNamespace(live_load_kw=lambda now: 3.0)
    base = [None] * 6 + [1.0] * 18
    check("bez czystej prognozy: korekta na żywo działa", sched._apply_live_load(list(base))[6] == 3.0)
    hass.states.set("switch.bms_clean_forecast", "on")
    check("czysta prognoza włączona", helpers.clean_forecast(hass) is True)
    check("czysta prognoza: korekta na żywo wyłączona", sched._apply_live_load(list(base)) == base and sched._live_load is None)
    check("czysta prognoza: korekta PV wyłączona", sched._pv_corr_on() is False)
    check("czysta prognoza: współczynnik PV = 1", sched.pv_factor(0) == 1.0 and sched.pv_mults(0, [1.0] * 24) == [1.0] * 24)

    # samokorekta zużycia
    lf = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf._model_core = lambda target, today: 5.0
    lf._bias_factor = lambda today, off=None: 2.0
    lf._is_off_day = lambda d: False
    lf._is_special_holiday = lambda d: False
    today = date(2026, 11, 7)
    hass.states.set("switch.bms_clean_forecast", "off")
    check("samokorekta zużycia działa (5 × 2)", lf.predict(today + timedelta(days=1), today) == 10.0, lf.predict(today + timedelta(days=1), today))
    hass.states.set("switch.bms_clean_forecast", "on")
    check("czysta prognoza: model bez samokorekty (5)", lf.predict(today + timedelta(days=1), today) == 5.0, lf.predict(today + timedelta(days=1), today))
    hass.states.set("switch.bms_clean_forecast", "off")
    check("po wyłączeniu przełącznika korekty wracają", lf.predict(today + timedelta(days=1), today) == 10.0)
    print(f"CLEAN PASS={common.PASS} FAIL={common.FAIL}")
    sys.exit(1 if common.FAIL else 0)

asyncio.run(main())
