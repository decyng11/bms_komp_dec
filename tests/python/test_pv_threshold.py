"""Próg „wysokie napięcie stringu PV” dobierany z typu falownika (HV 3F 950 V, LV 3F 750 V, reszta 480 V)."""
import sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import notify_cfg as N

def thr(device=None, batt_v=52.0, user=None):
    hass, c, opt, rt = build()
    cfg = {"phone_level": "all"}
    if user is not None:
        cfg["kinds"] = {"pv_voltage_high": {"thr": user}}
    rt.state["notify_cfg"] = N.effective(cfg)
    hass.states.set(c.config["battery_voltage"], batt_v)
    if device is not None:
        hass.states.set("sensor.inverter_device", device)
    return rt.monitor.pv_voltage_threshold()

check("nieznany typ, bateria LV: 480 V", thr() == 480.0, thr())
check("HV 3-Phase Hybrid z nazwy typu: 950 V, nawet bez napięcia HV", thr("HV 3-Phase Hybrid Inverter") == 950.0)
check("HV 3-Phase Inverter 20-50kw: 950 V", thr("HV 3-Phase Inverter 20-50kw") == 950.0)
check("LV 3-Phase Hybrid: 750 V (limit 800 V)", thr("LV 3-Phase Hybrid Inverter") == 750.0, thr("LV 3-Phase Hybrid Inverter"))
check("jednofazowy: zostaje 480 V", thr("Single-Phase Hybrid Inverter") == 480.0)
check("brak czujnika typu, napięcie baterii HV: 950 V", thr(batt_v=410.0) == 950.0)
check("czujnik typu niedostępny nie przeszkadza", thr("unavailable", batt_v=410.0) == 950.0)
check("ręczne ustawienie ma pierwszeństwo", thr("HV 3-Phase Hybrid Inverter", user=600.0) == 600.0)
print(f"PVTHR PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
