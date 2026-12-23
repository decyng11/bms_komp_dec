"""Zanik pojedynczej fazy, przeciążenie fazy (punkt 13) i dziennik zaników prądu (punkt 15)."""
import asyncio
import types

import common
from common import build, check, at, settle, stubs
from custom_components.bms_komp_dec import notify_cfg as N, state_guard

pkg = common.pkg
V = ("sensor.inverter_grid_l1_voltage", "sensor.inverter_grid_l2_voltage", "sensor.inverter_grid_l3_voltage")
P = ("sensor.inverter_grid_l1_power", "sensor.inverter_grid_l2_power", "sensor.inverter_grid_l3_power")


def pn(h, kind): return [c[2] for c in h.services.calls if c[0] == "persistent_notification" and c[1] == "create" and c[2].get("notification_id") == f"bms_{kind}"]


def env(v=(231, 232, 230)):
    hass, c, opt, rt = build()
    hass.states.set("switch.bms_notifications_enabled", "on")
    rt.state["notify_cfg"] = N.effective({"phone_level": "all"})
    for e, x in zip(V, v):
        hass.states.set(e, x)
    return hass, c, rt


async def step(rt, hass, h, m, s=0, v=None, soc=None, fn="_grid_outage"):
    if v is not None:
        for e, x in zip(V, v):
            hass.states.set(e, x)
    if soc is not None:
        hass.states.set(rt.coordinator.config["soc"], soc); rt.coordinator.data["soc"] = soc
    await getattr(rt.monitor, fn)(at(2026, 12, 23, h, m, s))


async def run():
    # ---------------- zanik jednej fazy
    hass, c, rt = env()
    await step(rt, hass, 10, 0)
    await step(rt, hass, 10, 1, v=(231, 0, 230))
    check("faza L2: nie od razu", not pn(hass, "grid_outage"))
    await step(rt, hass, 10, 2, 5)
    m = pn(hass, "grid_outage")
    check("zanik fazy L2 zgłoszony", len(m) == 1 and "fazy L2" in m[0]["title"] and "L2" in m[0]["message"], m)
    check("zanik jednej fazy L2 nie włącza trybu zaniku sieci (urządzeń nie wyłączamy)", not (rt.state.get("grid_outage") or {}).get("since"), rt.state.get("grid_outage"))
    await step(rt, hass, 10, 3)
    check("bez powtórek", len(pn(hass, "grid_outage")) == 1)
    await step(rt, hass, 10, 12, v=(231, 232, 230))
    m = pn(hass, "grid_outage")
    check("powrót fazy z czasem", len(m) == 2 and "wróci" in m[1]["title"] and "11 min" in m[1]["message"], m)

    # ---------------- instalacja jednofazowa: L2/L3 zawsze 0 → żadnych alarmów
    hass, c, rt = env((231, 0, 0))
    for mm in (0, 2, 4):
        await step(rt, hass, 10, mm)
    check("jednofazowa: cisza", not pn(hass, "grid_outage") and not rt.state.get("outage_log"), pn(hass, "grid_outage"))

    # ---------------- cała sieć: jak dotąd, plus dziennik
    hass, c, rt = env()
    cap = float(rt.optimizer.config.get("battery_capacity_kwh", 0) or 0) or None
    await step(rt, hass, 13, 0, soc=80)
    await step(rt, hass, 13, 0, 30, v=(0, 0, 0))
    await step(rt, hass, 13, 1, 30)
    m = pn(hass, "grid_outage")
    check("cała sieć: „zanik sieci”", len(m) == 1 and m[0]["title"] == "⚡ EMS: zanik sieci", m)
    log = rt.state.get("outage_log") or []
    check("wpis w dzienniku od razu (jeszcze trwa)", len(log) == 1 and log[0]["end"] is None and log[0]["phases"] == "L1, L2, L3", log)
    await step(rt, hass, 14, 30, 30, v=(231, 232, 230), soc=65)
    log = rt.state["outage_log"]
    e = log[-1]
    check("po powrocie: czas, SOC i kWh", len(log) == 1 and e["end"] - e["start"] == 90 * 60 and e["soc0"] == 80 and e["soc1"] == 65 and e["kwh"] and e["kwh"] > 0, e)
    m = pn(hass, "grid_outage")
    check("komunikat o powrocie bez zmian", "wróciła" in m[-1]["title"] and "90 min" in m[-1]["message"], m[-1])

    # ---------------- L1 zanika, reszta jest: nazwane po imieniu, tryb zaniku jak dotąd
    hass, c, rt = env()
    await step(rt, hass, 9, 0)
    await step(rt, hass, 9, 1, v=(0, 232, 230))
    await step(rt, hass, 9, 2, 5)
    m = pn(hass, "grid_outage")
    check("tylko L1: komunikat mówi o fazie, nie o całej sieci", len(m) == 1 and "fazy L1" in m[0]["title"] and "L2" in m[0]["message"], m)
    check("tylko L1: tryb zaniku działa jak dotąd", (rt.state.get("grid_outage") or {}).get("notified") is True)
    check("tylko L1: w dzienniku faza L1", rt.state["outage_log"][-1]["phases"] == "L1", rt.state["outage_log"])

    # ---------------- krótkie mignięcie nie trafia do dziennika
    hass, c, rt = env()
    await step(rt, hass, 8, 0)
    await step(rt, hass, 8, 0, 30, v=(0, 0, 0))
    await step(rt, hass, 8, 1, v=(231, 232, 230))
    check("mignięcie < 60 s: nic", not rt.state.get("outage_log") and not pn(hass, "grid_outage"))

    # ---------------- powiadomienia wyłączone: dziennik i tak prowadzony; limit 100 wpisów
    hass, c, rt = env()
    rt.state["notify_cfg"] = N.effective({"kinds": {"grid_outage": {"on": False}}})
    rt.state["outage_log"] = [{"start": i, "end": i + 1, "phases": "L1"} for i in range(100)]
    await step(rt, hass, 8, 0)
    await step(rt, hass, 8, 1, v=(0, 0, 0))
    await step(rt, hass, 8, 2, 5)
    await step(rt, hass, 8, 10, v=(231, 232, 230))
    check("wyłączone powiadomienia: dziennik działa, najwyżej 100 wpisów", len(rt.state["outage_log"]) == 100 and rt.state["outage_log"][-1]["end"] and rt.state["outage_log"][0]["start"] == 1, rt.state["outage_log"][-1])

    # ---------------- usługa dla panelu
    hass.auth = types.SimpleNamespace(async_get_user=None)
    pkg._register_services(hass)
    hass.data = {"bms_komp_dec": {"e": c}}
    pkg._get_runtime = lambda h: rt
    H = {n: h for (d, n), (h, _r) in hass.services.handlers.items() if d == "bms_komp_dec"}
    r = await H["outage_log_get"](types.SimpleNamespace(data={}, context=types.SimpleNamespace(user_id=None)))
    check("usługa: najnowsze na górze, z datą lokalną", r["items"][0]["start"].startswith("2026-12-23T08:01") and r["items"][0]["minutes"] == 9 and len(r["items"]) == 100, r["items"][0])

    # ---------------- przeciążenie fazy
    hass, c, rt = env()
    for e, x in zip(P, (1000, 6200, 800)):
        hass.states.set(e, x)
    await step(rt, hass, 11, 0, fn="_phase_overload")
    await step(rt, hass, 11, 2, fn="_phase_overload")
    check("przeciążenie: nie przed 3 min", not pn(hass, "phase_overload"))
    await step(rt, hass, 11, 3, 5, fn="_phase_overload")
    m = pn(hass, "phase_overload")
    check("przeciążenie fazy L2 z mocą i progiem", len(m) == 1 and "L2" in m[0]["message"] and "6,2 kW" in m[0]["message"] and "5,5 kW" in m[0]["message"], m)
    await step(rt, hass, 11, 4, fn="_phase_overload")
    check("przeciążenie: bez powtórek", len(pn(hass, "phase_overload")) == 1)
    hass, c, rt = env()
    for e, x in zip(P, (-6000, 3000, 3000)):
        hass.states.set(e, x)
    await step(rt, hass, 11, 0, fn="_phase_overload"); await step(rt, hass, 11, 5, fn="_phase_overload")
    check("oddawanie do sieci i umiarkowany pobór: cisza", not pn(hass, "phase_overload"))
    d = N.effective(None)["kinds"]["phase_overload"]
    check("przeciążenie fazy: domyślnie na telefon, próg 5,5 kW", d["on"] and d["phone"] and d["thr"] == 5.5, d)
    check("alarm przeciążenia jest wpięty w tick monitora", "_phase_overload" in __import__("inspect").getsource(type(rt.monitor).tick))

    bad = {"phase_loss": [1], "phase_overload": "x", "phases_seen": 3, "outage_log": "x"}
    state_guard.sanitize(bad)
    check("uszkodzony zapis jest naprawiany", bad == {"phase_loss": {}, "phase_overload": {}, "phases_seen": {}, "outage_log": []}, bad)

    print(f"PHASES PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(run())
