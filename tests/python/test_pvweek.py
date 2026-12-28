"""Dni 3–7 prognozy PV z nasłonecznienia, gdy źródło podaje tylko dziś i jutro."""
import asyncio, sys, types
from datetime import date, timedelta
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec import pvweek as W, pv_forecast as PF
FAILS = 0
def check(n, c, info=""):
    global FAILS
    print("ok  " if c else "FAIL", n, "" if c else info); FAILS += not c
TD = date(2026, 12, 28)
iso = lambda i: (TD + timedelta(days=i)).isoformat()
sun = {iso(i): 2.0 + (i % 4) for i in range(-30, 8)}
made = {iso(i): 3.0 * sun[iso(i)] for i in range(-20, 0)}
check("produkcja proporcjonalna do słońca", abs(W.estimate(sun, made, {}, TD + timedelta(days=4), TD) - 3 * sun[iso(4)]) < 0.02)
check("bez historii: z prognozy na dziś i jutro", W.estimate(sun, {}, {iso(0): 4.0, iso(1): 6.0}, TD + timedelta(days=4), TD) == round(2 * sun[iso(4)], 2))
check("2 dni historii to za mało: liczy się prognoza", W.estimate(sun, {iso(-1): 90.0, iso(-2): 90.0}, {iso(0): 4.0}, TD + timedelta(days=3), TD) == round(2 * sun[iso(3)], 2))
check("nic nie wiadomo: brak liczby", W.estimate(sun, {}, {}, TD + timedelta(days=3), TD) is None and W.estimate({}, made, {}, TD, TD) is None)
bad = dict(made); bad[iso(-3)] = 500.0; bad[iso(-4)] = 0.0
check("jeden błędny dzień nie psuje wyniku", abs(W.estimate(sun, bad, {}, TD + timedelta(days=5), TD) - 3 * sun[iso(5)]) < 0.02)
check("złe odpowiedzi serwera", W.parse(None) == {} and W.parse({"daily": {"time": ["2026-12-28", 5, "2026-12-29"], "shortwave_radiation_sum": [1.5, 2, None]}}) == {"2026-12-28": 1.5})
async def main():
    calls = []
    async def fetch(params):
        calls.append(params)
        if len(calls) == 1: raise ValueError("brak sieci")
        return {"daily": {"time": list(sun), "shortwave_radiation_sum": list(sun.values())}}
    hass = types.SimpleNamespace(config=types.SimpleNamespace(latitude=51.32, longitude=22.21))
    w = W.PvWeek(hass, fetch); w.made = lambda: made
    rows = [{"date": iso(i), "kwh": [5.0, 6.0, None, 7.7, None, None, None][i]} for i in range(7)]
    await w.refresh(1000); w.fill(rows, TD)
    check("awaria sieci: puste zostają puste", rows[2]["kwh"] is None and w.error)
    await w.refresh(1100); check("po błędzie czeka pół godziny", len(calls) == 1)
    await w.refresh(1000 + W.RETRY_S); w.fill(rows, TD)
    check("wszystkie 7 dni ma liczbę", all(r["kwh"] for r in rows) and w.error is None, rows)
    check("dni ze źródła bez zmian", rows[0] == {"date": iso(0), "kwh": 5.0} and rows[3] == {"date": iso(3), "kwh": 7.7} and rows[2]["wx"] is True)
    await w.refresh(1000 + W.RETRY_S + 60); check("odczyt co 3 godziny", len(calls) == 2)
    check("współrzędne zaokrąglone", calls[0]["latitude"] == "51.32")
    # cały tor: planer z encjami tylko na dziś i jutro
    hass, c, sch, rt, d0, d1 = await env((2026, 11, 4, 12, 30), soc=60.0, mode="zone", buy=("g12w",), pv=1.2)
    p = sch.pv_card_payload()["pv_daily"]
    check("brak dni 3–7 jest zauważony", sch.pv_fc.gaps is True and p[4]["kwh"] is None, p)
    sch.pv_fc.week.sun = {(d0 + timedelta(days=i)).isoformat(): 4.0 for i in range(-30, 8)}
    p = sch.pv_card_payload()["pv_daily"]
    check("karta dostaje 7 dni", len(p) == 7 and all(isinstance(r["kwh"], (int, float)) for r in p) and p[5]["range"] == "szac." and p[5]["lo"] < p[5]["kwh"] < p[5]["hi"], p)
asyncio.run(main()); print("PVWEEK FAILS", FAILS); sys.exit(1 if FAILS else 0)
