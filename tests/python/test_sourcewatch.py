"""Przerwy w źródłach: trzymanie ostatniej mocy, „unknown” zamiast 0 W, dziennik przerw, liczniki w koordynatorze."""
import asyncio, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
from common import *   # noqa
import common
from custom_components.bms_komp_dec.sourcewatch import SourceWatch, HOLD_S
from custom_components.bms_komp_dec import coordinator as C, const
from custom_components.bms_komp_dec.daycounters import CounterGuard

# --- czysty moduł
w = SourceWatch()
check("moc: źródło działa → wartość", w.hold("pv", 3000.0, True, 0.0) == (3000.0, False))
check("moc: przerwa 60 s → ostatnia dobra wartość, nie zero", w.hold("pv", 0.0, False, 60.0) == (3000.0, False))
check("moc: przerwa > 120 s → wartość nieaktualna (unknown)", w.hold("pv", 0.0, False, 200.0) == (0.0, True))
check("moc: po powrocie znów normalnie", w.hold("pv", 2500.0, True, 210.0) == (2500.0, False))
check("moc: bez wcześniejszej dobrej wartości od razu nieaktualna", SourceWatch().hold("x", 0.0, False, 5.0) == (0.0, True))
w = SourceWatch()
for t in range(0, 40, 10): w.track("pv_power", False, 1000.0 + t, "Moc PV")
w.track("pv_power", True, 1040.0, "Moc PV")
ev = w.drain_events()
check("dziennik: przerwa 40 s zgłoszona po powrocie", len(ev) == 1 and "Moc PV" in ev[0] and "40 s" in ev[0], ev)
w = SourceWatch(); w.track("a", False, 0.0); w.track("a", True, 10.0)
check("dziennik: przerwa 10 s (jeden pominięty odczyt) bez wpisu", w.drain_events() == [])
w = SourceWatch()
for t in range(0, 700, 10): w.track("a", False, float(t), "Moc sieci")
ev = w.drain_events(); w.track("a", True, 700.0, "Moc sieci"); ev2 = w.drain_events()
check("dziennik: długa przerwa zgłoszona od razu po 5 min (raz), po powrocie wpis o powrocie", len(ev) == 1 and "niedostępne już 5 min" in ev[0] and len(ev2) == 1 and "wróciło" in ev2[0], (ev, ev2))
check("dziennik: bufor ograniczony", (lambda x: [x.track(str(i), False, 0.0) or x.track(str(i), True, 60.0) for i in range(100)] and len(x.events) <= 40)(SourceWatch()))

# --- koordynator: dane z encji falownika
async def run():
    hass = stubs.FakeHass(); S = hass.states
    co = object.__new__(C.BmsCoordinator)
    co.hass = hass; co.config = dict(const.DEFAULT_CONFIG)
    co.counter_guard = CounterGuard(); co.source_watch = SourceWatch()
    class LF:
        def update(self): pass
        def as_dict(self): return {}
    co.load_forecast = LF()
    cfg = co.config
    def setall(pv=4000, load=1500, grid=-50, batt=2400, soc=80, pvd=5.0, imp=2.0):
        for k, v in (("pv_power", pv), ("load_power", load), ("grid_power", grid), ("battery_power", batt), ("soc", soc),
                     ("energy_pv_today", pvd), ("energy_grid_import_today", imp)):
            if cfg.get(k): S.set(cfg[k], v)
    at(2026, 12, 19, 12, 0, 0); setall()
    d = await co._async_update_data()
    check("koordynator: normalny odczyt", d["pv_power"] == 4000.0 and d["load_power"] == 1500.0 and d["stale_sources"] == [] and d["energy_pv_today"] == 5.0, d)
    # źródło mocy PV znika: encje PV niedostępne
    for k in ("pv_power", "pv1_voltage", "pv1_current", "pv2_voltage", "pv2_current"):
        if cfg.get(k): S.set(cfg[k], "unavailable")
    at(2026, 12, 19, 12, 0, 30)
    d = await co._async_update_data()
    check("koordynator: po 30 s przerwy moc PV trzyma ostatnią wartość (nie 0 W)", d["pv_power"] == 4000.0 and "pv_power" not in d["stale_sources"], (d["pv_power"], d["stale_sources"]))
    at(2026, 12, 19, 12, 6, 0)
    d = await co._async_update_data()
    check("koordynator: po 5 min moc PV oznaczona jako nieaktualna, reszta działa", "pv_power" in d["stale_sources"] and d["load_power"] == 1500.0, d["stale_sources"])
    check("koordynator: długa przerwa trafia do dziennika", any("Moc PV" in e and "niedostępne już 5 min" in e for e in co.source_watch.events), co.source_watch.events)
    # powrót + spadek licznika z falownika
    setall(pv=3500, pvd=0.2)
    S.set(cfg["pv_power"], 3500)
    at(2026, 12, 19, 12, 7, 0)
    d = await co._async_update_data()
    check("koordynator: po powrocie moc PV normalna", d["pv_power"] == 3500.0 and d["stale_sources"] == [], d["stale_sources"])
    check("koordynator: licznik spadł 5,0 → 0,2: „dziś” = 5,2", abs(d["energy_pv_today"] - 5.2) < 1e-9, d["energy_pv_today"])
    # licznik niedostępny: None, nie 0
    S.set(cfg["energy_pv_today"], "unavailable")
    at(2026, 12, 19, 12, 8, 0)
    d = await co._async_update_data()
    check("koordynator: niedostępny licznik → None (nie 0)", d["energy_pv_today"] is None)
asyncio.run(run())
print(f"SOURCEWATCH PASS={common.PASS} FAIL={common.FAIL}")
sys.exit(1 if common.FAIL else 0)
