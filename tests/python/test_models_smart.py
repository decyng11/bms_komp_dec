"""0.9.6.9: model „Uczący się” — zachmurzenie, wagi czasowe, kształt godzinowy zależny od pory roku, zapis zachmurzenia."""
import math, random, sys
from datetime import date, timedelta
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import load_forecast as lfm, models as MD

TODAY = date(2026, 12, 10)


def make(hass, cloud_days=60, k=0.06, n=60):
    """Zużycie = 8 + k·zachmurzenie% (+ 4 w dzień wolny); temperatura stała, więc o wyniku decyduje zachmurzenie."""
    rnd = random.Random(7)
    lf = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf._loaded = True
    for i in range(n, -1, -1):
        d = TODAY - timedelta(days=i)
        lf.temperatures[d.isoformat()] = 8.0
        if i < cloud_days:
            lf.clouds[d.isoformat()] = float(rnd.choice([0, 20, 50, 80, 100]))
    for i in range(n, 0, -1):
        d = TODAY - timedelta(days=i)
        c = lf.clouds.get(d.isoformat(), 50.0)
        lf.days[d.isoformat()] = round(8.0 + k * c + (4.0 if lf._is_off_day(d) else 0.0) + 1.0 * max(0.0, 18.0 - 8.0) / 10.0 * 0, 2)
        lf.profiles[d.isoformat()] = [round(1 / 24, 4)] * 24
    return lf


def main():
    hass = stubs.FakeHass()
    at(2026, 12, 10, 8, 0)
    # --- ważona regresja: nowsze punkty mają większy wpływ
    xs = [[1.0, 0.0]] * 10 + [[1.0, 0.0]] * 10
    ys = [10.0] * 10 + [20.0] * 10
    w_flat = MD.ridge_fit(xs, ys, 0.1)
    w_rec = MD.ridge_fit(xs, ys, 0.1, [0.1] * 10 + [1.0] * 10)
    check("ridge ważony: świeże punkty przeważają", abs(w_flat[0] - 15.0) < 0.01 and w_rec[0] > 18.0, (w_flat, w_rec))

    # --- zachmurzenie wchodzi do modelu tylko przy dość długiej historii
    lf = make(hass)
    f = lf.learned.fit(TODAY - timedelta(days=1))
    check("zachmurzenie: model gotowy i używa cechy", f is not None and f[3][2] is True, f and f[3])
    lf_no = make(hass, cloud_days=0)
    fn = lf_no.learned.fit(TODAY - timedelta(days=1))
    check("brak zachmurzenia: cecha wyłączona", fn is not None and fn[3][2] is False, fn and fn[3])
    tomorrow = TODAY + timedelta(days=1)
    for cl in (0.0, 100.0):
        lf.clouds[tomorrow.isoformat()] = cl
        lf.temperatures[tomorrow.isoformat()] = 8.0
        lf.learned._sig = None
        p = lf.learned.predict(tomorrow, TODAY)
        want = 8.0 + 0.06 * cl + (4.0 if lf._is_off_day(tomorrow) else 0.0)
        check(f"zachmurzenie {int(cl)}%: prognoza blisko prawdy ({want:.1f})", p is not None and abs(p - want) < 1.3, (p, want))
    MD.MIN_CLOUD_DAYS = 9999
    lf.learned._sig = None
    f_off = lf.learned.fit(TODAY - timedelta(days=1))
    MD.MIN_CLOUD_DAYS = 14
    lf.learned._sig = None
    f = lf.learned.fit(TODAY - timedelta(days=1))
    check("zachmurzenie poprawia dopasowanie (błąd uczący mniejszy niż bez)", f[2] < f_off[2] * 0.6, (f[2], f_off[2]))

    # --- kształt: cechy zimno × dzień wolny nie psują sumy
    lf.profiles = {k: v for k, v in lf.profiles.items()}
    sh = lf.learned.shape(tomorrow)
    check("kształt: suma 1", sh is not None and abs(sum(sh) - 1.0) < 1e-6, sh and sum(sh))

    # --- zapis i odczyt zachmurzenia
    saved = {}
    lf._store.request_save = lambda fn_: saved.update(fn_())
    lf._schedule_save()
    lf2 = lfm.LoadForecaster(hass, lambda: "sensor.x")
    lf2._load_from_storage(saved)
    check("zachmurzenie zapisane i wczytane", lf2.clouds == lf.clouds and len(lf2.clouds) > 30)
    lf2._load_from_storage({"clouds": {"2026-12-01": 250, "zły": 3, "2026-12-02": "x"}})
    check("zepsute zachmurzenie nie wchodzi", all(0 <= v <= 100 for v in lf2.clouds.values()))
    print(f"MODELS-SMART PASS={common.PASS} FAIL={common.FAIL}")


import common
main()
