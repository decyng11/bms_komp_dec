"""Czujniki rachunku: wartości i atrybuty z atrapy runtime (bez i z danymi)."""
import sys
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import sensor as sens

fails = 0
def check(c, name, info=""):
    global fails
    print(("ok   " if c else "FAIL ") + name + ("" if c else f"  {info}"))
    if not c: fails += 1

class RT:
    def __init__(s, b): s.b = b
    def energybill_cached(s): return s.b

def mk(key, b):
    o = sens.BmsRuntimeSensor.__new__(sens.BmsRuntimeSensor)
    o._key = key
    o.coordinator = type("C", (), {"runtime": RT(b)})()
    return o

B = {"ok": True, "cfg": {"mode": "net_billing"}, "zone_now": "Szczyt", "buy_now": 0.9, "sell_now": 0.3,
     "current": {"total": 114.0, "start": "2026-12-01", "end": "2026-12-31", "by_zone": {"A": {"kwh": 1, "cost": 2}}, "sell": {"avg_price": 0.31}, "balance": 5},
     "forecast": {"total": 400.0, "low": 350, "high": 460}, "history": [{"total": 380.0}], "lots": [{"amount": 25.0}, {"amount": 5.5}]}
v = lambda k, b=B: mk(k, b).native_value
a = lambda k, b=B: mk(k, b).extra_state_attributes
check(v("bill_forecast") == 400.0 and v("bill_sofar") == 114.0 and v("bill_last") == 380.0, "kwoty: prognoza, dotychczas, poprzedni")
check(v("bill_balance") == 30.5 and v("bill_zone") == "Szczyt" and v("bill_buy_now") == 0.9 and v("bill_avg_sell") == 0.31, "depozyt, strefa, cena teraz, średnia sprzedaż")
check(a("bill_forecast")["low"] == 350 and a("bill_sofar")["by_zone"]["A"]["kwh"] == 1 and a("bill_last")["history"], "atrybuty")
E = {"ok": False, "cfg": {}, "zone_now": "Cena EMS", "buy_now": 0.8}
check(v("bill_forecast", E) is None and v("bill_sofar", E) is None and v("bill_last", E) is None and v("bill_zone", E) == "Cena EMS", "bez danych: None, strefa nadal działa")
for k in ("bill_forecast", "bill_sofar", "bill_last", "bill_balance", "bill_zone"):
    a(k, E)
check(True, "atrybuty bez danych nie rzucają wyjątku")
print(f"BILL SENSORS PASS FAIL={fails}")
sys.exit(1 if fails else 0)
