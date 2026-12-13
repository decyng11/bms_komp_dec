import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "custom_components", "bms_komp_dec"))
import importlib.util
spec = importlib.util.spec_from_file_location("daylearn", os.path.join(os.path.dirname(__file__), "..", "..", "custom_components", "bms_komp_dec", "daylearn.py"))
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)

ok = 0
def check(c, m):
    global ok
    assert c, m
    ok += 1

st = {}
check(d.margin(st) == 1.0, "domyślny margines 1.0")
# 30 minut niedoboru wieczorem (próbki co 60 s)
for i in range(31):
    d.sample(st, "2026-12-13", 20, 1000.0 + i * 60, 16.0, 800.0, 15.0)
check(st["days"]["2026-12-13"]["short_min"] >= 29, "minuty niedoboru zliczone")
r = d.close_day(st, "2026-12-13", 16.0)
check(abs(r["margin"] - 1.03) < 1e-9, "margines w górę o 0.03")
# rano (przed 16) niedobór się nie liczy
st2 = {}
for i in range(40):
    d.sample(st2, "x", 8, 1000.0 + i * 60, 16.0, 800.0, 15.0)
check(st2["days"]["x"]["short_min"] == 0, "poranek nie liczy się do niedoboru")
# nadmiar 2 doby z rzędu → w dół, ale nie poniżej 1.0
st3 = {"margin": 1.05}
d.close_day(st3, "a", 80.0)
check(st3["margin"] == 1.05, "jedna doba nadmiaru nic nie zmienia")
d.close_day(st3, "b", 80.0)
check(abs(st3["margin"] - 1.03) < 1e-9, "druga doba nadmiaru obniża margines")
for k in "cdefgh":
    d.close_day(st3, k, 90.0)
check(st3["margin"] == 1.0, "margines nie spada poniżej 1.0")
# sufit
st4 = {"margin": 1.19}
d.sample(st4, "z", 20, 0.0, 15.0, 900.0, 15.0)
for i in range(1, 40):
    d.sample(st4, "z", 20, i * 60.0, 15.0, 900.0, 15.0)
d.close_day(st4, "z", 15.0)
check(st4["margin"] == 1.2, "sufit 1.20")
# duży skok czasu nie liczy się jako niedobór
st5 = {}
d.sample(st5, "q", 20, 0.0, 15.0, 900.0, 15.0)
d.sample(st5, "q", 20, 99999.0, 15.0, 900.0, 15.0)
check(st5["days"]["q"]["short_min"] <= 3.0, "przerwa w tickach ograniczona")
print(f"OK {ok}/{ok}")
