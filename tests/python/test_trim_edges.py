"""0.9.6.6: ciągły blok ładowania z sieci nie łapie drogich godzin na brzegach, gdy bateria i tak osiąga cel."""
import sys, types
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import scheduler as SCH

fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1

class Fake:
    pass
f = Fake()
prices = {19: 1.97, 20: 2.21, 21: 1.80, 22: 1.45, 23: 1.09, 24: 1.10, 25: 1.12, 26: 1.15}
f._buy_at = lambda ctx, h: prices.get(h)
ctx = {"now": types.SimpleNamespace(hour=18), "soc": 22.0}
trim = SCH.ScheduleOptimizer._trim_dear_edges

f._simulate = lambda ctx, soc, h0, h1, g=(), s=(): 40.0          # cel osiągany niezależnie od liczby godzin
s, n, avg = trim(f, ctx, 19, 8, 27, 40.0, 1.5)
check("drogi wieczór zdjęty z początku bloku", s == 23 and n == 4, (s, n))
check("średnia ceny policzona z nowego bloku", abs(avg - (1.09 + 1.10 + 1.12 + 1.15) / 4) < 1e-9, avg)

f._simulate = lambda ctx, soc, h0, h1, g=(), s=(): 40.0 if len(g) >= 8 else 30.0   # bez wszystkich godzin cel nie jest osiągany
s, n, avg = trim(f, ctx, 19, 8, 27, 40.0, 1.5)
check("gdy cel by nie wyszedł, blok zostaje bez zmian", (s, n) == (19, 8), (s, n))

f._simulate = lambda ctx, soc, h0, h1, g=(), s=(): 40.0
prices.update({19: 1.0, 20: 1.0, 21: 1.0, 22: 1.0, 23: 1.0, 24: 1.0, 25: 1.0, 26: 1.0})
s, n, avg = trim(f, ctx, 19, 8, 27, 40.0, 1.5)
check("równe ceny: nic nie zdejmujemy", (s, n) == (19, 8), (s, n))

prices.update({19: 1.0, 20: 1.0, 21: 1.0, 22: 1.0, 23: 1.0, 24: 1.0, 25: 1.0, 26: 2.5})
s, n, avg = trim(f, ctx, 19, 8, 27, 40.0, 1.5)
check("droga godzina na końcu bloku też schodzi", (s, n) == (19, 7), (s, n))
print(f"TRIM PASS FAIL={fails}")
sys.exit(1 if fails else 0)
