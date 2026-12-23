"""Dzień wstecz (punkt 17): wybrana data → godzina po godzinie z liczników + co EMS wtedy zrobił."""
import asyncio
import types

import common
from common import build, check, at, stubs
from custom_components.bms_komp_dec import insights as I

pkg = common.pkg


def bucket(load=1.0, pv=0.0, imp=0.0, exp=0.0, bch=0.0, bdis=0.0, buy=0.6, sell=0.4, soc=50.0):
    b = I._blank_bucket()
    b[I.LOAD], b[I.PV], b[I.IMP], b[I.EXP], b[I.BCH], b[I.BDIS], b[I.SOC] = load, pv, imp, exp, bch, bdis, soc
    b[I.BUY_S], b[I.BUY_T], b[I.SELL_S], b[I.SELL_T] = buy, 1.0, sell, 1.0
    return b


async def run():
    hass, c, opt, rt = build()
    now = at(2026, 12, 23, 14, 30)
    H = rt.insights.hours
    H["2026-12-20T02"] = bucket(imp=5.0, bch=4.0, soc=60)
    H["2026-12-20T18"] = bucket(exp=3.0, bdis=4.0, soc=30)
    H["2026-12-20T21"] = bucket(imp=1.0, soc=30)
    H["2026-12-22T12"] = bucket(pv=2.0, bch=1.0, soc=70)
    H["2026-12-23T01"] = bucket(imp=1.0, soc=40)
    H["2026-12-23T14"] = bucket(imp=0.5, soc=41)
    H["2026-12-24T10"] = bucket(imp=9.0)          # z przyszłości (zły zegar) — nie pokazujemy
    rt.log.entries.clear()
    stubs.CLOCK["now"] = at(2026, 12, 20, 2, 0); rt.log.add("command", "Włączono ładowanie z sieci", "ok")
    rt.log.add("notify", "coś innego", "info")
    stubs.CLOCK["now"] = at(2026, 12, 21, 2, 0); rt.log.add("command", "Inny dzień", "ok")
    stubs.CLOCK["now"] = now

    r = rt.day_history("2026-12-20")
    check("lista dostępnych dni (bez przyszłości)", r["days"] == ["2026-12-20", "2026-12-22", "2026-12-23"], r["days"])
    check("wybrany dzień: akcje z liczników", [(x["h"], x["action"]) for x in r["rows"]] == [(2, "grid"), (18, "sell"), (21, "gridhome")], r["rows"])
    check("sumy poboru i oddania", r["totals"]["import_kwh"] == 6.0 and r["totals"]["export_kwh"] == 3.0, r["totals"])
    check("komendy EMS tylko z tego dnia", r["events"] == [{"time": "02:00", "msg": "Włączono ładowanie z sieci"}], r["events"])
    r = rt.day_history(None)
    check("domyślnie wczoraj", r["date"] == "2026-12-22" and r["rows"][0]["action"] == "pv", r["date"])
    r = rt.day_history("2026-12-23")
    check("dziś: tylko godziny, które już były", [x["h"] for x in r["rows"]] == [1, 14], r["rows"])
    for bad in ("2026-12-21", "../../x", "2026-13-45", 5, "x" * 1000):
        check(f"nieznana data {str(bad)[:12]!r} → wczoraj", rt.day_history(bad)["date"] == "2026-12-22")
    H.clear()
    r = rt.day_history(None)
    check("brak danych: pusto, bez błędu", r["days"] == [] and r["rows"] == [] and r["totals"] is None, r)

    hass.auth = types.SimpleNamespace(async_get_user=None)
    pkg._register_services(hass)
    pkg._get_runtime = lambda h: rt
    svc = {n: h for (d, n), (h, _r) in hass.services.handlers.items() if d == "bms_komp_dec"}
    H["2026-12-22T12"] = bucket(pv=2.0, bch=1.0)
    r = await svc["day_history_get"](types.SimpleNamespace(data={"date": "2026-12-22"}, context=types.SimpleNamespace(user_id=None)))
    check("usługa day_history_get", r["date"] == "2026-12-22" and len(r["rows"]) == 1, r)
    print(f"DAY-HISTORY PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(run())
