"""Zysk wg PGE (net-billing, bilans godzinowy): przypadek z 15.12.2026 (godz. 12–15), pobór bez oddania, oddanie bez poboru, restart."""
import asyncio, sys
from datetime import datetime, timedelta
import common
sys.path.insert(0, ".")
from common import *   # noqa
import stubs
from custom_components.bms_komp_dec import pgenet as pg

TZ = stubs.TZ


def at(h, m=0, s=0):
    return datetime(2026, 12, 15, h, m, s, tzinfo=TZ)


def new():
    hass = stubs.FakeHass()
    return hass, pg.PgeNet(hass)


def ticks(p, series):
    """series: [(czas, fwd, rev, cena)]"""
    for t, f, r, c in series:
        stubs.CLOCK["now"] = t
        p.tick(t, f, r, c)


# liczniki skumulowane: 12:00 → 100,000 / 50,000; potem przyrosty z tabeli
F0, R0 = 100.0, 50.0
SER = [
    (at(12, 0, 5), F0, R0, 1.5),
    (at(12, 30), F0 + 0.015, R0 + 0.0001, 1.5),
    (at(13, 0, 4), F0 + 0.03038, R0 + 0.00026, 1.9),        # tuż po :00 cena jeszcze (chwilowo) ze starej godziny/nowa — nie ma znaczenia dla 12–13
    (at(13, 30), F0 + 0.03038 + 0.008, R0 + 0.00026 + 1.0, 2.00),
    (at(13, 59, 50), F0 + 0.03038 + 0.015, R0 + 0.00026 + 1.89, 2.00),
    (at(14, 0, 3), F0 + 0.03038 + 0.01516, R0 + 0.00026 + 1.894, 2.03),   # cena nowej godziny pojawia się już po rozliczeniu 13–14
    (at(14, 30), F0 + 0.03038 + 0.01516 + 0.4, R0 + 0.00026 + 1.894 + 0.2, 2.03),
    (at(14, 59, 50), F0 + 0.03038 + 0.01516 + 0.7, R0 + 0.00026 + 1.894 + 0.4, 2.03),
    (at(15, 0, 2), F0 + 0.03038 + 0.01516 + 0.72926, R0 + 0.00026 + 1.894 + 0.41536, 2.04),
]


async def main():
    hass, p = new()
    ticks(p, SER)
    v = p.view(at(15, 0, 2), SER[-1][1], SER[-1][2], 2.04)
    done = [r for r in v["godziny"] if not r["trwa"]]
    check("rozliczone 3 godziny (12–13, 13–14, 14–15)", [r["godzina"] for r in done] == ["12–13", "13–14", "14–15"], [r["godzina"] for r in done])
    h = {r["godzina"]: r for r in done}
    check("12–13: pobór > oddanie → netto 0, 0 zł", h["12–13"]["netto"] == 0 and h["12–13"]["wartosc"] == 0, h["12–13"])
    check("13–14: netto 1,87884", abs(h["13–14"]["netto"] - 1.87884) < 1e-5, h["13–14"])
    check("13–14: cena 2,00 (z tej godziny, nie po zmianie)", h["13–14"]["cena"] == 2.0, h["13–14"])
    check("13–14: wartość 3,7577 zł", abs(h["13–14"]["wartosc"] - 3.7577) < 0.01, h["13–14"])
    check("14–15: pobór netto → 0 zł", h["14–15"]["netto"] == 0 and h["14–15"]["wartosc"] == 0, h["14–15"])
    check("14–15: cena 2,03", h["14–15"]["cena"] == 2.03, h["14–15"])
    cur = [r for r in v["godziny"] if r["trwa"]]
    check("bieżąca godzina 15–16 to podgląd (jeszcze zero)", len(cur) == 1 and cur[0]["godzina"] == "15–16" and cur[0]["oddanie"] == 0, cur)
    done_sum = sum(r["wartosc"] for r in done)
    check("zysk wg PGE = 3,7577 zł (±0,01)", abs(sum(r["wartosc"] for r in done) - 3.7577) < 0.01, done_sum)
    check("energia netto = 1,879 kWh", abs(sum(r["netto"] for r in done) - 1.87884) < 1e-3, v)
    # brutto liczone do 15:00 (bez podglądu 15–16, który ma zerowe oddanie)
    check("brutto 4,63 zł / 2,31 kWh", abs(v["brutto_zl"] - 4.631) < 0.02 and abs(v["brutto_kwh"] - 2.30962) < 1e-3, (v["brutto_zl"], v["brutto_kwh"]))

    # podgląd bieżącej godziny: tylko oddanie → brutto = netto
    ticks(p, [(at(15, 30), SER[-1][1], SER[-1][2] + 0.5, 2.04)])
    v2 = p.view(at(15, 30), SER[-1][1], SER[-1][2] + 0.5, 2.04)
    c2 = [r for r in v2["godziny"] if r["trwa"]][0]
    check("godzina z samym oddaniem: netto = oddanie", abs(c2["netto"] - 0.5) < 1e-9 and c2["netto"] == c2["oddanie"], c2)
    check("podgląd: wartość = netto × cena teraz", abs(c2["wartosc"] - 0.5 * 2.04) < 1e-4, c2)
    check("suma zawiera podgląd bieżącej godziny", abs(v2["zysk_zl"] - (3.7577 + 1.02)) < 0.01, v2["zysk_zl"])

    # godzina z samym poborem
    hass3, p3 = new()
    ticks(p3, [(at(9, 0, 3), 10.0, 5.0, 1.0), (at(9, 40), 10.4, 5.0, 1.0), (at(10, 0, 2), 10.8, 5.0, 1.1)])
    r3 = p3.view(at(10, 0, 2), 10.8, 5.0, 1.1)["godziny"][0]
    check("sam pobór → netto 0 i 0 zł", r3["netto"] == 0 and r3["wartosc"] == 0 and r3["pobor"] > 0, r3)

    # restart w środku dnia: migawka i godziny z zapisu, suma bez zmian
    data = p.to_data()
    hass2, p2 = new()
    async def _load(): return data
    p2._store.async_load = _load
    await p2.async_load()
    v3 = p2.view(at(15, 30), SER[-1][1], SER[-1][2] + 0.5, 2.04)
    check("restart: ta sama suma dzienna", abs(v3["zysk_zl"] - v2["zysk_zl"]) < 1e-6 and abs(v3["netto_kwh"] - v2["netto_kwh"]) < 1e-6, (v3["zysk_zl"], v2["zysk_zl"]))
    # restart w środku godziny nie gubi godziny: migawka z początku godziny jest zapisana
    ticks(p2, [(at(16, 0, 3), SER[-1][1] + 0.1, SER[-1][2] + 0.8, 2.05)])
    check("po restarcie godzina 15–16 rozliczona ze starej migawki", "2026-12-15T15" in p2.hours and abs(p2.hours["2026-12-15T15"]["oddanie"] - 0.8) < 1e-6, p2.hours.get("2026-12-15T15"))

    # przerwa (HA wyłączony 16–19): godziny do uzupełnienia z rejestratora
    stubs.CLOCK["now"] = at(19, 0, 5)
    ticks(p2, [(at(19, 0, 5), 120.0, 60.0, 1.0)])
    check("przerwa: godziny 16,17,18 zapisane jako luki", p2.gaps == ["2026-12-15T16", "2026-12-15T17", "2026-12-15T18"], p2.gaps)
    async def fetch(eid, a, b):
        k = a.isoformat()[:13]
        return {k: 0.2 if "forward" in eid else 0.6}
    n = await p2.backfill(fetch, None, {"2026-12-15T17": [0, 0, 0, 1.5]})
    check("uzupełniono 3 godziny z rejestratora", n == 3 and not p2.gaps, (n, p2.gaps))
    check("uzupełnienie: netto 0,4 i cena z godzin rachunku", abs(p2.hours["2026-12-15T17"]["netto"] - 0.4) < 1e-9 and p2.hours["2026-12-15T17"]["cena"] == 1.5, p2.hours["2026-12-15T17"])

    # godzina 23–24 należy do swojej doby
    hass4, p4 = new()
    d = lambda day, h, m=0, s=0: datetime(2026, 12, day, h, m, s, tzinfo=TZ)
    ticks(p4, [(d(15, 23, 0, 4), 1.0, 1.0, 1.0), (d(15, 23, 30), 1.0, 1.5, 1.0), (d(16, 0, 0, 3), 1.0, 2.0, 1.0)])
    check("godzina 23–24 zapisana w dobie 15.12", "2026-12-15T23" in p4.hours and p4.view(d(16, 0, 1), 1.0, 2.0, 1.0)["zysk_zl"] == 0.0, list(p4.hours))
    check("... i widoczna w widoku 15.12", p4.view(d(15, 23, 59), 1.0, 2.0, 1.0)["godziny"][0]["godzina"] == "23–00")
    # reset licznika (ujemny przyrost) pomija godzinę
    hass5, p5 = new()
    ticks(p5, [(at(9, 0, 3), 100.0, 100.0, 1.0), (at(10, 0, 2), 5.0, 5.0, 1.0)])
    check("reset licznika: godzina pominięta", not p5.hours, p5.hours)
    # encje: znajdowanie po końcówce nazwy
    hass6, p6 = new()
    hass6.states.set("sensor.moj_total_forward_active_energy", 1.0); hass6.states.set("sensor.moj_total_reverse_active_energy", 2.0)
    check("encje znalezione po końcówce", p6.entities() == ("sensor.moj_total_forward_active_energy", "sensor.moj_total_reverse_active_energy"), p6.entities())
    print(f"PGENET PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(main())
