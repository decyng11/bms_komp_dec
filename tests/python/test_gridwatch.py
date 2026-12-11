"""Monitor napięcia sieci i PV (0.9.6.13): średnia 10 min, minuty ponad progami, seria dób PV poniżej prognozy."""
import sys
from datetime import date
from common import *   # noqa
import common
from custom_components.bms_komp_dec import gridwatch as G
from custom_components.bms_komp_dec import notify_cfg as N

st = {}
t0 = 1_000_000.0
check("brak odczytu → None", G.sample(st, t0, [None, None]) is None)
check("zanik sieci (0 V) nie liczy się jako odczyt", G.sample(st, t0 + 10, [0.0]) is None)
# 20 minut po 30 s na 251 V (faza L2 wyższa)
for i in range(40):
    smp = G.sample(st, t0 + 20 + i * 30, [240.0, 251.0, 238.0])
    G.record(st, "2026-12-11", smp)
d = st["days"]["2026-12-11"]
check("maksimum bierze najwyższą fazę", d["max"] == 251.0, d)
check("średnia 10 min = 251", abs(smp["avg10"] - 251.0) < 0.01, smp)
check("minuty ≥250 V ≈ 19,5", 18.0 <= d["m250"] <= 20.5, d["m250"])
check("minuty ≥253 V = 0", d["m253"] == 0.0, d)
smp = G.sample(st, t0 + 20 + 40 * 30 + 30, [254.0])
G.record(st, "2026-12-11", smp)
check("pojedynczy skok nie podnosi średniej ≥253", st["days"]["2026-12-11"]["m253"] == 0.0)
for i in range(60):
    smp = G.sample(st, t0 + 2000 + i * 30, [254.0])
    G.record(st, "2026-12-11", smp)
check("po 10 min na 254 V liczą się minuty ≥253", st["days"]["2026-12-11"]["m253"] > 5.0, st["days"]["2026-12-11"])
for i in range(40):
    G.record(st, f"2026-11-{i % 28 + 1:02d}-x{i}", {"v": 230.0, "avg10": 230.0, "dt": 30.0})
check("historia przycinana do 30 dób", len(st["days"]) <= G.KEEP_DAYS, len(st["days"]))
v = G.view(st, date(2026, 12, 11))
check("widok: dzień z minutami ≥250", v["days_over"] == 1 and v["rows"][0]["date"] == "2026-12-11", v["rows"][:1])

today = date(2026, 12, 11)
bad = [("2026-12-10", 6.0, 2.0), ("2026-12-09", 5.0, 1.5), ("2026-12-08", 7.0, 3.0)]
r = G.pv_shortfall(bad, today)
check("3 doby <60% → seria", r is not None and len(r["days"]) == 3 and r["ratio"] < 0.45, r)
check("jeden dobry dzień przerywa serię", G.pv_shortfall([("2026-12-10", 6.0, 5.0)] + bad[1:], today) is None)
check("mała prognoza (<2,5 kWh) nie liczy się", G.pv_shortfall([("2026-12-10", 2.0, 0.2)] + bad[1:], today) is None)
check("brak danych z jednego dnia → None", G.pv_shortfall(bad[:2], today) is None)

e = N.effective(None)["kinds"]
check("grid_voltage_high: w skrzynce, bez telefonu", e["grid_voltage_high"]["on"] and not e["grid_voltage_high"]["phone"] and e["grid_voltage_high"]["thr"] == 250.0)
check("pv_under: w skrzynce, bez telefonu", e["pv_under"]["on"] and not e["pv_under"]["phone"])
check("oba rodzaje mają ważność", N.PRIORITY.get("grid_voltage_high") == 2 and N.PRIORITY.get("pv_under") == 2)
print(f"GRIDWATCH PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
