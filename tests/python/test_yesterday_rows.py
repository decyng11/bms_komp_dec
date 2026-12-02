"""Tabela „Wczoraj” z rzeczywistych koszyków Insights."""
import sys
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import planview as PV

fails = 0
def check(c, name):
    global fails
    print(("ok   " if c else "FAIL ") + name)
    if not c: fails += 1

b = [None] * 24
b[2] = [1.0, 0, 1.5, 0, 1.2, 0, 0.6, 1, 0, 0, 50.0]
b[12] = [0.5, 2.0, 0, 1.2, 0, 0, 0, 0, 1.0, 1, 60.0]
r = PV.yesterday_rows(b, "2026-11-27")
check(len(r["rows"]) == 2, "tylko godziny z danymi")
check(r["rows"][0]["action"] == "grid" and r["rows"][0]["buy"] == 0.6, "ładowanie z sieci rozpoznane")
check(abs(r["rows"][0]["cost"] - 0.9) < 1e-6 and r["rows"][1]["cost"] < 0, "koszt i przychód godziny")
_t = PV.plan_table({"start": "2026-12-02T00:00:00", "soc": [100.0, 100.0], "pv": [0, 0], "load": [1.5, 1.5], "buy": [0.68, 0.68], "sell": [1, 1],
                    "grid": [1, 0], "sale": [0, 0], "peak": [0, 0], "floor": [20, 20], "hold": [0, 0], "soc_now": 100.0}, 15.0)
check([r["action"] for r in _t["rows"]] == ["gridhome", "idle"] and _t["rows"][0]["label"] == "Dom z sieci", "okno ładowania przy pełnej baterii: „Dom z sieci”")
check([x["h"] for x in PV.yesterday_rows(b, "2026-12-02", None, 5)["rows"]] == [2], "upto: tylko godziny, które już minęły")
check(len(PV.yesterday_rows(b, "2026-12-02", None, 2)["rows"]) == 0, "upto: przed pierwszą godziną z danymi pusto")
check(PV.yesterday_rows(None, "x") == {"rows": [], "totals": None, "match": None}, "brak danych = pusta tabela")
# zgodność SOC z planem z rana: ≤ 5 pp zgodnie, ≤ 12 pp częściowo, więcej = inaczej niż plan
_b = [[0.5, 0.0, 0.2, 0.0, 0.0, 0.0, 0.7, 1.0, 0.3, 1.0, soc] for soc in (60.0, 60.0, 60.0, 60.0)] + [None] * 20
_m = PV.yesterday_rows(_b, "x", [58.0, 52.0, 40.0, None] + [None] * 20)
check([r["match"] for r in _m["rows"]] == ["ok", "mid", "bad", None], "kropki zgodności: ok / mid / bad / brak planu: %s" % [r["match"] for r in _m["rows"]])
check(_m["match"] == {"ok": 1, "mid": 1, "bad": 1, "n": 3}, "podsumowanie zgodności: %s" % _m["match"])
check(PV.yesterday_rows(_b, "x")["match"] is None, "bez planu z rana nie ma zgodności")

print(f"WCZORAJ PASS FAIL={fails}")
sys.exit(1 if fails else 0)
