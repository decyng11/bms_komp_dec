"""Narzędzie tools/backtest_forecasts.py: wczytuje pliki .storage, liczy backtest zużycia i PV na sztucznych danych."""
import sys, json, math, random, tempfile, importlib.util, pathlib
from datetime import date, timedelta
from common import *   # noqa
import common

spec = importlib.util.spec_from_file_location("bt", pathlib.Path(REPO) / "tools" / "backtest_forecasts.py")
bt = importlib.util.module_from_spec(spec); spec.loader.exec_module(bt)

from bt_samples import synth_load, synth_pv

def main():
    data = synth_load()
    r = bt.run_load_backtest(data, days=12, tune=False, models=("classic",))
    check("zużycie: ocenione 12 dni", r.get("n_days") == 12, r)
    ov = r["overall"]
    check("zużycie: model klasyczny i punkty odniesienia są w wyniku", "Klasyczny" in ov and "tydzień temu" in ov and "wczoraj (pełna doba)" in ov, list(ov))
    check("zużycie: MAE klasycznego rozsądny (<2 kWh) i skończony", 0 < ov["Klasyczny"]["mae"] < 2.0, ov["Klasyczny"])
    check("zużycie: klasyczny lepszy niż „wczoraj” na danych z tygodniowością", ov["Klasyczny"]["mae"] < ov["wczoraj (pełna doba)"]["mae"], ov)
    check("zużycie: rozkład godzinowy policzony", "Klasyczny" in r["shape_misplaced_pct"], r["shape_misplaced_pct"])
    check("zużycie: raport tekstowy zawiera tabelę", "Klasyczny" in bt.report_load(r) and "MAE kWh" in bt.report_load(r))
    lf_a = bt._make_lf(data, date(2026, 11, 10), date(2026, 11, 11), False)
    lf_b = bt._make_lf(dict(data, days=dict(data["days"], **{"2026-11-11": 99.0, "2026-11-12": 99.0})), date(2026, 11, 10), date(2026, 11, 11), False)
    check("brak przecieku: dni od „wydania” wzwyż nie wchodzą do historii", lf_a.predict_model("classic", date(2026, 11, 11), date(2026, 11, 10), live=False)
          == lf_b.predict_model("classic", date(2026, 11, 11), date(2026, 11, 10), live=False))
    check("za mało danych → komunikat, nie wyjątek", "error" in bt.run_load_backtest({"days": {"2026-11-01": 5.0}}))
    # PV
    p = bt.run_pv_backtest(synth_pv(), days=25)
    check("PV: horyzonty 0–6 ocenione", sorted(p["by_horizon"]) == list(range(7)), sorted(p["by_horizon"]))
    h0 = p["by_horizon"][0]
    check("PV: warianty w tabeli (surowa, EMS, dzisiejszy kod, okna)", all(k in h0 for k in ("surowa prognoza", "to, co EMS pokazał (po korekcie)", "korekta dzisiejszym kodem", "korekta: mediana z 14 dni")), list(h0))
    check("PV: źródła osobno i średnia", "źródło: a" in p["sources"] and "średnia źródeł" in p["sources"], list(p["sources"]))
    check("PV: raport tekstowy", "Dziś (prognoza z rana)" in bt.report_pv(p))
    lim = synth_pv(); [rec.update(pv_lim=0.9) for rec in lim["fc"].values()]
    check("PV: dni z ucięciem produkcji pomijane", bt.run_pv_backtest(lim, days=25)["n_days"] == 0)
    check("PV: za mało danych → komunikat", "error" in bt.run_pv_backtest({"fc": {}}))
    # CLI na plikach z kopertą HA
    with tempfile.TemporaryDirectory() as td:
        a = pathlib.Path(td) / "load"; b = pathlib.Path(td) / "ins"; o = pathlib.Path(td) / "o.json"
        a.write_text(json.dumps({"version": 1, "key": "bms_komp_dec_load_history", "data": data}))
        b.write_text(json.dumps({"version": 1, "key": "bms_komp_dec_insights", "data": synth_pv()}))
        rc = bt.main(["--load", str(a), "--insights", str(b), "--days", "6", "--no-tune", "--models", "classic", "--json", str(o)])
        check("CLI: kod 0 i plik JSON", rc == 0 and "load" in json.loads(o.read_text()) and "pv" in json.loads(o.read_text()))
        check("CLI: brak pliku → kod 2", bt.main(["--load", str(pathlib.Path(td) / "nie_ma")]) == 2)
    print(f"BACKTEST PASS={common.PASS} FAIL={common.FAIL}")
    sys.exit(1 if common.FAIL else 0)

main()
