"""Sztuczne dane do testów backtestu i eksportu prognoz."""
import math, random
from datetime import date, timedelta

def synth_load(n=70, end=date(2026, 11, 20)):
    rnd = random.Random(1); days, prof, temp = {}, {}, {}
    for i in range(n):
        d = end - timedelta(days=n - i); k = d.isoformat()
        t = 8 - 6 * math.sin(i / 30) + rnd.gauss(0, 2)
        days[k] = round(9 + max(0, 16 - t) * 0.35 + (3 if d.weekday() >= 5 else 0) + rnd.gauss(0, 1), 2); temp[k] = round(t, 1)
        sh = [0.02] * 6 + [0.05, 0.06, 0.04, 0.03, 0.03, 0.03, 0.04, 0.04, 0.04, 0.05, 0.07, 0.09, 0.09, 0.07, 0.05, 0.04, 0.03, 0.02]
        s = sum(sh); prof[k] = [round(x / s, 4) for x in sh]
    return {"days": days, "profiles": prof, "temperatures": temp, "away": []}

def synth_pv(n=40, end=date(2026, 11, 20)):
    rnd = random.Random(2); fc = {}; hours = {}
    for i in range(n):
        d = end - timedelta(days=n - i); k = d.isoformat(); act = max(0.5, 6 + rnd.gauss(0, 3))
        rec = {"pv_act": round(act, 2), "pv_lim": 0.0, "pv_fc_by_h": {}, "pv_adj_by_h": {}}
        for h in range(7):
            f = act * 0.7 * rnd.uniform(.8, 1.4) + 0.4; rec["pv_fc_by_h"][str(h)] = round(f, 2); rec["pv_adj_by_h"][str(h)] = round(f * 1.1, 2)
        rec["pv_src"] = {"a": rec["pv_fc_by_h"]["0"], "b": round(rec["pv_fc_by_h"]["0"] * rnd.uniform(.7, 1.3), 2)}
        fc[k] = rec
    return {"fc": fc, "hours": hours}
