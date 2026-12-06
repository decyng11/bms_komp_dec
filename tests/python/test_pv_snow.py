"""Śnieg na panelach: mróz przez dwie doby + wczoraj PV ≤ 35% prognozy → poranna prognoza obcięta (do −35%), po 15:00 bez wpływu."""
import sys
from datetime import timedelta
exec(open("test_pvmodel.py").read().split("def seed_days")[0])
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
now = datetime(2026, 11, 20, 6, 30, tzinfo=TZ); stubs.CLOCK["now"] = now
raw = [0.0] * 24
for h in range(8, 16): raw[h] = 0.5
def mk(t0, t1, ratio, f_=6.0):
    ins = mk_ins()
    ins.temps_src = lambda: {TODAY.isoformat(): t0, (TODAY - timedelta(days=1)).isoformat(): t1}
    ins.fc[(TODAY - timedelta(days=1)).isoformat()] = {"pv_fc": f_, "pv_act": f_ * ratio}
    return ins
a = mk(-3.0, -2.0, 0.1).pv_multipliers(0, raw, now)
chk("śnieg wykryty", a["snow"] == 1.0, a["snow"])
chk("rano obcięte o ~35%", abs(a["mult"][9] - 0.65) < 0.02, a["mult"][9])
chk("po 15:00 bez wpływu", a["mult"][16] == 1.0 and a["mult"][15] == 1.0, a["mult"][14:17])
chk("ciepło: brak", mk(6.0, 5.0, 0.1).pv_multipliers(0, raw, now)["snow"] == 0.0)
chk("mróz, ale wczoraj PV dobre: brak", mk(-3.0, -2.0, 0.8).pv_multipliers(0, raw, now)["snow"] == 0.0)
chk("jutro bez korekty śniegu", mk(-3.0, -2.0, 0.1).pv_multipliers(1, raw, now)["snow"] == 0.0)
chk("brak danych temperatury: brak", mk_ins().pv_multipliers(0, raw, now)["snow"] == 0.0)
print(f"PV-SNOW FAILS={fails}"); sys.exit(1 if fails else 0)
