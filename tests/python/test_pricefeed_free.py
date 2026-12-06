"""Feed cen: osobne b dla dób wolnych (weekend/święta) i trwała historia prawdziwych cen."""
import sys
from common import *   # noqa
import common
from datetime import date, timedelta
from custom_components.bms_komp_dec import pricefeed as pf

today = date(2026, 12, 6)
rce, buy = {}, {}
for i in range(1, 15):
    d = today - timedelta(days=i)
    k = d.isoformat()
    base = [0.3 + 0.02 * h + 0.01 * (i % 3) for h in range(24)]
    rce[k] = base
    free = pf.free_day(k)
    buy[k] = [round(1.23 * x + (0.15 if free else 0.55), 4) for x in base]    # dni robocze droższe o stałą opłatę
m = pf.fit(rce, buy)
check("jest dopasowanie i b_free", bool(m and m.get("b_free")), m and list(m))
check("b dni roboczych ≈ 0,55", abs(m["b"][12] - 0.55) < 0.02, m["b"][12])
check("b_free ≈ 0,15", abs(m["b_free"][12] - 0.15) < 0.02, m["b_free"][12])
check("jakość dobra", m["quality"] == "dobre", m)
r = [0.4] * 24
check("predict roboczy vs wolny różni się o ~0,40", abs(pf.predict(r, m, False)[5] - pf.predict(r, m, True)[5] - 0.40) < 0.03)
check("free_day: niedziela i święto", pf.free_day("2026-12-06") and pf.free_day("2026-12-25") and not pf.free_day("2026-12-07"))
h = pf.merge_history({"2026-01-01": [1.0] * 24, "2026-12-01": [1.0] * 24}, {"2026-12-01": [2.0] * 24, "2026-12-05": [3.0] * 24}, today)
check("historia: stara wypada, nowsza nadpisuje, nowa dodana", set(h) == {"2026-12-01", "2026-12-05"} and h["2026-12-01"][0] == 2.0, sorted(h))
check("za mało dób wolnych: brak b_free", "b_free" not in (pf.fit({k: v for k, v in rce.items() if not pf.free_day(k)}, buy) or {}))
print(f"PRICEFEED-FREE PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
