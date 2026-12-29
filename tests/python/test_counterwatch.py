"""Strażnik liczników: licznik „dziś” stoi albo rozjeżdża się z energią policzoną z mocy → ostrzeżenie, bez poprawiania danych."""
import asyncio, sys, types
from datetime import datetime, timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import counterwatch as CW, issues

T0 = datetime(2026, 12, 23, 8, 0, tzinfo=TZ)


def run(hours=3.0, step=30, sign=1, start=T0, watch=None, stale=(), **series):
    """series: nazwa = (moc W, funkcja: godzina od startu -> stan licznika)."""
    w = watch or CW.CounterWatch()
    keys = {"pv": ("pv_power", "energy_pv_today"), "load": ("load_power", "energy_load_today"),
            "imp": ("grid_power", "energy_grid_import_today"), "exp": ("grid_power", "energy_grid_export_today"),
            "bch": ("battery_power", "energy_battery_charge_today"), "bdis": ("battery_power", "energy_battery_discharge_today")}
    for i in range(int(hours * 3600 / step) + 1):
        h = i * step / 3600
        data = {"stale_sources": list(stale)}
        for name, (power, counter) in series.items():
            pkey, ckey = keys[name]
            data[pkey] = power
            data[ckey] = counter(h)
        w.add(start + timedelta(seconds=i * step), data, sign)
    return w


def kinds(w):
    return sorted((p["key"], p["kind"]) for p in w.problems())


flat = lambda h: 5.0
pace = lambda kw, base=5.0: (lambda h: base + kw * h)

check("licznik stoi przy 2 kW przez 3 h", kinds(run(pv=(2000, flat))) == [("energy_pv_today", "stall")])
p = run(pv=(2000, flat)).problems()[0]
check("podaje obie wartości", abs(p["power_kwh"] - 6.0) < 0.2 and p["counter_kwh"] == 0.0 and p["label"] == "PV", p)
check("licznik w pełnych kWh nadąża", kinds(run(pv=(2000, lambda h: float(int(5.4 + 2 * h))))) == [])
# raport z 29.12: ładowanie 8 kW ruszyło 18 min temu, licznik w pełnych kWh jeszcze nie nadążył (2,5 kWh z mocy, 1,0 na liczniku)
def burst(kw, start_h, end_h, counter, hours=3.0, step=30, sign=1):
    w = CW.CounterWatch()
    for i in range(int(hours * 3600 / step) + 1):
        h = i * step / 3600
        on = start_h <= h <= end_h
        w.add(T0 + timedelta(seconds=i * step), {"battery_power": sign * kw * 1000 if on else 0, "energy_battery_charge_today": counter(h),
              "energy_battery_discharge_today": 0.0 if sign > 0 else counter(h)}, 1)
    return w


check("start ładowania przed chwilą: bez alarmu", kinds(burst(8.3, 2.7, 3.0, lambda h: 20.0 + (1.0 if h > 2.85 else 0.0))) == [])
check("rozładowanie 1,4 kW, licznik w pełnych kWh: bez alarmu",
      kinds(burst(1.4, 1.2, 3.0, lambda h: 4.0 + (1.0 if h > 2.0 else 0.0), sign=-1)) == [])
check("prawdziwa usterka: 8 kW przez godzinę, licznik +1 kWh → alarm",
      ("energy_battery_charge_today", "diff") in kinds(burst(8.0, 2.0, 3.0, lambda h: 20.0 + (1.0 if h > 2.2 else 0.0))))
check("mała energia: nie oceniamy", kinds(run(pv=(300, flat))) == [])
check("za krótko (30 min): nie oceniamy", kinds(run(hours=0.5, pv=(8000, flat))) == [])
check("zaniżony licznik", kinds(run(pv=(2500, pace(0.8)))) == [("energy_pv_today", "diff")])
check("drobny rozjazd (15%) bez alarmu", kinds(run(load=(3000, pace(2.55)))) == [])
check("PV: licznik wyższy niż z mocy (mikrofalowniki na GEN) bez alarmu", kinds(run(pv=(1500, pace(4.0)))) == [])
check("dom: licznik mocno wyższy niż z mocy", kinds(run(load=(1000, pace(3.0)))) == [("energy_load_today", "diff")])
check("sieć: licznik wyższy (fazy w przeciwne strony) bez alarmu", kinds(run(imp=(500, pace(3.0)))) == [])
check("pobór z sieci stoi", kinds(run(imp=(2000, flat))) == [("energy_grid_import_today", "stall")])
check("oddanie: liczy tylko moc ujemną", kinds(run(exp=(-2000, flat))) == [("energy_grid_export_today", "stall")] and kinds(run(exp=(2000, flat))) == [])
check("bateria: znak mocy z ustawienia falownika", kinds(run(sign=-1, bch=(-2000, flat))) == [("energy_battery_charge_today", "stall")]
      and kinds(run(sign=1, bch=(-2000, flat))) == [])
check("odwrócony znak mocy (rośnie licznik przeciwny): bez fałszywego alarmu", kinds(run(sign=1, bch=(-2000, pace(2.0)), bdis=(-2000, flat))) == [])
check("brak licznika w konfiguracji: cisza", kinds(run(pv=(2000, lambda h: None))) == [])
check("nieświeża moc (utrata źródła): cisza", kinds(run(pv=(2000, flat), stale=("pv_power",))) == [])

w = run(hours=1.6, pv=(2000, flat), start=datetime(2026, 12, 23, 22, 30, tzinfo=TZ))
check("północ: okno od nowa", kinds(w) == [], w.problems())
w = run(pv=(2000, flat))
w.add(T0 + timedelta(hours=4), {"pv_power": 2000, "energy_pv_today": 5.0}, 1)
check("przerwa w danych: okno od nowa", kinds(w) == [])
w = run(pv=(2000, flat))
w.add(T0 + timedelta(hours=3, seconds=30), {"pv_power": 2000, "energy_pv_today": 1.0}, 1)
check("licznik cofnięty (korekta): okno od nowa", kinds(w) == [])
w = run(pv=(2000, flat))
run(hours=3, start=T0 + timedelta(hours=3, seconds=30), watch=w, pv=(2000, pace(2.0, 5.0)))
check("licznik ruszył: ostrzeżenie znika", kinds(w) == [], w.problems())


async def main():
    hass, c, opt, rt = build()
    for i in range(361):
        now = at(2026, 12, 23, 8, 0, 0) + timedelta(seconds=30 * i)
        stubs_now(now)
        c.data = {"pv_power": 2000, "energy_pv_today": 5.0, "load_power": 500, "energy_load_today": 3.0 + 0.5 * i / 120, "stale_sources": []}
        await rt.counter_watch_tick(now)
    found = [x for x in issues.collect(rt, now) if x["id"].startswith("counter_")]
    check("trafia na listę „co dziś nie działa”", [x["id"] for x in found] == ["counter_energy_pv_today"] and "PV" in found[0]["title"] and found[0]["level"] == "warn", found)
    sent = [m for m in rt.state.get("inbox") or [] if m.get("kind") == "counter_fault"]
    check("jedno powiadomienie na licznik, w skrzynce", len(sent) == 1 and "PV" in sent[0]["title"] and "4,0 kWh" in sent[0]["message"] and "ostatnie 2 h" in sent[0]["message"], sent)
    check("dane nietknięte", c.data["energy_pv_today"] == 5.0)


def stubs_now(now):
    common.stubs.CLOCK["now"] = now


asyncio.run(main())
print("COUNTERWATCH", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
