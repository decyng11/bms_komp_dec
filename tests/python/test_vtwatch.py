"""0.9.6.13: monitor napięć i temperatur — statystyki doby, widok, wykrywanie czujników falownika, ostrzeżenia przez Monitor."""
import asyncio, sys
from datetime import date, timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import vtwatch as V
from custom_components.bms_komp_dec import notify_cfg as N

st = {}
V.sample(st, "2026-12-11", {"grid_l1": 240.0, "grid_l2": 0.0, "batt_v": 52.0, "pv1_v": 0.0, "batt_t": 21.5})
V.sample(st, "2026-12-11", {"grid_l1": 250.0, "grid_l2": 238.0, "batt_v": 53.0, "pv1_v": 420.0, "batt_t": 23.0})
d = st["days"]["2026-12-11"]
check("min/max/liczba próbek", d["grid_l1"][:2] == [240.0, 250.0] and d["grid_l1"][3] == 2, d["grid_l1"])
check("zero na fazie (zanik) i 0 V stringa nocą pomijane", "pv1_v" in d and d["pv1_v"][3] == 1 and d["grid_l2"][3] == 1, d)
check("'now' to ostatni odczyt", st["now"]["batt_t"] == 23.0 and st["now"]["pv1_v"] == 420.0)
V.sample(st, "2026-12-11", {"grid_l1": None, "batt_t": float("nan")})
check("brak odczytu usuwa kanał z 'now'", "grid_l1" not in st["now"] and "batt_t" not in st["now"])
V.sample(st, "2026-12-09", {"batt_t": 5.0})
V.sample(st, "2026-12-11", {"batt_t": 25.0})
v = V.view(st, date(2026, 12, 11))
r = {x["key"]: x for x in v["rows"]}
check("widok: dziś, 7 dni i rekord", r["batt_t"]["today"] == [21.5, 25.0] and r["batt_t"]["week"] == [5.0, 25.0] and r["batt_t"]["record"] == 25.0, r["batt_t"])
check("widok: tylko kanały z danymi", "grid_l3" not in r and "pv2_v" not in r)
key, label = V.temp_label("sensor.inverter_radiator_temperature", "inverter")
check("etykieta czujnika falownika", key == "t_radiator" and label == "Falownik: radiator", (key, label))
key, label = V.temp_label("sensor.inverter_dc_temperature", "inverter")
check("etykieta DC", label == "Falownik: DC", label)
for i in range(60):
    V.sample(st, (date(2026, 10, 1) + timedelta(days=i)).isoformat(), {"batt_t": 20.0})
check("historia przycinana do 45 dób", len(st["days"]) <= V.KEEP_DAYS, len(st["days"]))
e = N.effective(None)["kinds"]
check("nowe rodzaje: w skrzynce, z progami", e["inverter_temp_high"]["thr"] == 75.0 and e["pv_voltage_high"]["thr"] == 480.0 and not e["inverter_temp_high"]["phone"])

def pn(h, nid): return [c for c in h.services.calls if c[0] == "persistent_notification" and c[1] == "create" and c[2].get("notification_id") == nid]
async def main():
    hass, c, opt, rt = build(); S = hass.states
    hass.states.set("switch.bms_notifications_enabled", "on")
    rt.state["notify_cfg"] = N.effective({"phone_level": "all"})
    S.set("sensor.inverter_dc_temperature", "81.0", {"device_class": "temperature"})
    S.set("sensor.inverter_radiator_temperature", "44.0", {"device_class": "temperature"})
    S.set(c.config["pv1_voltage"], 492.0)
    S.set(c.config["battery_temperature"], 24.0)
    S.set(c.config["battery_voltage"], 52.4)
    t = at(2026, 12, 11, 12, 0)
    await rt.monitor._vt_watch(t)
    await rt.monitor._vt_watch(t)
    check("gorący falownik: jedno powiadomienie", len(pn(hass, "bms_inverter_temp_high")) == 1 and "DC" in pn(hass, "bms_inverter_temp_high")[0][2]["message"], [p[2]["message"] for p in pn(hass, "bms_inverter_temp_high")])
    check("wysokie napięcie stringu: jedno powiadomienie", len(pn(hass, "bms_pv_voltage_high")) == 1)
    rows = {x["key"]: x for x in rt.vt_watch()["rows"]}
    check("karta: czujniki falownika, bateria i string", {"t_dc", "t_radiator", "batt_t", "batt_v", "pv1_v"} <= set(rows), sorted(rows))
    check("karta: teraz = odczyt", rows["batt_v"]["now"] == 52.4 and rows["t_dc"]["now"] == 81.0, rows["t_dc"])
asyncio.run(main())
print(f"VTWATCH PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
