"""Koniec ładowania po osiągnięciu celu ma brać cel TEGO okna, a nie ostatniego okna z planu (błąd z 23.12: noc ucięta na 38%)."""
import asyncio
from datetime import timedelta

import common
from common import build, check, at, settle, stubs


def plan(gen, blocks):
    """Plan jak z planera: krzywa od następnej pełnej godziny; blocks = {datetime godziny: cel}."""
    h0 = gen.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    hours = [h0 + timedelta(hours=i) for i in range(36)]
    return {"generated_at": gen.isoformat(), "curve": {"start": h0.isoformat(), "grid": [1 if h in blocks else 0 for h in hours],
                                                      "target": [blocks.get(h) for h in hours]}}


async def run():
    hass, c, opt, rt = build()
    S = hass.states
    S.set("switch.bms_ladowanie_z_sieci_1", "on")
    S.set("switch.bms_ladowanie_z_sieci_2", "on")
    S.set("time.bms_start_grid_charge", "02:00:00"); S.set("time.bms_stop_grid_charge", "06:00:00")
    S.set("time.bms_start_grid_charge_2", "13:00:00"); S.set("time.bms_stop_grid_charge_2", "15:00:00")
    night = {at(2026, 12, 23, h): 84.0 for h in range(2, 6)}
    noon = {at(2026, 12, 23, h): 38.0 for h in (13, 14)}

    def state(now, soc, charging=True):
        stubs.CLOCK["now"] = now
        c.data["soc"] = soc; S.set(c.config["soc"], soc)
        S.set("select.inverter_time_of_use", "Disabled" if charging else "Week")
        hass.services.calls.clear()

    # plan z wieczora zna noc (84%) i południe (38%); o 02:36 w trakcie nocy przychodzi świeższy (krzywa od 03:00)
    rt._remember_grid_target(plan(at(2026, 12, 22, 23, 43), {**night, **noon}))
    rt._remember_grid_target(plan(at(2026, 12, 23, 2, 18), {**{k: v for k, v in night.items() if k.hour >= 3}, **noon}))
    state(at(2026, 12, 23, 2, 36), 38)
    await rt._stop_at_target(stubs.CLOCK["now"]); await settle(hass)
    check("noc: 38% to cel południa — nocne ładowanie trwa dalej", not hass.services.calls, hass.services.calls)
    state(at(2026, 12, 23, 4, 0), 84)
    await rt._stop_at_target(stubs.CLOCK["now"]); await settle(hass)
    check("noc: po osiągnięciu celu nocy (84%) ładowanie się kończy", bool(hass.services.calls), hass.services.calls)

    # okno południowe: kończy się przy własnym celu 38%, mimo że plan zna już następną noc z 84%
    hass2, c2, _o, rt2 = build()
    S2 = hass2.states
    for k, v in (("switch.bms_ladowanie_z_sieci_2", "on"), ("time.bms_start_grid_charge_2", "13:00:00"), ("time.bms_stop_grid_charge_2", "15:00:00")):
        S2.set(k, v)
    nxt = {at(2026, 12, 24, h): 84.0 for h in range(2, 6)}
    rt2._remember_grid_target(plan(at(2026, 12, 23, 12, 5), {**noon, **nxt}))
    rt2._remember_grid_target(plan(at(2026, 12, 23, 14, 22), nxt))      # w trakcie okna plan nie zawiera już minionych godzin
    stubs.CLOCK["now"] = at(2026, 12, 23, 14, 30)
    c2.data["soc"] = 39; S2.set(c2.config["soc"], 39); S2.set("select.inverter_time_of_use", "Disabled")
    await rt2._stop_at_target(stubs.CLOCK["now"]); await settle(hass2)
    check("południe: kończy przy swoim celu 38%", bool(hass2.services.calls), hass2.services.calls)

    # okno ustawione w falowniku, dla którego plan nie ma żadnej godziny → nie ucinamy
    hass3, c3, _o, rt3 = build()
    S3 = hass3.states
    for k, v in (("switch.bms_ladowanie_z_sieci_1", "on"), ("time.bms_start_grid_charge", "02:00:00"), ("time.bms_stop_grid_charge", "06:00:00")):
        S3.set(k, v)
    rt3._remember_grid_target(plan(at(2026, 12, 23, 0, 14), noon))
    stubs.CLOCK["now"] = at(2026, 12, 23, 3, 0)
    c3.data["soc"] = 60; S3.set(c3.config["soc"], 60); S3.set("select.inverter_time_of_use", "Disabled")
    await rt3._stop_at_target(stubs.CLOCK["now"]); await settle(hass3)
    check("okno bez godzin w planie: ładowanie do końca okna", not hass3.services.calls, hass3.services.calls)

asyncio.run(run())
print(f"STOPTARGET {common.PASS} ok, {common.FAIL} fail")
raise SystemExit(1 if common.FAIL else 0)
