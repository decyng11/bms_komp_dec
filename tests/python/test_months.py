"""Tabela „Miesiąc po miesiącu” (months.py): pomiar EMS, licznik operatora za pełne miesiące, koszt wg EMS, Pstryk."""
import sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import months as M, pstryklink

NOW = at(2026, 12, 3, 12, 0)


def hours(a, b, imp=1.0, exp=0.5):
    from datetime import datetime, timedelta
    out, t = {}, datetime(*a)
    while t < datetime(*b):
        out[t.isoformat()[:13]] = [imp, exp, 1.0, 0.4]
        t += timedelta(hours=1)
    return out


def days(a, n, imp=20.0, exp=5.0):
    from datetime import date, timedelta
    return {(date(*a) + timedelta(days=i)).isoformat(): [imp, exp, imp, exp] for i in range(n)}


H = hours((2026, 9, 10, 0), (2026, 12, 3, 12))
rows = M.table({}, H, NOW)
by = {r["month"]: r for r in rows}
check("miesiące od najnowszego", [r["month"] for r in rows] == ["2026-12", "2026-11", "2026-10", "2026-09"], [r["month"] for r in rows])
check("kWh z pomiaru EMS za cały miesiąc", by["2026-11"]["import_kwh"] == 720.0 and by["2026-11"]["export_kwh"] == 360.0 and by["2026-11"]["src"] == "ems", by["2026-11"])
check("koszt wg EMS (energia po odjęciu depozytu)", isinstance(by["2026-11"]["cost"], float) and by["2026-11"]["cost"] > 0, by["2026-11"])
check("bieżący miesiąc oznaczony i nie jest „niepełny”", by["2026-12"]["ongoing"] and not by["2026-12"]["partial"] and by["2026-12"]["import_kwh"] == 60.0, by["2026-12"])
check("miesiąc z brakami oznaczony", by["2026-09"]["partial"] and not by["2026-11"]["partial"], by["2026-09"])

D = {**days((2026, 11, 1), 30), **days((2026, 10, 1), 10), **days((2026, 8, 1), 31), **days((2026, 12, 1), 2)}
by = {r["month"]: r for r in M.table({}, H, NOW, meter_days=D)}
check("pełny miesiąc z licznika operatora", by["2026-11"]["src"] == "meter" and by["2026-11"]["import_kwh"] == 600.0 and by["2026-11"]["export_kwh"] == 150.0 and not by["2026-11"]["partial"], by["2026-11"])
check("niepełny miesiąc operatora → pomiar EMS", by["2026-10"]["src"] == "ems" and by["2026-10"]["import_kwh"] == 744.0, by["2026-10"])
check("bieżący miesiąc z EMS", by["2026-12"]["src"] == "ems", by["2026-12"])
check("miesiąc sprzed EMS: sam licznik, bez kosztu", by["2026-08"]["src"] == "meter" and by["2026-08"]["cost"] is None and by["2026-08"]["import_kwh"] == 620.0, by.get("2026-08"))

D2 = {k: [v[0], None, None, None] for k, v in days((2026, 11, 1), 30).items()}
r = {r["month"]: r for r in M.table({}, H, NOW, meter_days=D2)}["2026-11"]
check("licznik bez oddania: oddane puste, nie z EMS", r["src"] == "meter" and r["export_kwh"] is None, r)

many = hours((2025, 1, 1, 0), (2026, 12, 3, 12))
check("najwyżej 12 miesięcy", len(M.table({}, many, NOW)) == 12)
check("bez danych: pusta lista", M.table({}, {}, NOW) == [])

# Pstryk: integracja podaje tylko bieżący miesiąc — EMS zapamiętuje
mem = {}
month = {"bought_kwh": 100.0, "sold_kwh": 10.0, "cost": 80.0, "revenue": 5.0, "balance": -75.0}
check("zapamiętuje bieżący miesiąc", pstryklink.remember(mem, {"month": month}, at(2026, 11, 30, 23, 0)) and mem["2026-11"]["cost"] == 80.0, mem)
check("bez zmian nie zgłasza zapisu", pstryklink.remember(mem, {"month": month}, at(2026, 11, 30, 23, 30)) is False)
check("brak Pstryka nic nie zmienia", pstryklink.remember(mem, None, NOW) is False and list(mem) == ["2026-11"])
check("1. dnia tuż po północy nie przepisuje starego miesiąca jako nowy", pstryklink.remember(mem, {"month": month}, at(2026, 12, 1, 0, 5)) is False and list(mem) == ["2026-11"], mem)
by = {r["month"]: r for r in M.table({}, H, NOW, pstryk=mem)}
check("Pstryk przy swoim miesiącu", by["2026-11"]["pstryk"]["cost"] == 80.0 and by["2026-10"]["pstryk"] is None, by["2026-11"])

# w Rachunku
hass, c, opt, rt = build()
at(2026, 12, 3, 12, 0)
rt.billhours.hours = dict(H)
res = rt.energybill_payload()
check("Rachunek zawiera tabelę miesięcy", res["months"] and res["months"][0]["month"] == "2026-12", res.get("months", [])[:1])
print(f"MONTHS PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
