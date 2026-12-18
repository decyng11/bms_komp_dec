"""Ranking wszystkich gotowych taryf na rzeczywistym poborze z sieci (analysis.tariff_rank)."""
import sys
from datetime import date, datetime, timedelta
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import analysis as A, tariff_presets as TP
from custom_components.bms_komp_dec.tariff import profile_from_config

today = date(2026, 11, 14)


def bucket(imp, rce):
    b = [0.0] * 11
    b[A._IMP] = imp
    b[A._BUY_T] = 3600.0; b[A._BUY_S] = 1.0 * 3600.0
    b[A._SELL_T] = 3600.0; b[A._SELL_S] = rce * 3600.0
    return b


# 10 dób: pobór 1 kWh tylko w godzinach 3 i 19; RCE tanie w nocy (0,2) i drogie wieczorem (0,9) → dynamiczne mają coś do wyceny
bk = {}
for i in range(1, 11):
    d = (today - timedelta(days=i)).isoformat()
    bk[d] = [bucket(1.0 if h in (3, 19) else 0.0, 0.2 if h < 6 else (0.9 if 17 <= h < 22 else 0.4)) for h in range(24)]
r = A.tariff_rank(bk, today, current="pge_g12")
rows = {x["key"]: x for x in r["rows"]}
check("ranking: wszystkie 27 taryf (z dynamicznymi)", len(r["rows"]) == len(TP.PRESETS) == 27 and r["dynamic_included"], (len(r["rows"]), len(TP.PRESETS)))
check("ranking: 10 dób, 20 kWh", r["days"] == 10 and abs(r["import_kwh"] - 20.0) < 0.01, (r["days"], r["import_kwh"]))
check("ranking: posortowany rosnąco po koszcie", all(r["rows"][i]["cost"] <= r["rows"][i + 1]["cost"] for i in range(len(r["rows"]) - 1)) and r["best"] == r["rows"][0]["key"])
check("ranking: G11 PGE = 20 kWh × cena G11", abs(rows["pge_g11"]["cost"] - 20 * TP.get("pge_g11")["off"]) < 0.01, rows["pge_g11"])
check("ranking: na miesiąc ×3, średnia = koszt / kWh", abs(rows["pge_g11"]["per_month"] - rows["pge_g11"]["cost"] * 3) < 0.02 and abs(rows["pge_g11"]["avg"] - rows["pge_g11"]["cost"] / 20) < 0.001)
# oracle strefowej: godziny 3 (poza szczytem) i 19 (szczyt w dni robocze), każda doba osobno wg profilu z presetu
for key in ("tauron_g12", "enea_g12w", "pge_g12", "energa_g12r", "tauron_g13", "pge_g12n"):
    v = TP.get(key); prof = profile_from_config({"tariff_preset": key}); exp = 0.0
    for k in bk:
        dd = date.fromisoformat(k)
        exp += v["peak"] if prof.is_peak(datetime(dd.year, dd.month, dd.day, 3)) else v["off"]
        exp += v["peak"] if prof.is_peak(datetime(dd.year, dd.month, dd.day, 19)) else v["off"]
    check(f"ranking: {key} zgodny z oknami presetu", abs(rows[key]["cost"] - round(exp, 2)) < 0.011, (rows[key]["cost"], exp))
fit = TP.dynamic_fit({"tariff_preset": "dyn_tauron"})
exp = 10 * (fit["a"] * 0.2 + fit["b"][3]) + 10 * (fit["a"] * 0.9 + fit["b"][19])
check("ranking: dynamiczna = a × RCE + b z godziny", abs(rows["dyn_tauron"]["cost"] - round(exp, 2)) < 0.011, (rows["dyn_tauron"]["cost"], exp))
check("ranking: znacznik bieżącej taryfy", rows["pge_g12"]["current"] and sum(1 for x in r["rows"] if x["current"]) == 1)
check("ranking: rodzaje (strefowa / jednostrefowa / dynamiczna)", rows["pge_g11"]["kind"] == "jednostrefowa" and rows["pge_g12"]["kind"] == "strefowa" and rows["dyn_pge"]["kind"].startswith("dynamiczna"))
# stała cena sprzedaży → bez taryf dynamicznych
flat = {k: [bucket(1.0 if h in (3, 19) else 0.0, 0.3) for h in range(24)] for k in bk}
rf = A.tariff_rank(flat, today)
check("ranking: stały RCE → dynamiczne pominięte (18 zwykłych taryf)", not rf["dynamic_included"] and len(rf["rows"]) == 18 and "dyn_pge" not in {x["key"] for x in rf["rows"]} and "pominięte" in rf["note"], (len(rf["rows"]), rf["note"][-60:]))
check("ranking: brak danych → None", A.tariff_rank({}, today) is None)
check("ranking: brak poboru → None", A.tariff_rank({k: [bucket(0.0, 0.4) for _ in range(24)] for k in bk}, today) is None)
print(f"TARIFFRANK PASS={common.PASS} FAIL={common.FAIL}")
sys.exit(1 if common.FAIL else 0)
