"""Nowa instalacja bez prognozy zużycia (za mało dni historii): plan ładuje z sieci do ustawionego celu, a nie pod zmyślone 0,5 kW."""
import asyncio, sys
sys.path.insert(0, ".")
from common import *   # noqa
import common

NOFC = {"tomorrow_forecast": None, "history_days": 4, "hourly_forecast": None}


async def plan(now, soc, lf, cap=26.7, rce=None):
    hass, c, sched = await mk(now, soc, shutdown=20, load=8.0, pvt=lambda h: 0.0)
    if rce:
        d0 = date(*now[:3])
        hass.states.set("sensor.rce_pse_cena", 0.6, {"prices": arr(d0, rce) + arr(d0 + timedelta(days=1), lambda h: rce(h) + 10)})
    c.data["load_forecast"] = lf
    sched.config[const.CONF_BATTERY_CAPACITY_KWH] = cap
    sched.config[const.CONF_MAX_CHARGE_POWER_W] = 5000
    sched.config[const.CONF_TARGET_SOC_CHARGE] = 100
    hass.states.set("switch.bms_ladowanie_z_sieci_2", "on")
    return await sched.suggest()


def night(res):
    cur = res["curve"]
    h0 = int(cur["start"][11:13])
    hrs = [(h0 + i) for i, g in enumerate(cur["grid"]) if g]
    first = [h for h in hrs if h % 24 >= 22 or h % 24 < 6]
    return first, [cur["target"][h - h0] for h in first]


async def main():
    # --- noc przed dniem roboczym (wt → śr), SOC 34%
    res = await plan((2026, 12, 1, 20, 10), 34, NOFC)
    hrs, tgt = night(res)
    P = res["proposals"]["start_grid_charge"]
    check("noc: proponuje ładowanie", not P["skip"] and bool(hrs), P["reason"])
    check("noc: cel to ustawione 100%", bool(tgt) and set(tgt) == {100.0}, tgt)
    check("noc: okno wystarczy na pełne ładowanie nawet od progu 20% (≥ 5 h przy 5 kW)", len(hrs) >= 5 and hrs[-1] % 24 == 5, hrs)
    check("noc: powód mówi o braku prognozy", "Brak prognozy zużycia" in P["reason"], P["reason"])

    # --- południe w dzień roboczy, SOC 31%
    res = await plan((2026, 12, 2, 8, 26), 31, NOFC)
    A, B = res["proposals"]["start_grid_charge_2"], res["proposals"]["stop_grid_charge_2"]
    check("południe: całe tanie okno 13–15", not A["skip"] and A["proposed"] == "13:00" and B["proposed"] == "15:00", (A["proposed"], B["proposed"], A["reason"]))
    cur = res["curve"]; h0 = int(cur["start"][11:13])
    check("południe: cel to ustawione 100%", cur["target"][13 - h0] == 100.0 and cur["target"][14 - h0] == 100.0, cur["target"][13 - h0:15 - h0])
    check("południe: powód mówi o braku prognozy", "Brak prognozy zużycia" in A["reason"], A["reason"])

    # --- z prognozą nic się nie zmienia
    res = await plan((2026, 12, 2, 8, 26), 90, {"tomorrow_forecast": 12.0, "history_days": 20})
    check("z prognozą: bez wymuszania 100%", "Brak prognozy" not in res["proposals"]["start_grid_charge_2"]["reason"], res["proposals"]["start_grid_charge_2"]["reason"])

    # --- noc przed sobotą (cała doba poza szczytem): nie ma czego zabezpieczać, więc bez pełnego ładowania
    res = await plan((2026, 12, 4, 20, 10), 60, NOFC)
    hrs, tgt = night(res)
    check("przed sobotą: nie ładuje do 100%", 100.0 not in tgt, tgt)

    # --- ręcznie wpisana prognoza (number.bms_load_forecast_override) działa jak zwykła
    res = await plan((2026, 12, 1, 20, 10), 34, {"tomorrow_forecast": 32.0, "history_days": 4})
    check("z wpisanym zużyciem: liczy z niego", "Brak prognozy" not in res["proposals"]["start_grid_charge"]["reason"], res["proposals"]["start_grid_charge"]["reason"])

    # --- bateria tuż nad progiem w nocy: ładuje od razu i trzyma do początku szczytu
    res = await plan((2026, 12, 1, 22, 10), 21, NOFC)
    A, B = res["proposals"]["start_grid_charge"], res["proposals"]["stop_grid_charge"]
    check("pilnie bez prognozy: od teraz do 06:00", not A["skip"] and A["proposed"] == "22:00" and B["proposed"] == "06:00", (A["proposed"], B["proposed"], A["reason"]))

    # --- sprzedaż z baterii: bez prognozy nie wiadomo, ile zostawić dla domu, więc plan nie sprzedaje
    SALE = ("bateria_sprzedaz_start", "bateria_sprzedaz_start_2")
    DEAR = lambda h: 2500 if 17 <= h < 21 else 450
    res = await plan((2026, 12, 2, 14, 10), 95, {"tomorrow_forecast": 4.0, "history_days": 20}, rce=DEAR)
    check("z prognozą: plan proponuje sprzedaż (kontrola)", any(not res["proposals"][k]["skip"] for k in SALE), [res["proposals"][k]["reason"] for k in SALE])
    res = await plan((2026, 12, 2, 14, 10), 95, NOFC, rce=DEAR)
    rs = [res["proposals"][k] for k in SALE]
    check("bez prognozy: obie sprzedaże pominięte z powodem", all(r["skip"] and "brak prognozy zużycia" in r["reason"] for r in rs), [r["reason"] for r in rs])
    check("bez prognozy: krzywa bez godzin sprzedaży", not any(res["curve"]["sale"]), res["curve"]["sale"])

    print(f"NOFORECAST PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(main())
