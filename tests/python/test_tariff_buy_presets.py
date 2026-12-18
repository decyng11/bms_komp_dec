"""Gotowe taryfy zakupu: okna, weekendy, ceny brutto/netto, ceny stałe w G12wTariff."""
import sys
sys.path.insert(0, ".")
from common import *   # noqa
import common
from datetime import datetime
import importlib
from custom_components.bms_komp_dec import tariff_presets as TP, tariff as T

fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m)
    fails += 0 if c else 1

check(len(TP.PRESETS) == 27 and TP.options()[0] == "custom", "18 strefowych + 9 dynamicznych + własna")
check(TP.prices_for({}) is None and TP.prices_for({"tariff_preset": "custom"}) is None, "własna: brak cen stałych")
p = TP.prices_for({"tariff_preset": "pge_g12"})
check(p == {"peak": 1.2491, "off_peak": 0.6111}, "PGE G12 brutto")
n = TP.prices_for({"tariff_preset": "pge_g12", "tariff_prices_gross": False})
check(abs(n["peak"] - 1.2491 / 1.23) < 1e-3, "przełącznik netto = brutto/1,23")
g = T.profile_from_config({"tariff_preset": "pge_g12"}); w = T.profile_from_config({"tariff_preset": "pge_g12w"})
sat = datetime(2026, 12, 19, 10)
check(g.is_peak(sat) and not w.is_peak(sat), "G12: sobota szczyt; G12w: tanio")
check(not g.is_peak(datetime(2026, 12, 18, 14)) and g.is_peak(datetime(2026, 12, 18, 10)), "G12: 13-15 tanio, 10 szczyt")
g11 = T.profile_from_config({"tariff_preset": "tauron_g11"})
check(not g11.is_peak(datetime(2026, 12, 18, 10)), "G11 jednostrefowa: brak szczytu")
class H:  # minimalny hass do G12wTariff
    states = type("S", (), {"get": staticmethod(lambda e: None)})()
t = T.G12wTariff.__new__(T.G12wTariff); t.prices = {"peak": 0.5, "off_peak": 0.3}; t.fixed = None; t.entity_id = "x"; t.hass = H()
t.set_fixed(p)
check(t.prices == {"peak": 1.2491, "off_peak": 0.6111}, "set_fixed nadpisuje nauczone")
t.set_fixed(None)
check(t.fixed is None, "zdjęcie cen stałych")
cfg = {"tariff_preset": "dyn_tauron"}
check(TP.is_dynamic(cfg) and TP.has_preset(cfg) and TP.prices_for(cfg) is None, "dynamiczna: bez cen stałych")
f = TP.dynamic_fit(cfg)
check(f and abs(f["a"] - 1.23) < 1e-9 and len(f["b"]) == 24, "model a=VAT, b na 24 godziny")
from custom_components.bms_komp_dec import pricefeed as PF
pr = PF.predict([0.5] * 24, f)
exp = (0.5 + 0.0892 + 0.005) * 1.23 + 0.3565
check(abs(pr[10] - exp) < 2e-3, f"cena godzinowa Tauron przy RCE 0,50 = {pr[10]} (~{exp:.3f})")
fn = TP.dynamic_fit({"tariff_preset": "dyn_tauron", "tariff_prices_gross": False})
check(abs(PF.predict([0.5] * 24, fn)[10] - exp / 1.23) < 2e-3, "netto = brutto/1,23")
check(TP.dynamic_fit({"tariff_preset": "pge_g12"}) is None and not TP.is_dynamic({"tariff_preset": "pge_g12"}), "strefowa: bez modelu dynamicznego")
pg = T.profile_from_config({"tariff_preset": "pge_g12"})
check(not pg.is_peak(datetime(2026, 12, 18, 14)) and pg.is_peak(datetime(2026, 12, 18, 16)), "PGE G12 zimą: 13-15 tanio, 16 szczyt")
check(not pg.is_peak(datetime(2026, 7, 15, 16)) and pg.is_peak(datetime(2026, 7, 15, 14)), "PGE G12 latem: 15-17 tanio, 14 szczyt")
g13 = T.profile_from_config({"tariff_preset": "tauron_g13"})
check(g13.is_peak(datetime(2026, 12, 18, 17)) and not g13.is_peak(datetime(2026, 7, 15, 17)) and g13.is_peak(datetime(2026, 7, 15, 20)), "G13: popołudnie zimą 16-21, latem 19-22")
check(not g13.is_peak(datetime(2026, 12, 19, 8)), "G13: sobota tania")
en = T.profile_from_config({"tariff_preset": "enea_g12w"}); st = T.profile_from_config({"tariff_preset": "eon_g12w"})
check(en.is_peak(datetime(2026, 12, 18, 20)) and not en.is_peak(datetime(2026, 12, 18, 21)), "Enea G12w: tanio od 21")
check(st.is_peak(datetime(2026, 12, 18, 21)) and not st.is_peak(datetime(2026, 12, 19, 21)), "Stoen G12w: szczyt do 22, weekend tani")
check(TP.prices_for({"tariff_preset": "eon_g12"})["off_peak"] == 0.6501 and TP.is_dynamic({"tariff_preset": "pstryk_eon"}), "E.ON G12 cena, Pstryk w Stoen")
n = T.profile_from_config({"tariff_preset": "pge_g12n"})
check(n.is_peak(datetime(2026, 12, 19, 10)) and not n.is_peak(datetime(2026, 12, 20, 10)), "G12n: sobota szczyt, niedziela tania")
check(not n.is_peak(datetime(2026, 12, 18, 3)) and n.is_peak(datetime(2026, 12, 18, 6)), "G12n: tanio 1-5, potem szczyt")
er = T.profile_from_config({"tariff_preset": "energa_g12r"})
check(not er.is_peak(datetime(2026, 12, 18, 14)) and er.is_peak(datetime(2026, 12, 18, 17)) and not er.is_peak(datetime(2026, 12, 18, 23)), "Energa G12r: 13-16 i 22-7 tanio")
print("BUY PRESETS FAILS", fails); sys.exit(1 if fails else 0)
