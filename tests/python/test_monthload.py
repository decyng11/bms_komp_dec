"""Zużycie w miesiącu: realne obok prognozy, sumy, szacunek na koniec miesiąca."""
import sys
sys.path.insert(0, ".")
import common  # noqa
from datetime import date
from custom_components.bms_komp_dec import monthload as M
fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
today = date(2026, 11, 10)
days = {f"2026-11-{d:02d}": 10.0 for d in range(1, 10)}
days["2026-11-10"] = 4.0
issued = {f"2026-11-{d:02d}": 12.0 for d in range(1, 10)}
r = M.build(days, issued, lambda d: 11.0, today)
check("30 dni w listopadzie", len(r["rows"]) == 30)
check("realne do dziś: 9×10 + 4 = 94", r["so_far"] == 94.0, r["so_far"])
check("reszta: dziś 11−4 + 20 dni × 11 = 227", r["rest"] == 227.0, r["rest"])
check("razem = realne + reszta", r["total"] == 321.0, r["total"])
check("obok realnego jest prognoza wydana wcześniej", r["rows"][0]["act"] == 10.0 and r["rows"][0]["fc"] == 12.0)
check("dziś i przyszłość oznaczone", r["rows"][9]["today"] and r["rows"][10]["future"] and r["rows"][10]["act"] is None)
check("dni do końca", r["days_left"] == 20)
r2 = M.build({}, {}, lambda d: None, today)
check("brak danych: bez wyjątku, sumy zero", r2["total"] == 0.0 and r2["avg_day"] is None)
def boom(d): raise ValueError("x")
check("wyjątek w prognozie nie wywraca", M.build(days, issued, boom, today)["so_far"] == 94.0)
prev = {f"2026-10-{d:02d}": 9.0 for d in range(1, 32)}
check("poprzedni miesiąc do porównania", M.build(prev, {}, lambda d: 1.0, today)["prev_total"] == 279.0)
print(f"MONTHLOAD PASS FAIL={fails}")
sys.exit(1 if fails else 0)
