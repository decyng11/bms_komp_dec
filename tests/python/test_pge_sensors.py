"""Sensory „Zysk wg PGE (dziś)” i „Wysłano netto (dziś)” przez prawdziwy runtime: liczniki Zamel, cena sprzedaży, atrybuty brutto i godziny."""
import asyncio, sys
from datetime import datetime
import common
sys.path.insert(0, ".")
from common import *   # noqa
import stubs
from custom_components.bms_komp_dec import sensor

TZ = stubs.TZ
FW, RV = "sensor.zamel_mew_01_electricity_meter_total_forward_active_energy", "sensor.zamel_mew_01_electricity_meter_total_reverse_active_energy"


def at(h, m=0, s=0):
    return datetime(2026, 12, 15, h, m, s, tzinfo=TZ)


async def main():
    hass, c, opt, rt = build(); S = hass.states
    def step(t, f, r, price):
        stubs.CLOCK["now"] = t
        S.set(FW, f, {"unit_of_measurement": "kWh"}); S.set(RV, r, {"unit_of_measurement": "kWh"}); S.set("sensor.rce_pse_cena", price)
        rt._pge_tick(t)
    step(at(13, 0, 3), 100.0, 50.0, 2.0)
    step(at(13, 59, 55), 100.01, 51.8, 2.0)
    step(at(14, 0, 3), 100.01516, 51.894, 2.03)
    step(at(14, 20), 100.1, 52.0, 2.03)
    z = sensor.BmsRuntimeSensor(c, "pge_profit_today", "x", "PLN", "i"); z.hass = hass
    k = sensor.BmsRuntimeSensor(c, "pge_sent_net_today", "x", "kWh", "i"); k.hass = hass
    check("sensor zysk: 13–14 rozliczona + podgląd 14–15 (3,7577 + 0,0 bo pobór 0,085 < oddanie 0,106 → 0,021 × 2,03)", abs(z.native_value - round(3.7577 + (0.106 - 0.08484) * 2.03, 2)) < 0.02, z.native_value)
    check("sensor netto kWh", abs(k.native_value - (1.87884 + 0.02116)) < 0.002, k.native_value)
    a = z.extra_state_attributes
    check("atrybuty: brutto_zl i brutto_kwh", a["brutto_kwh"] > 1.99 and a["brutto_zl"] > 3.9, (a["brutto_zl"], a["brutto_kwh"]))
    check("atrybuty: lista godzin z polami", a["godziny"] and set(a["godziny"][0]) >= {"godzina", "pobor", "oddanie", "netto", "cena", "wartosc"}, a["godziny"])
    check("sensor PLN jest monetarny", z._attr_native_unit_of_measurement == "PLN")
    # liczniki w Wh
    hass2, c2, opt2, rt2 = build(); S2 = hass2.states
    stubs.CLOCK["now"] = at(9, 0, 3)
    S2.set(FW, 10000.0, {"unit_of_measurement": "Wh"}); S2.set(RV, 5000.0, {"unit_of_measurement": "Wh"}); S2.set("sensor.rce_pse_cena", 1.0)
    rt2._pge_tick(at(9, 0, 3))
    check("liczniki w Wh przeliczone na kWh", rt2.pgenet.snap["fwd"] == 10.0 and rt2.pgenet.snap["rev"] == 5.0, rt2.pgenet.snap)
    # brak liczników → zero, bez wyjątku
    hass3, c3, opt3, rt3 = build()
    v = rt3.pge_view()
    check("brak liczników: widok pusty, bez błędu", v["zysk_zl"] == 0 and v["godziny"] == [], v)
    print(f"PGE_SENSORS PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(main())
