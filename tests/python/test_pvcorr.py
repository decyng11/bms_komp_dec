"""Korekta prognozy PV wybierana próbą wstecz (pvcorr): wynik zawsze liczony tylko z tego, co było wiadome."""
import importlib.util, os, random, sys
spec = importlib.util.spec_from_file_location("pvcorr", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "custom_components", "bms_komp_dec", "pvcorr.py"))
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
bad = 0
def check(n, c, x=""):
    global bad
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {x}")); bad += not c
def data(bias, skill, seed=1, n=30, low=None):
    r = random.Random(seed); out = {h: [] for h in range(7)}
    for age in range(1, n + 1):
        a = 1 + 9 * r.random()
        for h in out:
            f = (skill[h] * a + (1 - skill[h]) * (1 + 9 * r.random())) * (low if low and a < 5 else bias)
            out[h].append((age, f, a))
    return out
one = {h: 1.0 for h in range(7)}
p = data(1.6, one); b = P.backtest(p, 1)
check("stale zawyżona ×1,6: błąd z 60% spada prawie do zera", b["raw"] > 55 and b["adj"] < 8, b)
check("mnożnik ≈ 1/1,6", abs(P.day_factor(p, 1, 8.0, b["kind"]) - 0.625) < 0.02, P.day_factor(p, 1, 8.0, b["kind"]))
p = data(1.0, one); b = P.backtest(p, 0)
check("trafna prognoza zostaje bez zmian", b["kind"] == ("raw", 1.0) and P.day_factor(p, 0, 8.0, b["kind"]) == 1.0, b)
far = {h: (1.0 if h < 2 else 0.05) for h in range(7)}; wins = 0
for s in range(12):
    p = data(1.8, far, s); b = P.backtest(p, 5); wins += b["adj"] < 0.75 * b["raw"]
check("daleki dzień, prognoza to szum: korekta wyraźnie lepsza w większości prób", wins >= 9, wins)
check("daleki dzień: wybrana mieszanka z typową produkcją", b["kind"][0] == "mix", b)
p = data(1.0, one, low=0.6)
lo, hi = (P.day_factor(p, 0, f, ("level", 1.0)) for f in (2.0, 9.0))
check("słabe dni zaniżone, słoneczne trafne: osobny mnożnik dla słabego dnia", lo > 1.25 and abs(hi - 1.0) < 0.05, (lo, hi))
check("za mało dni: brak zgadywania", P.factor({0: [(1, 5, 4), (2, 5, 4)]}, 0, 0) is None and P.day_factor({0: []}, 0, 5.0, ("factor", 1.0)) is None and P.backtest({0: []}, 0)["n"] == 0)
q = {0: [(a, 10.0, 5.0 if a > 12 else 1.0) for a in range(1, 25)]}
check("próba nie zna przyszłości: dzień sprzed 12 dni widzi tylko starsze", abs(P.factor(q, 0, 12) - 0.5) < 1e-9)
check("prognoza na 3 dni wcześniej nie zna 3 ostatnich dni", P.predict({3: [(a, 10.0, 2.0 if a <= 5 else 8.0) for a in range(1, 25)]}, 3, 2 + 3, 10.0, ("factor", 1.0)) == 8.0)
check("wynik nigdy nie jest ujemny ani nieskończony", all(0 <= P.predict(data(3.0, far, 3), h, 0, f, k) < 1e3 for h in range(7) for f in (0.1, 1, 30) for k in P.KINDS))
check("mnożnik w granicach 0,4–1,4", P.factor(data(9.0, one), 0, 0) == P.LO and P.factor(data(0.2, one), 0, 0) == P.HI)
print("PVCORR FAILS", bad); sys.exit(1 if bad else 0)
