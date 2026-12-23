"""„Dlaczego nie naładowało”: po każdym oknie ładowania z sieci jedno zdanie z przyczyną (dziennik, karta „Dlaczego?”, alarm)."""
import asyncio
from datetime import timedelta

import common
from common import build, check, at, settle, stubs
from custom_components.bms_komp_dec import gcreport, state_guard

BASE = {"goal": 100.0, "cfg": 100.0, "soc0": 20.0, "peak": 100.0, "charged": True, "block": None, "stall": False, "limit": False,
        "gap": False, "avg_kw": 5.0, "set_kw": 5.0, "cap": 26.7, "eff": 0.9, "hours": 6.0, "late_s": 0.0, "first_hm": "00:00",
        "off_hm": None, "off_src": None, "off_early_s": 0.0, "plan_from": None}


def ex(**kw):
    return gcreport.explain({**BASE, **kw})


def pure():
    ok, t = ex(goal=38.0, peak=38.0)
    check("cel 38% osiągnięty: mówi, że taki był cel planu", ok and "taki był cel planu" in t and "38%" in t and "100%" in t, t)
    ok, t = ex()
    check("pełne ładowanie", ok and t == "Naładowałem do 100%.", t)
    ok, t = ex(peak=50.0, off_hm="03:00", off_src="ręcznie", off_early_s=3600.0)
    check("wyłączone przed czasem: kto i kiedy", not ok and "wyłączono o 03:00 (ręcznie)" in t and "50% zamiast 100%" in t, t)
    ok, t = ex(peak=55.0, hours=2.0)
    check("okno za krótkie", not ok and "okno było za krótkie" in t and "%" in t, t)
    ok, t = ex(peak=60.0, late_s=3600.0, first_hm="03:00")
    check("późny start", "dopiero o 03:00" in t, t)
    ok, t = ex(peak=20.0, stall=True)
    check("falownik nie przyjmuje prądu", "nie przyjmowała prądu" in t, t)
    ok, t = ex(peak=70.0, avg_kw=2.0)
    check("wolne ładowanie", "średnio 2,0 kW zamiast 5,0 kW" in t, t)
    ok, t = ex(peak=70.0, limit=True)
    check("ochrona przyłącza", "ochrona przyłącza" in t, t)
    ok, t = ex(peak=30.0, charged=False, block="ładowanie z sieci wyłączone w ustawieniach")
    check("nie ładowało: blokada", not ok and "Nie ładowałem z sieci: ładowanie z sieci wyłączone w ustawieniach." == t, t)
    ok, t = ex(peak=100.0, charged=False)
    check("nie ładowało, bo pełna", ok and "nie było potrzebne" in t, t)
    ok, t = ex(peak=20.0, charged=False)
    check("falownik nie włączył ładowania", not ok and "nie włączył ładowania" in t, t)
    ok, t = ex(peak=60.0, plan_from="23:00")
    check("plan chciał wcześniej", t.endswith("Plan chciał ładować już od 23:00."), t)
    ok, t = ex(goal=None, soc0=20.0, peak=60.0)
    check("plan bez celu na to okno: nie zmyśla niedoładowania", ok and t == "Naładowałem z sieci z 20% do 60%. Plan nie miał dla tego okna celu.", t)
    ok, t = ex(goal=None, peak=30.0, charged=False)
    check("plan bez celu i bez ładowania: w porządku", ok and t == "Nie ładowałem z sieci w tym oknie. Plan nie miał dla tego okna celu.", t)
    ok, t = ex(goal=None, peak=30.0, charged=False, plan_from="23:00")
    check("plan bez celu, ale chciał wcześniej", not ok and t.endswith("Plan chciał ładować od 23:00, czyli przed tym oknem."), t)
    ok, t = ex(peak=40.0, off_hm="03:00", off_src="nadpisanie (nie ładuj z sieci)", off_early_s=3600.0)
    check("nadpisanie nazwane po ludzku", "(nadpisanie „nie ładuj z sieci”)" in t, t)
    ok, t = ex(peak=40.0, off_hm="03:00", off_src="nadpisanie (cel osiągnięty)", off_early_s=3600.0)
    check("cel nadpisania bez podwójnych nawiasów", "(cel nadpisania osiągnięty)" in t and "((" not in t and "))" not in t, t)
    ok, t = ex(peak=40.0, moved_hm="03:00")
    check("zmienione godziny okna", "godziny tego okna zmieniono w trakcie (o 03:00)" in t, t)
    ok, t = ex(peak=None)
    check("brak odczytu SOC", not ok and "brak danych" in t, t)


def setup(goal):
    hass, c, opt, rt = build()
    S = hass.states
    S.set("switch.bms_ladowanie_z_sieci_1", "on")
    S.set("time.bms_start_grid_charge", "02:00:00"); S.set("time.bms_stop_grid_charge", "06:00:00")
    S.set("switch.bms_grid_stop_at_target", "off")
    rt.state["grid_target_plan"] = {"target": goal, "at": at(2026, 12, 23, 1, 0).isoformat(),
                                    "hours": {str(int(at(2026, 12, 23, h).timestamp())): goal for h in range(2, 6)}}
    return hass, c, rt


def state(hass, c, now, soc, charging, power=-5000):
    stubs.CLOCK["now"] = now
    c.data["soc"] = soc; hass.states.set(c.config["soc"], soc)
    c.data["battery_power"] = power if charging else 0
    hass.states.set("select.inverter_time_of_use", "Disabled" if charging else "Week")


def journal(rt):
    return [e.get("msg", "") for e in rt.log.entries(50)] if hasattr(rt.log, "entries") else []


async def window(rt, hass, c, steps):
    """steps = [(godz, min, soc, ładuje)] — po każdym kroku tick obserwatora."""
    for h, m, soc, on in steps:
        state(hass, c, at(2026, 12, 23, h, m), soc, on)
        gcreport.tick(rt, stubs.CLOCK["now"])


async def run():
    pure()

    # cel 38% osiągnięty i ładowanie zakończone przez EMS o 02:36
    hass, c, rt = setup(38.0)
    await window(rt, hass, c, [(2, 0, 20, True), (2, 1, 20, True), (2, 35, 37, True)])
    state(hass, c, at(2026, 12, 23, 2, 36), 38, True)
    gcreport.tick(rt, stubs.CLOCK["now"])
    await rt.run_command("wylacz_ladowanie_siec", source="cel ładowania osiągnięty"); await settle(hass)
    await window(rt, hass, c, [(2, 37, 38, False), (5, 59, 30, False)])
    check("w trakcie okna raportu jeszcze nie ma", not rt.state.get("gc_report"), rt.state.get("gc_report"))
    state(hass, c, at(2026, 12, 23, 6, 0, 30), 30, False)
    gcreport.tick(rt, stubs.CLOCK["now"])
    rep = rt.state.get("gc_report") or {}
    check("po oknie: raport z przyczyną", rep.get("ok") and "taki był cel planu" in rep.get("text", ""), rep)
    check("obserwacja okna posprzątana", not rt.state.get("gc_watch"), rt.state.get("gc_watch"))
    why = rt.why_now(at(2026, 12, 23, 7, 0))
    check("karta „Dlaczego?” pokazuje ostatnie ładowanie", any("Ostatnie ładowanie 02:00–06:00:" in d for d in why["details"]), why["details"])
    why = rt.why_now(at(2026, 12, 24, 7, 0))
    check("po dobie znika z karty", not any("Ostatnie ładowanie" in d for d in why["details"]), why["details"])
    before = dict(rt.state["gc_report"])
    gcreport.tick(rt, at(2026, 12, 23, 6, 1))
    check("raport powstaje raz", rt.state["gc_report"] == before)

    # ręczne wyłączenie o 03:00 przy celu 84% — alarm o niedoładowaniu mówi, dlaczego
    hass, c, rt = setup(84.0)
    c.config["notify_service"] = "notify.mobile_app_tel"
    hass.states.set("switch.bms_notifications_enabled", "on")
    await window(rt, hass, c, [(2, 0, 20, True), (3, 0, 40, True)])
    await rt.run_command("wylacz_ladowanie_siec", source="ręcznie"); await settle(hass)
    await window(rt, hass, c, [(3, 1, 40, False), (5, 59, 33, False)])
    state(hass, c, at(2026, 12, 23, 6, 0), 33, False)
    hass.services.calls.clear()
    await rt._notify_fired("stop_grid_charge", "wylacz_ladowanie_siec", "06:00", 33.0); await settle(hass)
    msgs = [x[2].get("message", "") for x in hass.services.calls if x[0] == "persistent_notification" and x[2].get("notification_id") == "bms_grid_charge_target"]
    check("alarm „poniżej celu” zawiera przyczynę", len(msgs) == 1 and "wyłączono o 03:00 (ręcznie)" in msgs[0], msgs or hass.services.calls)

    # obserwator jest podpięty pod zabezpieczenia wykonywane co 30 s
    hass, c, rt = setup(84.0)
    state(hass, c, at(2026, 12, 23, 2, 5), 25, True)
    await rt.enforce_guard(stubs.CLOCK["now"])
    check("tick zabezpieczeń zakłada obserwację okna", "start_grid_charge" in (rt.state.get("gc_watch") or {}), rt.state.get("gc_watch"))

    # okno bez włączonego zestawu — nie raportujemy
    hass, c, rt = setup(84.0)
    hass.states.set("switch.bms_ladowanie_z_sieci_1", "off")
    await window(rt, hass, c, [(2, 0, 20, False), (6, 1, 20, False)])
    check("zestaw wyłączony: bez raportu", not rt.state.get("gc_report") and not rt.state.get("gc_watch"))

    # plan chciał zacząć wcześniej niż okno w falowniku
    hass, c, rt = setup(84.0)
    rt.state["grid_target_plan"]["hours"].update({str(int(at(2026, 12, 22, 23).timestamp())): 84.0,
                                                  str(int(at(2026, 12, 23, 0).timestamp())): 84.0,
                                                  str(int(at(2026, 12, 23, 1).timestamp())): 84.0})
    await window(rt, hass, c, [(2, 0, 20, True), (5, 59, 60, True), (6, 1, 60, False)])
    check("raport dopisuje godzinę, od której plan chciał ładować", "Plan chciał ładować już od 23:00." in rt.state["gc_report"]["text"], rt.state["gc_report"])

    # plan nie ma dla okna żadnej godziny → raport bez porównania z celem
    hass, c, rt = setup(84.0)
    rt.state["grid_target_plan"]["hours"] = {str(int(at(2026, 12, 23, 13).timestamp())): 38.0}
    await window(rt, hass, c, [(2, 0, 20, True), (5, 59, 60, True), (6, 1, 60, False)])
    rep = rt.state.get("gc_report") or {}
    check("okno spoza planu: bez „zamiast 100%”", rep.get("ok") and "nie miał dla tego okna celu" in rep.get("text", ""), rep)

    # godziny okna w falowniku zmienione w trakcie (np. plan przestawił okno)
    hass, c, rt = setup(84.0)
    await window(rt, hass, c, [(2, 0, 20, True), (3, 0, 40, True)])
    hass.states.set("time.bms_start_grid_charge", "unavailable")
    await window(rt, hass, c, [(3, 1, 41, True)])
    check("chwilowy brak godzin w falowniku nie kończy obserwacji", "start_grid_charge" in rt.state["gc_watch"] and not rt.state.get("gc_report"), rt.state.get("gc_report"))
    hass.states.set("time.bms_start_grid_charge", "07:00:00"); hass.states.set("time.bms_stop_grid_charge", "09:00:00")
    await window(rt, hass, c, [(3, 30, 42, False)])
    rep = rt.state.get("gc_report") or {}
    check("zmienione godziny: raport od razu, z przyczyną", "godziny tego okna zmieniono w trakcie" in rep.get("text", "") and not rt.state["gc_watch"], rep)

    # godziny sprzed okna obsłużył drugi zestaw → to nie jest „plan chciał wcześniej”
    hass, c, rt = setup(84.0)
    S = hass.states
    S.set("switch.bms_ladowanie_z_sieci_2", "on"); S.set("time.bms_start_grid_charge_2", "00:00:00"); S.set("time.bms_stop_grid_charge_2", "02:00:00")
    rt.state["grid_target_plan"]["hours"].update({str(int(at(2026, 12, 23, h).timestamp())): 84.0 for h in (0, 1)})
    await window(rt, hass, c, [(2, 0, 20, True), (5, 59, 60, True), (6, 1, 60, False)])
    rep = rt.state.get("gc_report") or {}
    check("drugi zestaw przed oknem: bez „plan chciał”", "Stanęło na 60%" in rep.get("text", "") and "Plan chciał" not in rep.get("text", ""), rep)

    # obserwacja zaczęta w połowie okna (restart HA) nie udaje spóźnionego startu
    hass, c, rt = setup(84.0)
    await window(rt, hass, c, [(4, 0, 60, True), (5, 59, 70, True), (6, 1, 70, False)])
    rep = rt.state.get("gc_report") or {}
    check("restart w trakcie: bez „dopiero o”", rep.get("text") and "dopiero" not in rep["text"], rep)

    # nadgryziony zapis obserwacji
    hass, c, rt = setup(84.0)
    rt.state["gc_watch"] = {"start_grid_charge": {"x": 1}, "start_grid_charge_2": 7}
    await window(rt, hass, c, [(2, 0, 20, True)])
    check("uszkodzona obserwacja jest zastępowana", "a" in rt.state["gc_watch"].get("start_grid_charge", {}) and "start_grid_charge_2" not in rt.state["gc_watch"], rt.state["gc_watch"])

    # stan falownika zmienia się z opóźnieniem po komendzie
    hass, c, rt = setup(84.0)
    await window(rt, hass, c, [(2, 0, 20, True), (3, 0, 40, True)])
    await rt.run_command("wylacz_ladowanie_siec", source="ręcznie"); await settle(hass)
    await window(rt, hass, c, [(3, 1, 40, True), (3, 2, 40, True), (3, 3, 40, False), (6, 1, 33, False)])
    rep = rt.state.get("gc_report") or {}
    check("opóźniony odczyt falownika: nadal wiadomo, kto wyłączył", "(ręcznie)" in rep.get("text", ""), rep)

    # uszkodzony zapis nie zatrzymuje startu
    bad = {"gc_watch": [1], "gc_report": "x", "gc_last_off": 5}
    state_guard.sanitize(bad)
    check("state_guard naprawia nowe klucze", bad == {"gc_watch": {}, "gc_report": {}, "gc_last_off": {}}, bad)

    print(f"GCREPORT PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(run())
