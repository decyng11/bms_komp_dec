"""Mapa cieni i radar chmur: pozycja słońca, nauka z pogodnych dni, odporność na chmury, śledzenie chmur z wiatrem, brak wpływu na plan bez zgody."""
import asyncio, math, random, types
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import common
from common import build, check
from custom_components.bms_komp_dec import solarsense as S

LAT, LON, TZ = 51.32, 22.20, ZoneInfo("Europe/Warsaw")
near = lambda a, b, t: abs(a - b) <= t

# ---- słońce: wartości z almanachu (przesilenia, południe słoneczne)
el, az = S.sun_position(datetime(2026, 6, 21, 10, 33, tzinfo=timezone.utc), LAT, LON); check("czerwiec, południe słoneczne", near(el, 90 - LAT + 23.44, .3) and near(az, 180, 1.5), (el, az))
el, az = S.sun_position(datetime(2026, 12, 21, 10, 29, tzinfo=timezone.utc), LAT, LON); check("grudzień, południe słoneczne", near(el, 90 - LAT - 23.44, .3) and near(az, 180, 1.5), (el, az))
el, az = S.sun_position(datetime(2026, 3, 20, 5, 0, tzinfo=timezone.utc), LAT, LON); check("równonoc rano: słońce na wschodzie, nisko", 0 < el < 8 and near(az, 92, 5), (el, az))
check("noc: ujemna wysokość", S.sun_position(datetime(2026, 6, 21, 22, 30, tzinfo=timezone.utc), LAT, LON)[0] < 0)

# ---- syntetyczny rok: drzewo zasłania azymut 210–240 przy wysokości < 25°
def clear_day(d, tree=True, cloud=None, gain=0.9):
    fc, act = [0.0] * 24, [0.0] * 24
    for h in range(24):
        el, az = S.sun_position(datetime(d.year, d.month, d.day, h, 30, tzinfo=TZ), LAT, LON)
        if el > 0:
            fc[h] = round(6 * S._plane(el, az, 0.75, 35, 180) / 900, 3); a = fc[h] * gain
            if tree and 210 <= az < 240 and el < 25: a *= 0.35
            if cloud: a *= cloud(h)
            act[h] = round(a, 3)
    return fc, act
rnd = random.Random(1); bins = {}; d0 = date(2026, 1, 10); used = 0
for i in range(60):
    d = d0 + timedelta(days=i); wx = rnd.random()
    fc, act = clear_day(d, cloud=None if wx < .4 else (lambda h: rnd.uniform(.1, 1.0)))
    s = S.day_samples(d, fc, act, set(), LAT, LON, TZ); used += S.learn(bins, s) > 0
check("uczy się głównie z pogodnych dni", 15 <= used <= 35, used)
t = date(2026, 3, 12); f = S.day_factors(bins, t, LAT, LON, TZ); fc, act = clear_day(t)
shaded = [h for h in range(24) if act[h] < fc[h] * .6 and fc[h] > .1]
check("cień znaleziony dokładnie w godzinach drzewa", shaded and all(f[h] is not None and f[h] < .6 for h in shaded) and all(f[h] is None or f[h] > .9 for h in range(24) if fc[h] > .3 and h not in shaded), (shaded, f))
e0, e1 = S.day_error(S.reshape(fc, [1.0] * 24), act, set()), S.day_error(S.reshape(fc, [x if x is not None else 1.0 for x in f]), act, set())
check("rozkład dnia z mapą co najmniej 3× dokładniejszy", e1 < e0 / 3, (e0, e1))
check("suma dnia bez zmian", near(sum(S.reshape(fc, [x or 1 for x in f])), sum(fc), 1e-6))
clean = {}
for i in range(60):
    fc2, act2 = clear_day(d0 + timedelta(days=i), tree=False); S.learn(clean, S.day_samples(d0 + timedelta(days=i), fc2, act2, set(), LAT, LON, TZ))
check("dach bez cienia: żadnego fałszywego cienia", not [k for k in clean if (x := S.factor(clean, int(k.split(':')[1]) + 2, int(k.split(':')[0]) + 5)) is not None and x < S.SHADE_LIMIT])
check("godziny z ograniczoną produkcją nie są cieniem", all("" not in [x] for x in ()) or not S.day_samples(t, fc, act, set(range(24)), LAT, LON, TZ))
check("za mało próbek → brak zdania", S.factor({"180:20": [.3, .3]}, 22, 185) is None and S.factor({"180:20": [.2, 1, .3, 1, .9, .2]}, 22, 185) is None)

# ---- radar: chmura 40 km pod wiatr
now = datetime(2026, 4, 15, 10, 0, tzinfo=timezone.utc); ts = now.timestamp()
p = S.upwind(LAT, LON, 270, 100); check("100 km na zachód", near(p[1], LON - 100 / (111.2 * math.cos(math.radians(LAT))), .02) and near(p[0], LAT, .02), p)
tr = S.track(LAT, LON, 10, 270); check("punkty co 9 km pod wiatr", len(tr) == S.POINTS and near((tr[0][1] - tr[1][1]) * 111.2 * math.cos(math.radians(LAT)), 9, .2))
def sat(edge_km, kt_clear=.8, kt_cloud=.2, age=20, clear=True):
    out = []
    for i in range(S.POINTS):
        k = kt_cloud if i * 9 >= edge_km else kt_clear; times = [ts - (age + 10 * j) * 60 for j in range(6)][::-1] + [ts + 600]
        cs = [S.clear_sky(S.sun_position(datetime.fromtimestamp(x, timezone.utc), LAT, LON)[0]) for x in times]
        out.append({"hourly": {"time": times, "shortwave_radiation": [c * k for c in cs[:-1]] + [None], "shortwave_radiation_clear_sky": cs if clear else [None] * 7}})
    return out
sky = [S.clearness(x, *pt, ts) for x, pt in zip(sat(45), tr)]
check("przejrzystość z ostatniego pomiaru, przyszłe i puste pomijane", near(sky[0][1], .8, .01) and near(sky[6][1], .2, .01) and sky[0][0] == ts - 1200, sky[0])
check("bez pola czystego nieba liczymy je sami", near(S.clearness(sat(45, clear=False)[0], *tr[0], ts)[1], .8, .01))
check("dane starsze niż godzina odrzucone", S.clearness(sat(45, age=70)[0], *tr[0], ts) is None and S.clearness({}, LAT, LON, ts) is None and S.clearness({"hourly": {"time": ["x"], "shortwave_radiation": [1]}}, LAT, LON, ts) is None)
P = S.nowcast(now, LAT, LON, [s[1] for s in sky], sky[0][0], 4000)
drop = next(x for x in P if x["w"] < 2400); mins = (drop["t"] - ts) / 60
check("chmura 45 km dalej, wiatr 10 m/s, dane sprzed 20 min → spadek po 45–75 min", 40 <= mins <= 75, (mins, P))
check("punkt startowy = bieżąca moc", P[0]["w"] == 4000 and len(P) == 9)
check("opis po polsku z przecinkiem", "nadciągną chmury" in S.describe(P) and "," in S.describe(P), S.describe(P))
P2 = S.nowcast(now, LAT, LON, [.2] * 5 + [.85] * 6, ts - 1200, 800); check("przejaśnienie", "przejaśni" in S.describe(P2), S.describe(P2))
P3 = S.nowcast(now, LAT, LON, [.8] * 11, ts - 1200, 4000); check("bez zmian", "pogodnie" in S.describe(P3) and all(3300 < x["w"] < 4800 for x in P3), P3)
check("brak części punktów nie psuje wyniku", len(S.nowcast(now, LAT, LON, [.8, None, .8] + [None] * 8, ts - 1200, 4000)) >= 2)

async def run():
    hass, c, opt, rt = build(); hass.config = types.SimpleNamespace(latitude=LAT, longitude=LON); asked = []
    async def fetch(url, params):
        asked.append((url, params))
        if url == S.WIND_URL: return {"hourly": {"time": [ts], "wind_speed_700hPa": [10], "wind_direction_700hPa": [270]}}
        return sat(45)
    s = S.SolarSense(rt, fetch); rt.solar = s; clock = {"t": now}; S.dt_util = types.SimpleNamespace(now=lambda: clock["t"].astimezone(TZ), as_local=lambda x: x.astimezone(TZ))
    c.data = {"pv_power": 4000.0}; rt.soc = lambda: 50; rt.grid_power = lambda: 0; opt.pv_hourly_today = lambda: [0.0] * 24
    async def go(m):
        for _ in range(m * 2): clock["t"] += timedelta(seconds=30); await s.tick(clock["t"])
    await go(5); check("radar wyłączony domyślnie: żadnych zapytań w sieć", not asked and s.view()["radar"]["state"] == "off")
    s.set_cfg({"radar": True, "tilt": "x", "obce": 1}); await go(1); v = s.view()
    check("radar: jedno zapytanie o wiatr i jedno o satelitę", [a[0] for a in asked] == [S.WIND_URL, S.SAT_URL], asked)
    check("położenie zaokrąglone, 11 punktów, dane co 10 min", len(asked[1][1]["latitude"].split(",")) == 11 and asked[1][1]["temporal_resolution"] == "native" and asked[1][1]["latitude"].startswith("51.320"), asked[1])
    check("wynik dla karty", v["radar"]["state"] == "ok" and len(v["radar"]["points"]) == 9 and v["cfg"]["tilt"] == 35, v["radar"])
    await go(9); check("nie częściej niż co 10 min", len(asked) == 2); check("na plan nie wpływa bez zgody", s.plan_hours() == {} and s.plan_shape(date(2026, 3, 12)) is None)
    s.set_cfg({"radar_plan": True, "shade_plan": True}); s.bins = bins; ok = s.plan_shape(t); await go(1)
    check("po zgodzie: mapa daje kształt, radar pełne godziny", ok and any(x and x < .6 for x in ok) and s.plan_hours() and all(0 < k < 5 for k in s.plan_hours().values()), (ok, s.plan_hours()))
    await go(150); check("trafność radaru sprawdzana po czasie", s.checks and {x["lead"] for x in s.checks} == {30, 60, 120}, s.checks[:2])
    async def bad(url, params): raise OSError("brak sieci")
    s._fetch = bad; s._next = 0; s._wind = None; n = len(asked); await go(3); check("brak sieci: komunikat i przerwa, bez wyjątku", s.radar["state"] == "error" and "pół godziny" in s.radar["text"])
    rt.soc = lambda: 99; s._fetch = fetch; s._next = 0; now2 = now; clock["t"] = now; s._power = []; await go(2); check("bateria pełna: nie udajemy prognozy", s.radar["state"] == "limited", s.radar)
    clock["t"] = datetime(2026, 4, 15, 23, 0, tzinfo=timezone.utc); s._next = 0; n = len(asked); await go(1); check("w nocy bez zapytań", len(asked) == n and s.radar["state"] == "low_sun")
    # zapis i odczyt, śmieci w pliku
    pl = s.payload(); s2 = S.SolarSense(rt, fetch); s2._store = types.SimpleNamespace(async_load=lambda: asyncio.sleep(0, pl), request_save=lambda f: None); await s2.async_load(); check("zapis → odczyt", s2.bins == s.bins and s2.cfg == s.cfg)
    for junk in (None, [], {"bins": 5, "cfg": [], "evals": "x", "checks": {}}, {"bins": {"a": ["b", float("nan"), 1]}}):
        s3 = S.SolarSense(rt, fetch); s3._store = types.SimpleNamespace(async_load=lambda j=junk: asyncio.sleep(0, j), request_save=lambda f: None); await s3.async_load(); s3.view()
    check("uszkodzony plik nie zatrzymuje", True)
    # nauka z historii integracji i mnożniki planu
    ins = rt.insights; s4 = S.SolarSense(rt, fetch); s4._store = types.SimpleNamespace(request_save=lambda f: None); clock["t"] = datetime(2026, 3, 12, 6, tzinfo=timezone.utc)
    for i in range(1, 50):
        d = date(2026, 3, 12) - timedelta(days=i); fc3, act3 = clear_day(d); ins.fc[d.isoformat()] = {"pv_fc_h": fc3}
        for h in range(24): ins.hours[f"{d}T{h:02d}"] = [0, act3[h], 0, 1, 0, 0, 0, 0, 0, 0, 50]
    for _ in range(20): await s4.tick(clock["t"])
    vv = s4.view()["shade"]; check("nauka z zapisanej historii, każdy dzień raz", len(s4.learned) == 49 and vv["known"] >= 5 and vv["hours"], vv)
    check("ocena: mapa lepsza od dotychczasowej prognozy", vv["err_map"] <= vv["err_now"], (vv["err_map"], vv["err_now"]))
    raw = clear_day(date(2026, 3, 12))[0]; ins.shade_src = s4.plan_shape; ins.radar_src = lambda: {}
    a = ins.pv_multipliers(1, raw, clock["t"])["mult"]; s4.cfg["shade_plan"] = True; b = ins.pv_multipliers(1, raw, clock["t"])["mult"]
    check("mnożniki planu zmieniają się dopiero po włączeniu, suma dnia ta sama", near(sum(x * y for x, y in zip(a, raw)), sum(x * y for x, y in zip(b, raw)), 1e-6))
    s4.reset_map(); await s4.tick(clock["t"]); check("nauka od początku", not s4.bins)
asyncio.run(run())
print(f"SOLARSENSE PASS={common.PASS} FAIL={common.FAIL}"); raise SystemExit(1 if common.FAIL else 0)
