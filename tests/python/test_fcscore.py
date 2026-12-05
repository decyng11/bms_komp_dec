"""Ocena prognoz: skill, zużycie wydane vs retro, kształt godzinowy (warianty), PV po horyzontach, SOC planu."""
import sys
sys.path.insert(0, ".")
from common import *   # noqa
from datetime import date, timedelta
from custom_components.bms_komp_dec import fcscore as F

fails = 0
def check(c, name, info=""):
    global fails
    print(("ok   " if c else "FAIL ") + name + ("" if c else f"  {info}"))
    if not c: fails += 1

check(F.skill(5, 10) == 0.5 and F.skill(10, 10) == 0.0 and F.skill(12, 10) == -0.2 and F.skill(1, 0) is None, "skill: 1 − model/naiwny")
rows = [{"actual": 50, "classic": 55, "learned": None, "naive": 40, "src_c": "issued", "src_l": None},
        {"actual": 50, "classic": 45, "naive": 60, "src_c": "issued", "src_l": None},
        {"actual": 50, "classic": 52, "naive": 70, "src_c": "issued", "src_l": None},
        {"actual": 50, "classic": 50, "naive": 70, "src_c": "retro", "src_l": None}]
lc = F.load_card(rows)
c = lc["classic"]
check(c["issued"]["n"] == 3 and c["issued"]["mae"] == round((5 + 5 + 2) / 3, 3) and c["retro"]["n"] == 1, "zużycie: wydane i retro osobno", c)
check(c["issued"]["skill"] is not None and c["issued"]["skill"] > 0, "zużycie: skill względem „tydzień temu”", c)
check("learned" not in lc, "model bez wartości nie pojawia się w ocenie")

# kształt: dni z wyraźnie różnym profilem zależnym od temperatury
def prof(cold):
    p = [1.0] * 24
    for h in range(17, 23): p[h] = 3.0 if cold else 1.5
    t = sum(p); return [x / t for x in p]
profs, temps = {}, {}
d0 = date(2026, 11, 1)
for i in range(20):
    d = (d0 + timedelta(days=i)).isoformat()
    cold = i % 2 == 0
    profs[d] = prof(cold); temps[d] = -5.0 if cold else 8.0
sc = F.shape_card(profs, lambda d: False, temps)
v = sc["variants"]
check(sc["days"] >= 10 and v["similar_temp"]["mae_pp"] < v["avg_type"]["mae_pp"] and v["similar_temp"]["skill"] > 0, "kształt: dni o podobnej temperaturze biją średnią typu", sc)
check(v["similar_temp"]["mae_evening_pp"] < v["avg_type"]["mae_evening_pp"], "kształt: lepszy też w oknie 17–23")

today = date(2026, 12, 5)
fc = {}; act = {}
for i in range(1, 12):
    d = (today - timedelta(days=i)).isoformat()
    act[d] = 10.0 + (i % 3) * 4
    fc[d] = {"pv_fc_by_h": {"1": act[d] * 1.3}, "pv_adj_by_h": {"1": act[d] * 1.02}, "soc_plan": [50.0] * 24}
act[(today - timedelta(days=12)).isoformat()] = 12.0
pc = F.pv_card(fc, lambda k: act.get(k), today)
r1 = [r for r in pc if r["h"] == 1][0]
check(r1["raw"]["bias"] == 30.0 and abs(r1["adj"]["bias"]) <= 3 and r1["skill_adj"] > r1["skill_raw"], "PV: korekta zmniejsza bias i podnosi skill", r1)
sc2 = F.soc_card(fc, lambda k: [60.0] * 24, today)
check(sc2["mae"] == 10.0 and sc2["bias"] == -10.0 and sc2["mae_evening"] == 10.0, "SOC: błąd planu", sc2)
check(F.soc_card({}, lambda k: [None] * 24, today) is None, "SOC: brak planów → None")
print(f"FCSCORE PASS FAIL={fails}")
sys.exit(1 if fails else 0)
