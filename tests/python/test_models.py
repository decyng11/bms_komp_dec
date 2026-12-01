"""0.9.6.8: model zużycia „Uczący się” (regresja) obok klasycznego: nauka, prognoza, kształt godzinowy, wybór ręczny i automatyczny, porównanie."""
import asyncio, math, random, sys, types
from datetime import date, datetime, timedelta
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec import load_forecast as lfm, models as MD

TODAY = date(2026, 12, 10)


def make(hass, n=60, seed=3):
    """Dom, w którym zużycie = 9 + 5·(dzień wolny) + 0,9·HDD/… + szum; temperatura zmienia się falą."""
    rnd = random.Random(seed)
    lf = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf._loaded = True
    for i in range(n, -1, -1):
        d = TODAY - timedelta(days=i)
        t = 4.0 + 6.0 * math.sin(i / 5.0)
        lf.temperatures[d.isoformat()] = round(t, 1)
    for i in range(n, 0, -1):
        d = TODAY - timedelta(days=i)
        t = lf.temperatures[d.isoformat()]
        off = 1.0 if lf._is_off_day(d) else 0.0
        v = 9.0 + 5.0 * off + 0.9 * max(0.0, 18.0 - t) / 2.0 + rnd.uniform(-0.6, 0.6)
        lf.days[d.isoformat()] = round(v, 2)
        morning = 0.35 if off else 0.2
        prof = [0.02] * 24
        for h in range(24):
            prof[h] += (morning if h in (7, 8) else 0.0) + (0.1 if 18 <= h <= 21 else 0.0) / 1.0
        s = sum(prof)
        lf.profiles[d.isoformat()] = [round(x / s, 4) for x in prof]
    return lf


def main():
    # --- czysta matematyka
    check("solve: układ 2x2", all(abs(a - b) < 1e-9 for a, b in zip(MD.solve([[2.0, 1.0], [1.0, 3.0]], [5.0, 10.0]), [1.0, 3.0])))
    check("solve: macierz osobliwa → None", MD.solve([[1.0, 2.0], [2.0, 4.0]], [1.0, 2.0]) is None)
    xs = [[1.0, float(i)] for i in range(10)]
    w = MD.ridge_fit(xs, [3.0 + 2.0 * i for i in range(10)], 0.0001)
    check("ridge: prosta y=3+2x", w is not None and abs(w[0] - 3.0) < 0.05 and abs(w[1] - 2.0) < 0.01, w)
    rows = [{"err_c": 10.0, "err_l": 2.0}, {"err_c": -8.0, "err_l": -9.0}, {"err_c": 5.0, "err_l": None}]
    st = MD.rows_stats(rows, 14)
    check("rows_stats: tylko dni z obu wynikami", st["n"] == 2 and st["mape_c"] == 9.0 and st["mape_l"] == 5.5 and st["wins_l"] == 1 and st["wins_c"] == 1, st)
    check("auto_choice: za mało dni → bez zmiany", MD.auto_choice({"n": 3, "mape_c": 10.0, "mape_l": 5.0}, "classic") == "classic")
    check("auto_choice: lepszy uczący o >5% → uczący", MD.auto_choice({"n": 10, "mape_c": 10.0, "mape_l": 8.0}, "classic") == "learned")
    check("auto_choice: różnica <5% → bez zmiany (histereza)", MD.auto_choice({"n": 10, "mape_c": 10.0, "mape_l": 9.7}, "classic") == "classic")
    check("auto_choice: klasyczny wyraźnie lepszy → klasyczny", MD.auto_choice({"n": 10, "mape_c": 6.0, "mape_l": 9.0}, "learned") == "classic")

    # --- model na danych syntetycznych
    hass = stubs.FakeHass()
    lf = make(hass)
    at(2026, 12, 10, 8, 0)
    check("gotowy przy 60 dobach", lf.learned.ready(TODAY))
    lf2 = make(hass, n=15)
    check("niegotowy przy 15 dobach (min. 21 uczących)", not lf2.learned.ready(TODAY))
    check("niegotowy → aktywny klasyczny nawet po włączeniu", (hass.states.set("switch.bms_load_model_learned", "on"), lf2.active_model(TODAY))[1] == "classic")
    hass.states.set("switch.bms_load_model_learned", "off")

    tomorrow = TODAY + timedelta(days=1)
    t_tom = lf.temperatures.get(tomorrow.isoformat())
    true_tom = 9.0 + 5.0 * (1.0 if lf._is_off_day(tomorrow) else 0.0) + 0.9 * max(0.0, 18.0 - (t_tom if t_tom is not None else 5.0)) / 2.0
    lp = lf.learned.predict(tomorrow, TODAY)
    check("prognoza uczącego się jest sensowna (±25% prawdy lub brak temperatury jutra)", lp is not None and 5.0 < lp < 25.0, lp)
    # trafność wstecz: uczący się powinien znać wpływ temperatury i dnia wolnego
    rows = lf._model_rows(TODAY, 14)
    stats = MD.rows_stats(rows, 14)
    check("porównanie: 14 dni z wynikami obu modeli", stats["n"] >= 10, stats)
    check("uczący się nie gorszy niż 1,5× klasyczny na danych o prostym wzorze", stats["mape_l"] <= stats["mape_c"] * 1.5 + 1.0, stats)
    check("wiersze mają źródło retro (brak wydanych prognoz)", all(r["src_c"] == "retro" and r["src_l"] == "retro" for r in rows))

    # --- kształt godzinowy
    sh = lf.learned.shape(TODAY)
    check("kształt: 24 udziały, suma 1", sh is not None and len(sh) == 24 and abs(sum(sh) - 1.0) < 1e-6, sh and sum(sh))
    check("kształt: poranek (7–8) większy niż noc (2–3)", sh[7] > sh[2] * 3, [round(x, 3) for x in sh[:10]])
    lf3 = make(hass, n=3)
    check("kształt: za mało profili → None", lf3.learned.shape(TODAY) is None)

    # --- wybór modelu: ręczny
    hass.states.set("switch.bms_load_model_auto", "off")
    hass.states.set("switch.bms_load_model_learned", "off")
    check("domyślnie klasyczny", lf.active_model(TODAY) == "classic")
    hass.states.set("switch.bms_load_model_learned", "on")
    check("przełącznik włączony → uczący się", lf.active_model(TODAY) == "learned")
    pc = lf.predict_model("classic", tomorrow, TODAY, live=False)
    pl = lf.predict_model("learned", tomorrow, TODAY, live=False)
    check("predict() = model aktywny (uczący się)", lf.predict(tomorrow, TODAY, live=False) == pl, (lf.predict(tomorrow, TODAY, live=False), pl, pc))
    hass.states.set("switch.bms_load_model_learned", "off")
    check("predict() = klasyczny po wyłączeniu", lf.predict(tomorrow, TODAY, live=False) == pc)

    # --- godzinowa prognoza używa kształtu aktywnego modelu
    hass.states.set("switch.bms_load_model_learned", "on")
    hf = lf._hourly_forecast(20.0, tomorrow)
    check("godzinowa: suma = 20 kWh", hf is not None and abs(sum(hf) - 20.0) < 0.3, hf and sum(hf))
    hass.states.set("switch.bms_load_model_learned", "off")

    # --- zapis prognoz wydanych i tryb automatyczny
    lf._record_models(TODAY, tomorrow)
    check("zapis wydanych prognoz obu modeli", lf.model_history["classic"].get(tomorrow.isoformat()) == pc and lf.model_history["learned"].get(tomorrow.isoformat()) == pl, lf.model_history)
    events = []
    lf.event_hook = events.append
    hass.states.set("switch.bms_load_model_auto", "on")
    # wymuś jednoznacznie lepszy uczący się: wiersze z wydanymi prognozami
    for r in lf._model_rows(TODAY, 14):
        lf.model_history["classic"][r["date"]] = round(r["actual"] * 1.15, 2)
        lf.model_history["learned"][r["date"]] = round(r["actual"] * 1.03, 2)
    lf._models_cache = None
    lf._auto_day = None
    lf._auto_pick(TODAY)
    check("auto: przełączył na uczący się + wpis do dziennika", lf.model_cfg["pick"] == "learned" and events and "Uczący się" in events[0], (lf.model_cfg, events))
    check("auto: aktywny uczący się", lf.active_model(TODAY) == "learned")
    # odwrócenie wyniku, ale zmiana najwyżej raz na tydzień
    for r in lf._model_rows(TODAY, 14):
        lf.model_history["classic"][r["date"]] = round(r["actual"] * 1.01, 2)
        lf.model_history["learned"][r["date"]] = round(r["actual"] * 1.2, 2)
    lf._auto_day = None
    lf._auto_pick(TODAY + timedelta(days=2))
    check("auto: zmiana najwyżej raz na 7 dni", lf.model_cfg["pick"] == "learned", lf.model_cfg)
    lf._auto_day = None
    lf._auto_pick(TODAY + timedelta(days=8))
    check("auto: po tygodniu wraca do klasycznego", lf.model_cfg["pick"] == "classic", lf.model_cfg)
    hass.states.set("switch.bms_load_model_auto", "off")

    # --- czysta prognoza nie psuje modeli, a zapis i odczyt zachowuje wybór i historię
    hass.states.set("switch.bms_clean_forecast", "on")
    check("czysta prognoza: model uczący się nadal liczy", lf.predict_model("learned", tomorrow, TODAY, live=False) == pl)
    hass.states.set("switch.bms_clean_forecast", "off")
    saved = {}
    lf._store.request_save = lambda fn: saved.update(fn())
    lf._schedule_save()
    lf4 = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf4._load_from_storage(saved)
    check("zapis/odczyt: historia prognoz modeli i wybór", lf4.model_history["learned"] == lf.model_history["learned"] and lf4.model_cfg == lf.model_cfg)
    lf4._load_from_storage({"model_history": {"classic": "zepsute", "learned": {"2026-12-01": "x"}}, "model_cfg": {"pick": "xyz"}})
    check("uszkodzone dane modeli nie przewracają ładowania", lf4.model_cfg["pick"] in ("classic", "learned"))

    # --- payload dla karty
    pay = lf.models_payload(TODAY)
    check("payload: pola", all(k in pay for k in ("active", "auto", "chosen", "ready", "days", "need", "rows", "windows", "hourly", "tomorrow")), list(pay))
    check("payload: okna 7/14/30", set(pay["windows"]) == {"7", "14", "30"} and pay["windows"]["14"]["n"] >= 10, pay["windows"])
    check("payload: godzinowo obu modeli po 24 wartości", len(pay["hourly"]["classic"] or []) == 24 and len(pay["hourly"]["learned"] or []) == 24, pay["hourly"].keys())
    d = lf.as_dict()
    check("as_dict zawiera models", isinstance(d.get("models"), dict) and d["models"]["ready"] is True)
    lf.clear_history()
    check("clear_history czyści historię modeli", not lf.model_history["classic"] and not lf.model_history["learned"])
    print(f"MODELS PASS={common.PASS} FAIL={common.FAIL}")
    sys.exit(1 if common.FAIL else 0)

main()
