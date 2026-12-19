"""Ochrona liczników „dziś” przed zerowaniem w ciągu doby (zerwane połączenie z falownikiem)."""
import sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec.daycounters import CounterGuard

T0 = datetime(2026, 12, 19, 6, 0, tzinfo=timezone(timedelta(hours=1)))
mins = lambda m: T0 + timedelta(minutes=m)
K = "energy_pv_today"

g = CounterGuard()
seq = [(0, 0.0), (60, 2.0), (120, 5.0), (180, 8.0)]
out = [g.update(K, v, mins(m)) for m, v in seq]
check("zwykły przebieg: bez korekty", out == [0.0, 2.0, 5.0, 8.0] and not g.events, out)
# reset źródła w południe: 8,0 → 0,0 → rośnie
r = [g.update(K, v, mins(m)) for m, v in ((190, 0.0), (250, 0.4), (310, 1.3))]
check("reset w ciągu dnia: dolicza 8,0 i rośnie dalej (8,0 / 8,4 / 9,3)", r == [8.0, 8.4, 9.3], r)
check("reset: wpis w logu", len(g.drain_events()) == 1 and not g.events)
# drugi reset
r = g.update(K, 0.1, mins(330)), g.update(K, 0.6, mins(360))
check("drugi reset: sumuje oba (9,3 + 0,1 → 9,4; potem 9,9)", r == (9.4, 9.9), r)
# niedostępne źródło
check("brak odczytu → None, stan zachowany", g.update(K, None, mins(370)) is None and g.update(K, 1.0, mins(380)) == 10.3, g.state[K])

# chwilowy błąd: 8,0 → 0,0 na 2 minuty → 8,1
g = CounterGuard()
for m, v in ((0, 7.9), (10, 8.0)): g.update(K, v, mins(m))
a = g.update(K, 0.0, mins(11)); b = g.update(K, 8.1, mins(13))
check("chwilowy zero: najpierw korekta, po powrocie odczytu znika (8,0 → 8,1)", a == 8.0 and b == 8.1, (a, b))
check("chwilowy zero: wpis o cofnięciu korekty", sum("chwilowy błąd" in e for e in g.events) == 1, g.events)
# prawdziwy reset, a po godzinach liczenie od zera NIE może wrócić do pre_raw i skasować korekty
g = CounterGuard()
for m, v in ((0, 7.9), (10, 8.0), (11, 0.0), (240, 8.2)): last = g.update(K, v, mins(m))
check("po 4 h licznik od zera dojechał do 8,2 → to 16,2, nie 8,2", abs(last - 16.2) < 1e-9, last)
# zbyt szybki powrót po dłuższym czasie = błąd odczytu (30 min, +20 kWh/h)
g = CounterGuard(); g.update(K, 3.0, mins(0)); g.update(K, 0.0, mins(1)); x = g.update(K, 14.0, mins(41))
check("powrót szybszy niż 20 kW po 40 min → błąd odczytu, korekta cofnięta", x == 14.0, x)
# drobne wahania nie są resetem
g = CounterGuard(); a = [g.update(K, v, mins(i)) for i, v in enumerate((5.0, 4.9, 5.0, 4.8))]
check("wahanie o 0,1–0,2 kWh to nie reset", a == [5.0, 4.9, 5.0, 4.8] and not g.events, a)

# północ: wczorajszy stan do 00:20, potem licznik zerowany przez falownik — to nie reset w ciągu doby
g = CounterGuard(); d1 = datetime(2026, 12, 19, 23, 50, tzinfo=T0.tzinfo)
g.update(K, 11.8, d1)
m1 = g.update(K, 11.8, d1 + timedelta(minutes=15))       # 00:05, nowa doba, licznik jeszcze wczorajszy
m2 = g.update(K, 11.8, d1 + timedelta(minutes=25))
m3 = g.update(K, 0.0, d1 + timedelta(minutes=35))        # 00:25: falownik zerował
m4 = g.update(K, 0.2, d1 + timedelta(minutes=95))
check("północ: opóźnione zerowanie falownika nie jest resetem", (m1, m2, m3, m4) == (11.8, 11.8, 0.0, 0.2) and not g.events and g.state[K]["base"] == 0.0, (m1, m2, m3, m4, g.state[K]))
# nowa doba zeruje korektę
g = CounterGuard(); g.update(K, 5.0, mins(0)); g.update(K, 0.0, mins(5)); n = g.update(K, 0.3, T0 + timedelta(days=1))
check("nowa doba: korekta z wczoraj nie przechodzi", n == 0.3 and g.state[K]["base"] == 0.0, (n, g.state[K]))
# zapis i odczyt (restart HA po resecie źródła)
g = CounterGuard(); g.update(K, 6.0, mins(0)); g.update(K, 0.5, mins(5))
g2 = CounterGuard(); g2.restore(g.export())
check("restart HA: korekta odtworzona z zapisu (6,0 + 0,7)", g2.update(K, 0.7, mins(7)) == 6.7, g2.state[K])
g3 = CounterGuard(); g3.restore({"x": 1, "pv": {"day": "2026-12-19"}, K: {"day": "2026-12-19", "last": "a"}}); check("uszkodzony zapis: ignorowany", g3.state == {})
# restart HA, gdy źródło zerowało się przy wyłączonym HA
g = CounterGuard(); g.update(K, 9.0, mins(0)); g2 = CounterGuard(); g2.restore(g.export())
check("HA był wyłączony, licznik spadł 9,0 → 0,4: dolicza 9,0", g2.update(K, 0.4, mins(120)) == 9.4)
# osobne liczniki
g = CounterGuard(); g.update("a", 5.0, mins(0)); g.update("b", 5.0, mins(0)); g.update("a", 0.0, mins(2))
check("liczniki niezależne", g.update("b", 5.5, mins(3)) == 5.5 and g.update("a", 0.2, mins(3)) == 5.2)
print(f"DAYCOUNTERS PASS={common.PASS} FAIL={common.FAIL}")
sys.exit(1 if common.FAIL else 0)
