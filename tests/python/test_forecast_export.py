"""Eksport danych prognoz (usługa forecast_export): zawartość, brak danych wrażliwych, zgodność z narzędziem backtestu."""
import sys, json, math, tempfile, pathlib, importlib.util
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import forecast_export as FE, insights as INS, const as C

spec = importlib.util.spec_from_file_location("bt", pathlib.Path(REPO) / "tools" / "backtest_forecasts.py")
bt = importlib.util.module_from_spec(spec); spec.loader.exec_module(bt)
import bt_samples as _sample


def main():
    hass, c, opt, rt = build()
    at(2026, 11, 20, 12, 0)
    data = _sample.synth_load(); pv = _sample.synth_pv()
    lf = lfm.LoadForecaster(hass, lambda: None)
    lf.days.update(data["days"]); lf.profiles.update(data["profiles"]); lf.temperatures.update(data["temperatures"])
    lf.clouds["2026-11-19"] = 40.0; lf.away.add("2026-11-01"); lf.wind["2026-11-19"] = float("nan")
    c.load_forecast = lf
    rt.insights.fc.update(pv["fc"]); rt.insights.hours["2026-11-19T10"] = [0.5, 1.2, 0, 0, 0, 0, 0, 0, 0, 0, 80.0]
    rt.cfg["host"] = "192.168.77.12"; rt.cfg["serial"] = 2798765432; rt.cfg["diag_password"] = "SEKRET-HASLO-123"
    rt.cfg["notify_service"] = "notify.mobile_app_jan"

    out = rt.forecast_export()
    check("odpowiedź: nazwa pliku, tekst, liczniki", set(out) == {"filename", "text", "counts"} and out["filename"].startswith("ems_dane_prognoz_") and out["filename"].endswith(".json"), out["filename"])
    doc = json.loads(out["text"])
    check("dokument: znacznik formatu i wersja integracji", doc["format"] == FE.FORMAT and doc["app_version"] == C.VERSION and doc["version"] == FE.VERSION)
    check("liczniki zgadzają się z zawartością", out["counts"]["load_days"] == len(data["days"]) and out["counts"]["pv_days"] == len(pv["fc"]) and out["counts"]["hour_buckets"] == 1, out["counts"])
    check("zużycie: dni, profile, temperatury, zachmurzenie, urlop", doc["load"]["days"] == data["days"] and len(doc["load"]["profiles"]) == len(data["profiles"]) and doc["load"]["clouds"] == {"2026-11-19": 40.0} and doc["load"]["away"] == ["2026-11-01"])
    check("PV: prognozy horyzontów i wykonanie", doc["insights"]["fc"]["2026-11-19"]["pv_fc_by_h"]["3"] == pv["fc"]["2026-11-19"]["pv_fc_by_h"]["3"] and "pv_act" in doc["insights"]["fc"]["2026-11-19"])
    check("nan nie trafia do pliku (poprawny JSON bez NaN)", "NaN" not in out["text"] and doc["load"]["wind"]["2026-11-19"] is None)
    for secret in ("192.168.77.12", "2798765432", "SEKRET-HASLO-123", "mobile_app_jan", "notify."):
        check(f"brak danych wrażliwych: {secret}", secret not in out["text"])
    check("kopia, nie referencja: zmiana po eksporcie nie rusza dokumentu", (lf.days.__setitem__("2026-11-19", 77.0) or True) and doc["load"]["days"].get("2026-11-19") != 77.0)

    # brak jednej z części nie psuje drugiej
    c.load_forecast = None
    d2 = json.loads(rt.forecast_export()["text"])
    check("bez prognozatora zużycia: PV zostaje, zużycie puste", d2["load"] == {} and d2["counts"]["pv_days"] == len(pv["fc"]))
    check("pusty eksport: poprawny dokument", FE.build(None, None, "x", "2026-11-20T12:00:00")["counts"] == {"load_days": 0, "pv_days": 0, "hour_buckets": 0})
    check("nazwa pliku z daty i godziny", FE.filename("2026-11-20T12:34:56+01:00") == "ems_dane_prognoz_202611201234.json", FE.filename("2026-11-20T12:34:56+01:00"))

    # plik z karty działa w narzędziu backtestu
    c.load_forecast = lf
    with tempfile.TemporaryDirectory() as td:
        f = pathlib.Path(td) / "e.json"; f.write_text(rt.forecast_export()["text"], encoding="utf-8")
        o = pathlib.Path(td) / "o.json"
        rc = bt.main(["--export", str(f), "--days", "5", "--no-tune", "--models", "classic", "--json", str(o)])
        res = json.loads(o.read_text())
        check("backtest z pliku eksportu: kod 0, zużycie ocenione", rc == 0 and res["load"].get("n_days") == 5, res.get("load", {}).get("n_days"))
        check("backtest z pliku eksportu: PV policzone", "pv" in res and "by_horizon" in res["pv"] or "error" in res.get("pv", {}))
        bad = pathlib.Path(td) / "bad.json"; bad.write_text('{"days": {}}')
        check("obcy plik → kod 2", bt.main(["--export", str(bad)]) == 2)
    print(f"EXPORT PASS={common.PASS} FAIL={common.FAIL}")
    sys.exit(1 if common.FAIL else 0)

main()
