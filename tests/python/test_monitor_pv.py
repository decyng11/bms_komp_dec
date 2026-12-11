"""0.9.6.13: monitor.tick — napięcie sieci i stringi PV przez prawdziwy Monitor (powiadomienia, stan)."""
import asyncio, sys
from datetime import timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import notify_cfg as N

def pn(h, nid): return [c for c in h.services.calls if c[0] == "persistent_notification" and c[1] == "create" and c[2].get("notification_id") == nid]

async def main():
    hass, c, opt, rt = build(); S = hass.states
    hass.states.set("switch.bms_notifications_enabled", "on")
    rt.state["notify_cfg"] = N.effective({"phone_level": "all"})
    S.set(c.config["soc"], 50)
    # --- napięcie sieci: 12 minut na 252 V
    t = at(2026, 12, 11, 12, 0)
    for k in ("grid_voltage_l1", "grid_voltage_l2", "grid_voltage_l3"):
        S.set(c.config[k], 252.0)
    for i in range(30):
        t = at(2026, 12, 11, 12, 0) + timedelta(seconds=30 * i)
        stubs.CLOCK["now"] = t
        await rt.monitor._grid_voltage(t)
    check("wysokie napięcie: jedno powiadomienie na dobę", len(pn(hass, "bms_grid_voltage_high")) == 1, len(pn(hass, "bms_grid_voltage_high")))
    d = rt.state["gridwatch"]["days"]["2026-12-11"]
    check("statystyki doby: maksimum 252, minuty ≥250 > 5", d["max10"] == 252.0 and d["m250"] > 5.0, d)
    # --- stringi: wczoraj PV2 produkował, dziś nie
    rt.state["pvwatch"] = {"days": {"2026-12-10": {"e1": 4.0, "e2": 4.0, "peak": 4000.0, "p1": 2000.0, "p2": 2000.0, "v1": 380.0, "v2": 380.0}}}
    S.set(c.config["pv1_voltage"], 400.0); S.set(c.config["pv1_current"], 5.0)
    S.set(c.config["pv2_voltage"], 150.0); S.set(c.config["pv2_current"], 0.1)
    S.set(c.config["pv_power"], 2015.0)
    for i in range(80):
        t = at(2026, 12, 11, 12, 30) + timedelta(seconds=30 * i)
        stubs.CLOCK["now"] = t
        await rt.monitor._pv_watch(t)
    ps = pn(hass, "bms_pv_string")
    check("string PV2 bez mocy: jedno powiadomienie z nazwą stringa", len(ps) == 1 and "PV2" in ps[0][2]["title"], [p[2]["title"] for p in ps])
    check("view widzi dzisiejszą energię PV1", rt.pv_watch()["today"]["e1"] > 0.5, rt.pv_watch()["today"])
    # --- tick nie wybucha bez encji
    hass2, c2, opt2, rt2 = build()
    t = at(2026, 12, 11, 13, 0)
    await rt2.monitor.tick(t)
    check("tick bez danych o stringach i napięciu przechodzi", True)

asyncio.run(main())
print(f"MONITOR-PV PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
