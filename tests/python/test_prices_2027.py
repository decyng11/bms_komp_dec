"""Ceny 2027: gotowe taryfy przełączają się same 1.01.2027 (tylko tam, gdzie stawki są potwierdzone) i przypomnienie o opłatach stałych."""
import sys
from datetime import date, datetime
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import tariff_presets as TP, analysis, energybill as EB

OLD, NEW = date(2026, 12, 31), date(2027, 1, 1)


def pr(key, day):
    p = TP.prices_for({"tariff_preset": key}) if day is None else TP.prices_for({"tariff_preset": key}, day)
    return (p["peak"], p["off_peak"])


# ---------------- do 31.12.2026 nic się nie zmienia
check("2026: PGE G12", pr("pge_g12", OLD) == (1.2491, 0.6111), pr("pge_g12", OLD))
check("2026: PGE G11", pr("pge_g11", OLD) == (1.0991, 1.0991), pr("pge_g11", OLD))
# ---------------- od 1.01.2027 potwierdzone stawki (zgodne z opublikowanymi: PGE 1,09 / 1,24+0,61 / 1,29+0,68)
for key, want in (("pge_g11", (1.0902, 1.0902)), ("pge_g12", (1.2383, 0.6111)), ("pge_g12w", (1.2899, 0.6843)), ("pge_g12n", (1.1554, 0.5448)),
                  ("tauron_g11", (0.9638, 0.9638)), ("tauron_g12", (1.0694, 0.6347)), ("tauron_g12w", (1.2230, 0.6306)),
                  ("enea_g11", (0.9707, 0.9707)), ("enea_g12", (1.1080, 0.5867)), ("enea_g12w", (1.1895, 0.5865)),
                  ("energa_g11", (1.0942, 1.0942))):
    check(f"2027: {key}", pr(key, NEW) == want, pr(key, NEW))
# ---------------- bez potwierdzonych stawek zostają dotychczasowe (nie zgadujemy)
for key, want in (("energa_g12", (1.2386, 0.6237)), ("energa_g12w", (1.2924, 0.6497)), ("eon_g11", (1.0291, 1.0291)), ("eon_g12", (1.1067, 0.7363)),
                  ("eon_g12w", (1.1459, 0.7953)), ("tauron_g13", (1.12, 0.6276))):
    p = TP.get(key, NEW); check(f"2027 gotowe brutto: {key}", (p["peak"], p["off"]) == want, (p["peak"], p["off"]))
    check(f"2026 bez zmian: {key}", TP.get(key, OLD) is TP.PRESETS[key])
for key in ("energa_g12r",):
    check(f"2027 bez potwierdzenia: {key} bez zmian", pr(key, NEW) == pr(key, OLD), (pr(key, OLD), pr(key, NEW)))
check("2027: ceny netto = brutto / 1,23", TP.prices_for({"tariff_preset": "pge_g12", "tariff_prices_gross": False}, NEW)["peak"] == round(1.2383 / 1.23, 4))
# ---------------- taryfy dynamiczne: dystrybucja 2027
for key, old, new in (("dyn_pge", 0.5975, 0.5887), ("dyn_tauron", 0.4724, 0.4623), ("pstryk_eon", 0.4462, 0.4411)):
    a, b = TP.dynamic_fit({"tariff_preset": key}, OLD)["b"][0], TP.dynamic_fit({"tariff_preset": key}, NEW)["b"][0]
    check(f"dynamiczna {key}: dystrybucja 2027", (a, b) == (old, new), (a, b))
# ---------------- bez podanej daty decyduje zegar HA
at(2026, 12, 31, 23, 59)
check("zegar 31.12: stare", pr("pge_g12", None) == (1.2491, 0.6111))
at(2027, 1, 1, 0, 1)
check("zegar 1.01: nowe", pr("pge_g12", None) == (1.2383, 0.6111))
check("get() też wg zegara", TP.get("enea_g12")["peak"] == 1.108, TP.get("enea_g12"))
# ---------------- przełączenie bez restartu
for now, want in (((2026, 12, 31, 12, 0), 1.2491), ((2027, 1, 1, 12, 0), 1.2383)):
    at(*now)
    hass, c, opt0, rt = build()
    cfg = dict(const.SCHEDULER_DEFAULTS); cfg["tariff_preset"] = "pge_g12"
    opt = scheduler.ScheduleOptimizer(hass, c, cfg)
    opt.refresh_preset_prices()
    check(f"planer {now[0]}: cena szczytu {want}", opt.tariff.prices["peak"] == want, opt.tariff.prices)
at(2026, 12, 31, 23, 59)
hass, c, opt0, rt = build()
opt = scheduler.ScheduleOptimizer(hass, c, {**const.SCHEDULER_DEFAULTS, "tariff_preset": "pge_g12"})
opt.refresh_preset_prices()
at(2027, 1, 1, 0, 0, 30)
opt.refresh_preset_prices()
check("ten sam planer po północy ma ceny 2027", opt.tariff.prices["peak"] == 1.2383, opt.tariff.prices)
# ---------------- ranking taryf liczony wg podanego dnia
buckets = {}
import custom_components.bms_komp_dec.analysis as an
row = [0.0] * 16
row[an._IMP] = 1.0
for day in ("2027-01-05",):
    buckets[day] = [list(row) for _ in range(24)]
r = analysis.tariff_rank(buckets, date(2027, 1, 6))
got = {x["key"]: x["cost"] for x in r["rows"]}
check("ranking 2027: PGE G11 = 24 kWh × 1,0902", got["pge_g11"] == round(24 * 1.0902, 2), got.get("pge_g11"))

# ---------------- przypomnienie o opłatach stałych
check("przed 2027 brak przypomnienia", EB.fee_notice({"fixed_month": 30.0}, date(2026, 12, 31)) is False)
check("od 2027: przypomnij, gdy nie zapisano od nowego roku", EB.fee_notice({"fixed_month": 30.0}, date(2027, 1, 2)) is True)
check("zapisane w 2027: cisza", EB.fee_notice({"fixed_month": 30.0, "fixed_checked": "2027-01-03"}, date(2027, 1, 5)) is False)
check("zapisane w 2026: nadal przypomnij", EB.fee_notice({"fixed_month": 30.0, "fixed_checked": "2026-10-01"}, date(2027, 1, 5)) is True)
check("po kwartale już nie", EB.fee_notice({"fixed_month": 30.0}, date(2027, 4, 1)) is False)
check("clean_cfg trzyma datę, odrzuca śmieci", EB.clean_cfg({"fixed_checked": "2027-01-03"})["fixed_checked"] == "2027-01-03" and EB.clean_cfg({"fixed_checked": "x"})["fixed_checked"] is None)

at(2027, 1, 10, 12, 0)
hass, c, opt0, rt = build()
rt.state["energybill_cfg"] = EB.clean_cfg({"fixed_month": 30.0})
check("rachunek: flaga przypomnienia", rt.energybill_payload().get("fee_notice") is True)
res = rt.energybill_set({"fixed_month": 34.0})
check("po zapisie ustawień przypomnienie znika", res.get("fee_notice") is False and rt.state["energybill_cfg"]["fixed_checked"] == "2027-01-10", (res.get("fee_notice"), rt.state["energybill_cfg"].get("fixed_checked")))
rt.state["energybill_cfg"] = None
rt.state.pop("energybill_cfg")
check("nieskonfigurowany rachunek: bez przypomnienia", rt.energybill_payload().get("fee_notice") is False)
res = rt.energybill_set({"fixed_checked": "2030-01-01", "fixed_month": 1})
check("datę stawia serwer, nie panel", rt.state["energybill_cfg"]["fixed_checked"] == "2027-01-10", rt.state["energybill_cfg"]["fixed_checked"])

print("PRICES 2027", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
