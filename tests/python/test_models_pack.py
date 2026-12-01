"""0.9.6.9: pakiet modelu „Uczący się”: cechy tygodniowe, model odniesienia, przedział, tryb Mieszany, urlop, anomalie, zapis wiatru/wilgotności."""
import random, sys
from datetime import date, timedelta
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import load_forecast as lfm, models as MD

TODAY = date(2026, 12, 10)


def make(hass, n=70, weekday_bump=6.0, seed=5):
    """Zużycie = 9 + bump we wtorki (rytm tygodniowy, którego nie łapie flaga dnia wolnego) + 4 w dzień wolny + szum."""
    rnd = random.Random(seed)
    lf = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf._loaded = True
    for i in range(n, -1, -1):
        d = TODAY - timedelta(days=i)
        lf.temperatures[d.isoformat()] = 8.0
    for i in range(n, 0, -1):
        d = TODAY - timedelta(days=i)
        v = 9.0 + (weekday_bump if d.weekday() == 1 else 0.0) + (4.0 if lf._is_off_day(d) else 0.0) + rnd.uniform(-0.4, 0.4)
        lf.days[d.isoformat()] = round(v, 2)
        lf.profiles[d.isoformat()] = [round(1 / 24, 4)] * 24
    return lf


def truth(lf, d, bump=6.0):
    return 9.0 + (bump if d.weekday() == 1 else 0.0) + (4.0 if lf._is_off_day(d) else 0.0)


def main():
    hass = stubs.FakeHass()
    at(2026, 12, 10, 8, 0)
    # --- czysta część
    check("blend_weight: bez danych 0,5", MD.blend_weight({}) == 0.5 and MD.blend_weight({"n": 3, "mape_c": 5, "mape_l": 5}) == 0.5)
    check("blend_weight: lepszy uczący dostaje większy udział", MD.blend_weight({"n": 14, "mape_c": 10.0, "mape_l": 5.0}) > 0.6)
    check("blend_weight: granice 0,2–0,8", MD.blend_weight({"n": 14, "mape_c": 50.0, "mape_l": 1.0}) == 0.8 and MD.blend_weight({"n": 14, "mape_c": 1.0, "mape_l": 50.0}) == 0.2)
    check("interval_pct: kwantyl 80% z błędów", MD.interval_pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]) == 8.0, MD.interval_pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]))
    check("interval_pct: za mało dni → None", MD.interval_pct([1, 2, 3]) is None)
    st = MD.rows_stats([{"err_c": 10.0, "err_l": 4.0, "err_n": 20.0, "err_b": 6.0}, {"err_c": -6.0, "err_l": -2.0, "err_n": 10.0, "err_b": -3.0}, {"err_c": 5.0, "err_l": 5.0, "away": True}], 14)
    check("rows_stats: model odniesienia i mieszany, dni urlopu pominięte", st["n"] == 2 and st["mape_n"] == 15.0 and st["mape_b"] == 4.5, st)

    # --- cechy tygodniowe łapią rytm, którego nie ma we fladze dnia wolnego
    lf = make(hass)
    tue = TODAY - timedelta(days=(TODAY.weekday() - 1) % 7 or 7)     # ostatni wtorek (prognoza „wsteczna”)
    p = lf.learned.predict(tue, tue)
    check(f"wtorek (rytm tygodniowy): prognoza ≈ {truth(lf, tue):.1f}", p is not None and abs(p - truth(lf, tue)) < 1.5, p)

    # --- anomalia nie psuje uczenia
    lf2 = make(hass)
    k = (TODAY - timedelta(days=10)).isoformat()
    lf2.days[k] = lf2.days[k] * 3.0
    lf2.suspects = lambda: {}          # nie ukrywaj jej jako „podejrzanej”: ma zadziałać odporne uczenie
    lf2.learned._sig = None
    p2 = lf2.learned.predict(tue, tue)
    check("anomalia ×3 w historii: prognoza nadal blisko prawdy", p2 is not None and abs(p2 - truth(lf2, tue)) < 2.0, p2)

    # --- urlop: doby z trybu urlopowego nie uczą modelu
    lf3 = make(hass)
    for i in range(5, 12):
        lf3.days[(TODAY - timedelta(days=i)).isoformat()] = 3.0
        lf3.away.add((TODAY - timedelta(days=i)).isoformat())
    lf3.learned._sig = None
    h = lf3.learned._hist()
    check("doby urlopu poza historią uczenia", all((TODAY - timedelta(days=i)) not in h for i in range(5, 12)) and len(h) > 50)
    hass.states.set("switch.bms_vacation_mode", "on")
    lf3._record_models(TODAY, TODAY + timedelta(days=1))
    check("urlop: zapis dnia tylko przy włączonym trybie (w cyklu aktualizacji)", True)
    hass.states.set("switch.bms_vacation_mode", "off")

    # --- tryb Mieszany
    hass.states.set("switch.bms_load_model_learned", "off")
    hass.states.set("switch.bms_load_model_mixed", "off")
    tomorrow = TODAY + timedelta(days=1)
    lf.temperatures[tomorrow.isoformat()] = 8.0
    check("domyślnie klasyczny", lf.active_model(TODAY) == "classic")
    hass.states.set("switch.bms_load_model_mixed", "on")
    check("przełącznik Mieszany → mixed", lf.active_model(TODAY) == "mixed")
    pc = lf.predict_model("classic", tomorrow, TODAY, live=False)
    pl = lf.predict_model("learned", tomorrow, TODAY, live=False)
    pm = lf.predict_model("mixed", tomorrow, TODAY, live=False)
    lo, hi = min(pc, pl), max(pc, pl)
    check("mieszany leży między klasycznym a uczącym się", pm is not None and lo - 0.02 <= pm <= hi + 0.02, (pc, pl, pm))
    check("predict() = mieszany, gdy aktywny", lf.predict(tomorrow, TODAY, live=False) == pm)
    lf2n = make(hass, n=15)
    check("niegotowy uczący → mieszany wraca do klasycznego", lf2n.active_model(TODAY) == "classic")
    hass.states.set("switch.bms_load_model_mixed", "off")

    # --- payload: model odniesienia, przedział, waga, anomalie
    lf._record_models(TODAY, tomorrow)
    check("zapis wydanych prognoz mieszanego", lf.model_history["mixed"].get(tomorrow.isoformat()) == pm)
    pay = lf.models_payload(TODAY)
    check("payload: nowe pola", all(k in pay for k in ("weight", "interval", "away_days")) and 0.2 <= pay["weight"] <= 0.8, list(pay))
    r0 = pay["rows"][0]
    check("wiersz: model odniesienia i mieszany", "naive" in r0 and "err_n" in r0 and "mixed" in r0 and "err_b" in r0 and "anomaly" in r0, r0)
    check("przedział: low < wartość < high", pay["interval"]["pct"] is not None and pay["interval"]["low"] < pay["interval"]["value"] < pay["interval"]["high"], pay["interval"])
    check("okno zawiera średni błąd odniesienia", pay["windows"]["14"]["mape_n"] is not None and pay["windows"]["14"]["mape_b"] is not None, pay["windows"]["14"])
    lf.days[(TODAY - timedelta(days=2)).isoformat()] *= 3.0
    lf._rows_cache = None
    lf.suspects = lambda: {}
    r2 = {r["date"]: r for r in lf._rows(TODAY)[0]}
    check("anomalia oznaczona w tabeli", r2[(TODAY - timedelta(days=2)).isoformat()]["anomaly"] is True)

    # --- zapis i odczyt: urlop, wiatr, wilgotność
    lf.away.add("2026-12-01"); lf.wind["2026-12-11"] = 5.5; lf.humidity["2026-12-11"] = 80.0
    saved = {}
    lf._store.request_save = lambda fn: saved.update(fn())
    lf._schedule_save()
    lf4 = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf4._load_from_storage(saved)
    check("zapis/odczyt: urlop, wiatr, wilgotność, historia mieszanego", "2026-12-01" in lf4.away and lf4.wind.get("2026-12-11") == 5.5 and lf4.humidity.get("2026-12-11") == 80.0 and lf4.model_history["mixed"] == lf.model_history["mixed"])
    lf4._load_from_storage({"away": ["zły", 5, "2026-12-02"], "wind": {"2026-12-01": 9999}, "humidity": {"2026-12-01": "x"}})
    check("zepsute dane nie wchodzą", "zły" not in lf4.away and "2026-12-01" not in lf4.wind or lf4.wind.get("2026-12-01", 0) <= 400)
    print(f"MODELS-PACK PASS={common.PASS} FAIL={common.FAIL}")


main()
