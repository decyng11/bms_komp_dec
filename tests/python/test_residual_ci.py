"""Przedział ufności prognozy zużycia z rzeczywistych błędów (85. percentyl), nie z rozrzutu zużycia."""
import sys
sys.path.insert(0, ".")
from common import *
from datetime import date
from custom_components.bms_komp_dec import load_forecast as L
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
class Fake:
    def __init__(self, errs): self.errs = errs
    def _model_rows(self, today, n): return [{"err_c": e, "anomaly": False, "away": False} for e in self.errs]
fn = L.LoadForecaster._residual_interval
r = fn(Fake([5, -4, 6, -3, 7, 2, -5, 4, 3, -6]), 20.0, date(2026, 12, 5))
chk("przedział z błędów", r and r["basis"] == "residuals" and r["low"] < 19.5 and r["high"] > 20.5, r)
chk("za mało dób → None", fn(Fake([5, 3, 2]), 20.0, date(2026, 12, 5)) is None)
print("FAILS", fails); sys.exit(1 if fails else 0)
