"""Gotowe taryfy w runtime: ceny z PSE pobierane automatycznie (bez przełącznika), model dynamiczny, sprzedaż = RCE, formularz ustawień."""
import asyncio, sys, math
from common import *   # noqa
import common
from datetime import date, timedelta
from homeassistant.util import dt as dt_util
from custom_components.bms_komp_dec import tariff_presets as TP

fails = 0
def ck(c, m):
    global fails
    if not c: fails += 1; print("FAIL " + m)

async def run():
    at(2026, 12, 18, 14, 5)
    today, tom = date(2026, 12, 18), date(2026, 12, 19)
    shape = lambda i: [round(0.3 + 0.2 * math.sin(i + h / 3.0), 4) for h in range(24)]
    served = {(today - timedelta(days=i)): shape(i) for i in range(-1, 15)}
    for key in ("pge_g12", "tauron_g11", "dyn_tauron", "pstryk_pge", "pstryk_eon"):
        hass, c, opt, rt = build(); S = hass.states
        calls = []
        async def fake(d, calls=calls):
            calls.append(d); return served.get(d)
        rt._pricefeed_fetch_day = fake
        rt.insights.buy_history = lambda t, n=14: {}
        cfg = dict(const.SCHEDULER_DEFAULTS); cfg["tariff_preset"] = key
        TP.apply_to_config(cfg)
        rt.optimizer = scheduler.ScheduleOptimizer(hass, c, cfg)
        now = dt_util.now()
        S.set("switch.bms_price_feed", "off")                    # przełącznik wyłączony: gotowa taryfa i tak pobiera ceny
        for _ in range(6):
            rt.pricefeed_state()["fetched_ts"] = 0.0
            await rt.pricefeed_tick(now)
        ck(today in calls and tom in calls, f"{key}: pobrano ceny PSE bez przełącznika")
        sp = rt.sell_rce_payload()
        ck(len(sp["prices_today"]) == 24 and len(sp["prices_tomorrow"]) == 24 and sp["now"] is not None, f"{key}: sprzedaż RCE: 24+24 ceny")
        ck(abs(sp["prices_today"][10]["price"] - shape(0)[10]) < 1e-6, f"{key}: sprzedaż = surowe RCE")
        pl = rt.pricefeed_payload()
        if TP.is_dynamic(cfg):
            ck(pl["enabled"] and pl["fit"] and pl["fit"]["quality"] == "szacunek" and abs(pl["fit"]["a"] - 1.23) < 1e-9, f"{key}: model dynamiczny gotowy (szacunek)")
            exp = TP.dynamic_fit(cfg)
            ck(abs(pl["prices_today"][10]["price"] - (exp["a"] * shape(0)[10] + exp["b"][10])) < 1e-3, f"{key}: cena zakupu = a×RCE+b")
            ck(len(pl["prices_tomorrow"]) == 24 and pl["note"] is None, f"{key}: ceny na jutro, bez uwag")
        else:
            ck(pl["fit"] is None, f"{key}: strefowa nie tworzy modelu zakupu")

    hass, c, opt, rt = build(); S = hass.states
    calls = []
    async def fake2(d):
        calls.append(d); return served.get(d)
    rt._pricefeed_fetch_day = fake2
    rt.insights.buy_history = lambda t, n=14: {}
    cfg = dict(const.SCHEDULER_DEFAULTS); cfg.update({"tariff_preset": "dyn_tauron", "tariff_price_source": "entity"})
    TP.apply_to_config(cfg)
    rt.optimizer = scheduler.ScheduleOptimizer(hass, c, cfg)
    S.set("switch.bms_price_feed", "off")
    rt.pricefeed_state()["fetched_ts"] = 0.0
    await rt.pricefeed_tick(dt_util.now())
    ck(not calls and rt.pricefeed_payload()["enabled"] is False, "ceny z encji: PSE nie jest pobierane, brak modelu dynamicznego")

asyncio.run(run())
print("PRESETS RT FAILS", fails)
sys.exit(1 if fails else 0)
