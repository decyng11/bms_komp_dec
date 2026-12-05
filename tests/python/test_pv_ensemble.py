"""Zespół prognoz PV: wagi z błędów źródeł, średnia ważona godzin, przełącznik."""
import sys
sys.path.insert(0, ".")
from common import *
from datetime import date, timedelta
from custom_components.bms_komp_dec.insights import Insights
from custom_components.bms_komp_dec import pv_forecast as P
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
today = date(2026, 12, 5)
ins = Insights.__new__(Insights)
ins.fc = {}
for i in range(1, 8):
    d = (today - timedelta(days=i)).isoformat()
    ins.fc[d] = {"pv_act": 10.0, "pv_src": {"Solcast": 11.0, "Open-Meteo": 15.0}}
w = ins.pv_source_weights(today)
chk("lepsze źródło ma większą wagę", w.get("Solcast", 0) > 2 * w.get("Open-Meteo", 99), w)
chk("za mało danych → brak wag", Insights.pv_source_weights(type("X", (), {"fc": {}})(), today) == {})
pf = P.PvForecast.__new__(P.PvForecast)
pf.weights = {"A": 3.0, "B": 1.0}
pf.source_hourly = lambda eid, d: {"A": [4.0] + [0.0] * 23, "B": [8.0] + [0.0] * 23}
out, label = P.PvForecast.blend_hourly(pf, None, today)
chk("średnia ważona (3·4+1·8)/4 = 5", abs(out[0] - 5.0) < 1e-6 and "A 75%" in label, (out[0], label))
pf.source_hourly = lambda eid, d: {"A": [4.0] * 24}
chk("jedno źródło → brak zespołu", P.PvForecast.blend_hourly(pf, None, today) is None)
print("FAILS", fails); sys.exit(1 if fails else 0)
