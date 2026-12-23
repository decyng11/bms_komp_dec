import sys
sys.path.insert(0, ".")
import common
from common import *

L = ledm.Ledger.__new__(ledm.Ledger)
def day(rev, cost): return dict(ledm._empty_day(), revenue=rev, cost=cost)
L.days = {"2026-05-31": day(9, 0), "2026-07-01": day(5, 1), "2026-07-02": day(1, 2),
          "2026-11-10": day(0, 24), "2026-12-01": day(3, 1), "2026-12-02": day(0, 1.5)}
m = L.months(6)
check("miesiące rosnąco, tylko z danymi", [x["month"] for x in m] == ["2026-05", "2026-07", "2026-11", "2026-12"], m)
check("bilans miesiąca = suma dni", [x["net"] for x in m] == [9.0, 3.0, -24.0, 0.5], m)
check("najwyżej n ostatnich", [x["month"] for x in L.months(2)] == ["2026-11", "2026-12"])
L.days = {}
check("pusta księga = pusta lista", L.months(6) == [])

from types import SimpleNamespace
hass, c, opt, rt = build()
at(2026, 12, 23, 4)
rt.ledger.days = {"2026-11-10": day(0, 24), "2026-12-23": day(3, 1)}
a = sensor.BmsRuntimeSensor.extra_state_attributes.fget(SimpleNamespace(_key="profit_today", _rt=rt, coordinator=c))
check("czujnik „dziś” niesie bilans miesięcy", [x["month"] for x in a.get("months", [])] == ["2026-11", "2026-12"], a.get("months"))
print(f"LEDGER-MONTHS PASS={common.PASS} FAIL={common.FAIL}")
sys.exit(1 if common.FAIL else 0)
