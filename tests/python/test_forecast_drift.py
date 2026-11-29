import sys
sys.path.insert(0, ".")
import common
from common import *  # noqa
fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
from custom_components.bms_komp_dec.monitor import Monitor
from custom_components.bms_komp_dec import notify_cfg as N
d = lambda f, a: {"pv_fc": f, "pv_act": a, "load_fc": 10, "load_act": 10}
check("za wysoka PV 5/5", "PV" in (Monitor.drift_text([d(20, 10)] * 5) or "") and "za wysoka" in Monitor.drift_text([d(20, 10)] * 5))
check("za niska", "za niska" in (Monitor.drift_text([d(5, 10)] * 5) or ""))
check("mieszane = cisza", Monitor.drift_text([d(20, 10), d(5, 10)] * 3) is None)
check("mało danych = cisza", Monitor.drift_text([d(20, 10)] * 3) is None)
check("katalog", "forecast_drift" in N.CATALOG and N.PRIORITY["forecast_drift"] == 3 and N.CATALOG["forecast_drift"][5] in N.COOLDOWNS)
print(f"DRIFT PASS FAIL={fails}")
