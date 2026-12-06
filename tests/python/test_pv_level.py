"""Współczynnik PV zależny od poziomu prognozy: dni słabe liczone osobno od mocnych."""
import sys
from datetime import timedelta
exec(open("test_pvmodel.py").read().split("def seed_days")[0])
def seed(ins):
    for i in range(1, 21):
        d = (TODAY - timedelta(days=i)).isoformat()
        low = i % 2 == 0
        f_ = 4.0 if low else 14.0
        a_ = f_ * (0.5 if low else 0.95)
        ins.fc[d] = {"pv_fc": f_, "pv_act": a_, "pv_fc_by_h": {"0": f_, "1": f_}}
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
ins = mk_ins(); seed(ins)
now = datetime(2026, 11, 20, 6, 0, tzinfo=TZ); stubs.CLOCK["now"] = now
def raw_for(kwh):
    r = [0.0] * 24
    for h in range(9, 15): r[h] = kwh / 6
    return r
lo = ins.pv_multipliers(1, raw_for(4.0), now)
hi = ins.pv_multipliers(1, raw_for(14.0), now)
chk("dzień słaby: współczynnik poniżej ogólnego (~0,72)", lo["factor"] < 0.68, lo["factor"])
chk("dzień mocny: współczynnik powyżej ogólnego", hi["factor"] > 0.76, hi["factor"])
chk("słaby dzień dostaje niższe mnożniki niż mocny", lo["mult"][11] < hi["mult"][11], (lo["mult"][11], hi["mult"][11]))
ins2 = mk_ins()
for i in range(1, 21):
    ins2.fc[(TODAY - timedelta(days=i)).isoformat()] = {"pv_fc": 10.0, "pv_act": 7.0, "pv_fc_by_h": {"0": 10.0, "1": 10.0}}
chk("jednakowy błąd na każdym poziomie: bez korekty poziomu", ins2.pv_multipliers(1, raw_for(10.0), now)["level"] == 1.0)
print(f"PV-LEVEL FAILS={fails}"); sys.exit(1 if fails else 0)
