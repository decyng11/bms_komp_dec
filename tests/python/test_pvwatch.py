"""Monitor PV (0.9.6.13): stringi PV1/PV2, martwe PV mimo słońca, tabela dni z oceną."""
import sys
from datetime import date
from common import *   # noqa
import common
from custom_components.bms_komp_dec import pvwatch as P
from custom_components.bms_komp_dec import notify_cfg as N

st = {}
t0 = 2_000_000.0
check("moc stringa = U × I", P.string_w(400.0, 5.0) == 2000.0 and P.string_w(None, 5.0) is None)
# wczoraj PV2 dawał 2,5 kW → ma „historię”
st["days"] = {"2026-12-10": {"e1": 5.0, "e2": 4.0, "peak": 4800.0, "p1": 2400.0, "p2": 2500.0, "v1": 380.0, "v2": 370.0}}
res = {}
for i in range(70):          # 35 min po 30 s: PV1 2 kW, PV2 20 W
    res = P.sample(st, t0 + i * 30, "2026-12-11", 2000.0, 20.0, 2020.0, 380.0, 120.0)
check("po 30 min braku mocy PV2 jest alarm stringu", res["string_down"] == "p2" and res["down_s"] >= 1800, res)
res = P.sample(st, t0 + 71 * 30, "2026-12-11", 2000.0, 900.0, 2900.0)
check("powrót mocy zeruje serię", res["string_down"] is None and st["streak"]["p2"] == 0.0, st["streak"])

st2 = {"days": {}}
for i in range(100):
    res = P.sample(st2, t0 + i * 30, "2026-12-11", 2000.0, 0.0, 2000.0)
check("string, który nigdy nie produkował (instalacja z jednym stringiem), nie daje alarmu", res["string_down"] is None, res)
st3 = {"days": {"2026-12-10": {"e1": 5.0, "e2": 4.0, "peak": 1.0, "p1": 2400.0, "p2": 2500.0, "v1": 1, "v2": 1}}}
for i in range(100):
    res = P.sample(st3, t0 + i * 30, "2026-12-11", 400.0, 0.0, 400.0)
check("słabe PV (drugi string < 800 W) nie daje alarmu", res["string_down"] is None, res)
d = st["days"]["2026-12-11"]
check("energia stringów i szczyty zapisane", d["e1"] > 0.5 and d["e2"] < 0.05 and d["peak"] == 2900.0 and d["p1"] == 2000.0, d)

s4 = {}
secs = 0.0
for i in range(100):
    secs = P.dead_check(s4, 30.0, 2.0, 40.0, 50.0)
check("prognoza 2 kW, a PV 40 W przez 50 min → martwe PV", secs >= P.DEAD_S, secs)
check("pełna bateria: to ograniczanie falownika, nie awaria", P.dead_check({}, 30.0, 2.0, 40.0, 100.0) == 0.0)
check("mała prognoza (<1 kW) nie liczy się", P.dead_check({}, 30.0, 0.4, 0.0, 50.0) == 0.0)
s5 = {"streak": {"dead": 2000.0}}
check("normalna produkcja zeruje serię", P.dead_check(s5, 30.0, 2.0, 1500.0, 50.0) == 0.0)

check("status: ok", P.status(6.0, 5.5, 0.0)[0] == "ok")
check("status: nieco poniżej", P.status(6.0, 4.2, 0.0)[0] == "mid")
check("status: słabo", P.status(6.0, 2.4, 0.0)[0] == "low")
check("status: śnieg przy mrozie", P.status(6.0, 2.4, 0.0, snowish=True)[0] == "snow")
check("status: martwy dzień", P.status(6.0, 0.3, 0.0)[0] == "dead")
check("status: ograniczanie (pełna bateria / limit)", P.status(6.0, 2.0, 0.6)[0] == "limited")
check("status: za mała prognoza", P.status(0.5, 0.4, 0.0)[0] == "none")

fc = {"2026-12-10": {"pv_fc": 6.0, "pv_act": 5.5, "pv_lim": 0.0}, "2026-12-09": {"pv_fc": 6.0, "pv_act": 2.0, "pv_lim": 0.0}}
v = P.view(st, fc, date(2026, 12, 11), 14, cold={"2026-12-09"})
r = {x["date"]: x for x in v["rows"]}
check("tabela: ocena dnia, udział stringów, szczyt", r["2026-12-10"]["status"] == "ok" and r["2026-12-10"]["share1"] == 56 and r["2026-12-10"]["peak_w"] == 4800.0, r["2026-12-10"])
check("tabela: mróz + słabo = śnieg", r["2026-12-09"]["status"] == "snow", r["2026-12-09"])
check("widok: dzisiejsze stringi i rekord mocy", v["today"]["e1"] > 0.5 and v["best_peak_w"] == 4800.0, v)

e = N.effective(None)["kinds"]
check("pv_string i pv_dead: włączone, na telefon", e["pv_string"]["on"] and e["pv_string"]["phone"] and e["pv_dead"]["on"] and e["pv_dead"]["phone"])
check("oba mają ważność", N.PRIORITY.get("pv_string") == 2 and N.PRIORITY.get("pv_dead") == 2)
print(f"PVWATCH PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
