"""Rachunek w okresie rozliczeniowym: okresy i odczyty, przedziały cenowe, net-billing/net-metering, depozyt, prognoza z zakresem."""
import sys
sys.path.insert(0, ".")
from common import *   # noqa
from datetime import date, datetime, timedelta
from custom_components.bms_komp_dec import energybill as E

fails = 0
def check(c, name, info=""):
    global fails
    print(("ok   " if c else "FAIL ") + name + ("" if c else f"  {info}"))
    if not c: fails += 1

def near(a, b, t=0.01): return a is not None and abs(a - b) <= t

# --- godziny i śmieci w konfiguracji
check(E.parse_hours("7-13") == set(range(7, 13)), "7-13 = godziny 7…12")
check(E.parse_hours("22-6") == {22, 23, 0, 1, 2, 3, 4, 5}, "22-6 przez północ")
check(E.parse_hours("7-13, 16-21") == set(range(7, 13)) | set(range(16, 21)), "dwa zakresy")
check(E.parse_hours("") == set(range(24)) and E.parse_hours("0-24") == set(range(24)), "puste i 0-24 = cała doba")
check(E.parse_hours("abc") is None and E.parse_hours("5-5") is None and E.parse_hours("5-30") is None, "błędne zakresy odrzucone")
c0 = E.clean_cfg({"start_day": 99, "months": 5, "mode": "x", "vat": "abc", "zones": [{"name": ""}, {"name": "A", "hours": "zzz"}, "x"], "readings": ["2026-11-14", "bzdura"]})
check(c0["start_day"] == 28 and c0["months"] == 1 and c0["mode"] == "net_billing" and c0["vat"] == 23.0 and c0["zones"] == [] and c0["readings"] == ["2026-11-14"], "clean_cfg: śmieci → wartości domyślne", c0)
check(E.clean_cfg(None)["months"] == 1, "clean_cfg(None)")

# --- okresy rozliczeniowe i odczyty
c = E.clean_cfg({"start_day": 16})
check(E.period_bounds(c, date(2026, 12, 4)) == (date(2026, 11, 16), date(2026, 12, 16)), "okres 16.–16.")
check(E.period_bounds(c, date(2026, 12, 16)) == (date(2026, 12, 16), date(2027, 1, 16)), "dzień graniczny należy do nowego okresu")
c = E.clean_cfg({"start_day": 16, "readings": ["2026-11-14"]})
check(E.period_bounds(c, date(2026, 11, 20)) == (date(2026, 11, 14), date(2026, 12, 16)), "odczyt 14.11 zastępuje 16.11")
check(E.period_bounds(c, date(2026, 10, 20)) == (date(2026, 10, 16), date(2026, 11, 14)), "okres przed odczytem kończy się 14.11")
c = E.clean_cfg({"start_day": 1, "months": 2, "tariff_start": "2026-03-01"})
check(E.period_bounds(c, date(2026, 12, 4)) == (date(2026, 11, 1), date(2027, 1, 1)), "okres dwumiesięczny od miesiąca startu taryfy")
c = E.clean_cfg({"start_day": 1, "months": 12, "tariff_start": "2025-07-01"})
check(E.period_bounds(c, date(2026, 12, 4)) == (date(2026, 7, 1), date(2027, 7, 1)), "okres roczny")

# --- przedziały: węższy wygrywa, luki
Z = [{"name": "Szczyt", "energy": 0.9, "dist": 0.3, "days": "work", "hours": "7-13,16-21"},
     {"name": "Reszta", "energy": 0.5, "dist": 0.2},
     {"name": "Zima", "energy": 0.7, "dist": 0.25, "months": [11, 12, 1, 2, 3], "days": "work", "hours": "16-21"}]
c = E.clean_cfg({"zones": Z})
check(E.zone_for(c, date(2026, 12, 2), 17)["name"] == "Zima", "węższy przedział (zimowy) wygrywa ze szczytem")
check(E.zone_for(c, date(2026, 7, 8), 17)["name"] == "Szczyt", "latem szczyt")
check(E.zone_for(c, date(2026, 12, 5), 17)["name"] == "Reszta", "sobota: reszta")
check(E.zone_for(c, date(2026, 12, 24), 17)["name"] == "Reszta", "Wigilia = dzień wolny")
check(E.zone_for(c, date(2026, 12, 2), 3)["name"] == "Reszta", "noc: reszta")
check(E.zone_gaps(c) == [], "brak luk")
cg = E.clean_cfg({"zones": [{"name": "Szczyt", "energy": 1, "dist": 0, "hours": "7-13"}]})
check(len(E.zone_gaps(cg)) > 0, "luka wykryta (zostają godziny poza 7-13)")

# --- agregacja: bilansowanie godzinowe, VAT
H = {"2026-12-02T10": [2.0, 1.0, 0.9, 0.4], "2026-12-02T11": [0.0, 1.5, 0.9, 0.5]}
cfg = E.clean_cfg({"zones": [{"name": "A", "energy": 1.23, "dist": 0.0}], "vat": 23, "gross": True, "mode": "none"})
a = E.aggregate(cfg, H, date(2026, 12, 1), date(2026, 12, 31))
check(near(a["imp"], 1.0) and near(a["exp"], 1.5), "bilansowanie godzinowe: 2−1 = 1 kWh pobór, 1,5 oddanie", a)
cfg2 = dict(cfg, hourly_balance=False)
a2 = E.aggregate(cfg2, H, date(2026, 12, 1), date(2026, 12, 31))
check(near(a2["imp"], 2.0) and near(a2["exp"], 2.5), "bez bilansowania: surowe wartości")
r = E.settle(cfg, a, [], date(2026, 12, 1), date(2027, 1, 1))
check(near(r["energy"], 1.23) and near(r["total"], 1.23), "cena brutto 1,23 → rachunek 1,23 zł za 1 kWh", r)
cn = E.clean_cfg({"zones": [{"name": "A", "energy": 1.0, "dist": 0.0}], "gross": False, "mode": "none"})
r = E.settle(cn, E.aggregate(cn, H, date(2026, 12, 1), date(2026, 12, 31)), [], date(2026, 12, 1), date(2027, 1, 1))
check(near(r["energy"], 1.23), "cena netto 1,00 + VAT 23% → 1,23 zł", r)
cf = E.clean_cfg({"zones": [{"name": "A", "energy": 0.0, "dist": 0.0}], "fixed_month": 30.0, "mode": "none", "extra_kwh": 0.1})
r = E.settle(cf, E.aggregate(cf, H, date(2026, 12, 1), date(2026, 12, 31)), [], date(2026, 12, 1), date(2027, 1, 1))
check(near(r["fixed"], 30.0) and near(r["dist"], 0.1), "opłata stała miesięczna + opłata za kWh", r)
r = E.settle(cf, E.aggregate(cf, H, date(2026, 12, 1), date(2026, 12, 31)), [], date(2026, 12, 1), date(2027, 1, 1), fixed_frac=0.5)
check(near(r["fixed"], 15.0), "opłaty stałe proporcjonalnie do upływu okresu")

# --- net-billing: depozyt, FIFO, wygasanie i zwrot
nb = E.clean_cfg({"zones": [{"name": "A", "energy": 1.0, "dist": 0.5}], "gross": True, "vat": 0, "mode": "net_billing", "deposit_factor": 1.23, "hourly_balance": False})
Hn = {"2026-06-10T12": [0.0, 10.0, 0.0, 0.40], "2026-12-02T18": [4.0, 0.0, 0.0, 0.0]}
june = E.aggregate(nb, Hn, date(2026, 6, 1), date(2026, 7, 1))
rj = E.settle(nb, june, [], date(2026, 6, 1), date(2026, 7, 1))
check(near(rj["sales_value"], 10 * 0.40 * 1.23) and len(rj["lots"]) == 1 and near(rj["lots"][0]["amount"], 4.92), "sprzedaż 10 kWh po 0,40 × 1,23 = 4,92 zł do depozytu", rj)
dec = E.aggregate(nb, Hn, date(2026, 12, 1), date(2027, 1, 1))
rd = E.settle(nb, dec, rj["lots"], date(2026, 12, 1), date(2027, 1, 1))
check(near(rd["covered"], 4.0) and near(rd["total"], 2.0) and near(rd["lots"][0]["amount"], 0.92), "depozyt pokrywa tylko energię (4 zł), dystrybucja 2 zł zostaje, reszta 0,92 zł przechodzi dalej", rd)
rx = E.settle(nb, E.aggregate(nb, Hn, date(2027, 7, 1), date(2027, 8, 1)), rj["lots"], date(2027, 7, 1), date(2027, 8, 1))
check(near(rx["expired"], 4.92) and near(rx["refund"], 4.92 * 0.3) and not rx["lots"], "po 12 miesiącach depozyt wygasa; zwrot do 30%", rx)
Hneg = {"2026-06-10T12": [0.0, 10.0, 0.0, -0.20]}
rn = E.settle(nb, E.aggregate(nb, Hneg, date(2026, 6, 1), date(2026, 7, 1)), [], date(2026, 6, 1), date(2026, 7, 1))
check(near(rn["sales_value"], 0.0), "ujemna cena sprzedaży liczona jak 0", rn)
Hm = {"2026-12-02T12": [0.0, 1.0, 0.0, 0.2], "2026-12-02T13": [0.0, 1.0, 0.0, 0.6]}
nm = dict(nb, rce="monthly")
check(near(E.aggregate(nm, Hm, date(2026, 12, 1), date(2027, 1, 1))["sales"], 0.8), "RCEm: obie godziny po średniej miesiąca 0,40", E.aggregate(nm, Hm, date(2026, 12, 1), date(2027, 1, 1)))
check(near(E.aggregate(nb, Hm, date(2026, 12, 1), date(2027, 1, 1))["sales"], 0.8), "RCE godzinowe: 0,2 + 0,6")

# --- net-metering: magazyn kWh
nmc = E.clean_cfg({"zones": [{"name": "A", "energy": 1.0, "dist": 0.5}], "vat": 0, "mode": "net_metering", "bank_factor": 0.8, "hourly_balance": False})
Hk = {"2026-06-10T12": [0.0, 10.0, 0.0, 0.0], "2026-12-02T18": [4.0, 0.0, 0.0, 0.0], "2026-12-03T18": [10.0, 0.0, 0.0, 0.0]}
rk = E.settle(nmc, E.aggregate(nmc, Hk, date(2026, 6, 1), date(2026, 7, 1)), [], date(2026, 6, 1), date(2026, 7, 1))
check(near(rk["lots"][0]["amount"], 8.0), "magazyn: 10 kWh × 0,8 = 8 kWh", rk)
rk2 = E.settle(nmc, E.aggregate(nmc, Hk, date(2026, 12, 1), date(2027, 1, 1)), rk["lots"], date(2026, 12, 1), date(2027, 1, 1))
check(near(rk2["settled_kwh"], 8.0) and near(rk2["energy"], 6.0) and near(rk2["dist"], 3.0) and not rk2["lots"], "8 kWh z magazynu zdejmuje energię i dystrybucję zmienną; 6 kWh płatne", rk2)

# --- całość: brak danych, okres, prognoza z zakresem
check(E.compute({}, {}, datetime(2026, 12, 4, 8))["ok"] is False, "brak godzin: bez błędu")
hrs = {}
rnd = __import__("random").Random(5)
d = date(2026, 10, 1)
while d < date(2026, 12, 4):
    for h in range(24):
        pv = max(0.0, 3 - abs(h - 12) * 0.5) if 7 <= h <= 17 else 0.0
        load = 0.5 + (1.0 if 17 <= h <= 21 else 0.0) + rnd.random() * 0.4
        hrs[f"{d}T{h:02d}"] = [round(max(load - pv, 0), 3), round(max(pv - load, 0), 3), 0.7, 0.3]
    d += timedelta(days=1)
cfgf = {"start_day": 16, "readings": ["2026-11-14"], "zones": Z, "fixed_month": 30}
rr = E.compute(cfgf, hrs, datetime(2026, 12, 4, 8, 10))
fc = rr["forecast"]
check(rr["ok"] and rr["current"]["start"] == "2026-11-14" and rr["current"]["end"] == "2026-12-15", "bieżący okres 14.11–15.12", rr["current"])
check(fc and fc["low"] <= fc["total"] <= fc["high"] and fc["high"] > fc["low"], "prognoza z zakresem (niżej ≤ środek ≤ wyżej)", fc)
check(rr["current"]["total"] < fc["total"], "„do tej pory” mniej niż prognoza za cały okres")
check(rr["history"] and rr["history"][-1]["end"] == "2026-11-13", "historia: poprzedni okres kończy się 13.11")
check(rr["forecast"] == E.compute(cfgf, hrs, datetime(2026, 12, 4, 8, 10))["forecast"], "prognoza powtarzalna (te same liczby przy odświeżeniu)")

# --- import historii z rejestratora i nowe klucze ustawień
from custom_components.bms_komp_dec.billhours import BillHours
c2 = E.clean_cfg({"import_entity": " Sensor.Pobor_Total ", "export_entity": "switch.x", "compare_import": "sensor.a b", "backfill_sell": 9})
check(c2["import_entity"] == "sensor.pobor_total" and c2["export_entity"] == "" and c2["compare_import"] == "" and c2["backfill_sell"] == 5.0, "klucze encji: tylko sensor.*, bez spacji; cena ≤ 5", c2)
bh = BillHours.__new__(BillHours)
bh.hours = {"2026-11-01T10": [1.0, 0.0, 0.7, 0.3]}
bh.save = lambda: None
n = bh.merge_backfill({"2026-11-01T10": 9.0, "2026-11-01T11": 2.0, "2026-12-04T09": 1.0, "2026-12-04T12": 5.0}, {"2026-11-01T11": 0.5, "2026-11-01T12": -1}, 0.25, datetime(2026, 12, 4, 12, 30))
check(n == 2 and "2026-11-01T12" not in bh.hours and "2026-12-04T12" not in bh.hours and bh.hours["2026-11-01T10"][0] == 1.0, "backfill: nie nadpisuje godzin EMS, pomija bieżącą godzinę", bh.hours)
check(bh.hours["2026-11-01T11"] == [2.0, 0.5, 0.0, 0.25], "backfill: wiersz [imp, exp, 0, cena sprzedaży]", bh.hours.get("2026-11-01T11"))
print(f"ENERGYBILL PASS FAIL={fails}")
sys.exit(1 if fails else 0)
