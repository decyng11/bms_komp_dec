"""Szybkie akcje: sprzedaż z baterii i blokada ładowania z PV na czas — start, koniec, przywrócenie, zabezpieczenia."""
import asyncio, sys
sys.path.insert(0, ".")
from common import *   # noqa
import common
src = open("test_dynamic_tariff.py").read().split("async def main():")[0]
exec(compile(src, "dt", "exec"))

def now_ts():
    from custom_components.bms_komp_dec import runtime as r
    return r.dt_util.now()

async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 11, 28, 23, 30), soc=60.0, buy=("bankilo", TODAY, TOMOR))
    calls = []
    async def fake_run(key, source="ręcznie", enforce_guard=True):
        calls.append((key, source)); 
    rt.run_command = fake_run
    v = rt.quick_view()
    check("start: obie akcje nieaktywne, opcje czasu", not v["sell"]["active"] and not v["pv"]["active"] and v["sell"]["options"] == [0.5, 1, 2, 3] and v["pv"]["options"] == [1, 2, 3, 4, 6], v)
    for k, bad in (("sell", 4), ("sell", 0), ("pv", 0.5), ("pv", 5), ("x", 1)):
        try:
            await rt.quick_set(k, bad); check(f"{k} {bad} odrzucone", False)
        except ValueError:
            check(f"{k} {bad} odrzucone", True)
    v = await rt.quick_set("pv", 2)
    check("blokada PV 2 h: aktywna, komenda zablokuj_ladowanie", v["pv"]["active"] and calls[-1][0] == "zablokuj_ladowanie", (v, calls))
    v = await rt.quick_set("sell", 0.5)
    check("sprzedaż 30 min: aktywna, komenda sprzedaz_6000w", v["sell"]["active"] and calls[-1][0] == "sprzedaz_6000w", calls)
    check("stan zapisany w state", set(rt.state.get("quick", {})) == {"pv", "sell"})
    # koniec sprzedaży, gdy blokada PV trwa: nie przywracamy prądu ładowania
    calls.clear()
    await rt.quick_clear("sell")
    check("koniec sprzedaży przy aktywnej blokadzie PV: tylko tryb zero export (nie odblokowuje PV)", calls == [("nadwyzka_9700w", "szybka akcja: koniec")], calls)
    calls.clear()
    await rt.quick_clear("pv")
    check("koniec blokady PV: odblokuj_ladowanie", calls == [("odblokuj_ladowanie", "szybka akcja: koniec")], calls)
    check("po zakończeniu stan pusty", not rt.state.get("quick"))
    # sprzedaż sama, koniec → przywroc_ladowanie
    await rt.quick_set("sell", 1); calls.clear()
    await rt.quick_clear("sell")
    check("koniec samej sprzedaży: przywroc_ladowanie", calls == [("przywroc_ladowanie", "szybka akcja: koniec")], calls)
    # wygaśnięcie czasu w ticku
    await rt.quick_set("pv", 1); calls.clear()
    rt.state["quick"]["pv"]["until"] = now_ts().timestamp() - 5
    await rt.quick_tick(now_ts())
    check("minął czas: tick przywraca ładowanie PV", calls == [("odblokuj_ladowanie", "szybka akcja: koniec")] and "pv" not in rt.state.get("quick", {}), calls)
    # sprzedaż kończy się na progu SOC
    await rt.quick_set("sell", 2); calls.clear()
    hass.states.set(c.config["soc"], 19.0)
    await rt.quick_tick(now_ts())
    check("SOC poniżej progu: sprzedaż kończy się sama", any(k == "przywroc_ladowanie" for k, _ in calls) and "sell" not in rt.state.get("quick", {}), calls)
    # zakaz sprzedaży (guard w run_command) → błąd i brak zapisu stanu
    from custom_components.bms_komp_dec import runtime as rtm
    class Boom(Exception): pass
    async def deny(key, source="", enforce_guard=True):
        raise rtm.HomeAssistantError("Sprzedaż zablokowana: test")
    rt.run_command = deny
    try:
        await rt.quick_set("sell", 1); check("zakaz sprzedaży: wyjątek", False)
    except rtm.HomeAssistantError:
        check("zakaz sprzedaży: wyjątek, stan bez zmian", "sell" not in rt.state.get("quick", {}))
    print(f"QUICK PASS={common.PASS} FAIL={common.FAIL}")
asyncio.run(main())
sys.exit(1 if common.FAIL else 0)
