"""Czyszczenie dziennika decyzji (usługa log_clear) i opisy kodów błędów falowników wysokonapięciowych."""
import asyncio, sys
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import monitor, decision_log


async def main():
    hass, c, opt, rt = build()
    L = rt.log
    L.entries.clear()
    L.add("auto", "a", "info"); L.add("guard", "b", "warn"); L.add("auto", "c", "error"); L.add("auto", "d", "ok")
    check("clear(problems): usunięto ostrzeżenie i błąd", L.clear(("warn", "error")) == 2 and [e["msg"] for e in L.entries] == ["a", "d"], [e["msg"] for e in L.entries])
    check("clear(problems) bez problemów: 0", L.clear(("warn", "error")) == 0)
    check("clear(all): usuwa wszystko", L.clear() == 2 and not L.entries)
    # opisy kodów: LV vs HV
    check("LV: F46 = błąd baterii zapasowej", "baterii zapasowej" in monitor.fault_text("F46"))
    check("HV: F46 = niskie napięcie AC (nie bateria)", "AC" in monitor.fault_text("F46", True) and "baterii" not in monitor.fault_text("F46", True), monitor.fault_text("F46", True))
    check("HV: F56 = niskie napięcie baterii 1", "baterii 1" in monitor.fault_text("F56", True))
    check("HV: kod spoza tabeli HV czytany jak zwykle", monitor.fault_text("F35", True) == monitor.fault_text("F35"))
    # _is_hv wg napięcia baterii
    S = hass.states
    S.set("sensor.inverter_battery_voltage", 51.2)
    check("51 V → nie HV", monitor.Monitor(rt)._is_hv() is False)
    S.set("sensor.inverter_battery_voltage", 412.0)
    check("412 V → HV", monitor.Monitor(rt)._is_hv() is True)
    # HV: binarne battery_N_alarm/fault = on to nie alarm; kod Fxx nadal jest
    S.set("binary_sensor.inverter_battery_1_alarm", "on"); S.set("binary_sensor.inverter_battery_1_fault", "on")
    S.set("sensor.inverter_fault_code", "F56")
    hv_ids = {a["entity_id"] for a in monitor.detect_alarms(hass, "inverter", True)}
    lv_ids = {a["entity_id"] for a in monitor.detect_alarms(hass, "inverter", False)}
    check("HV: flagi baterii pominięte", not (hv_ids & {"binary_sensor.inverter_battery_1_alarm", "binary_sensor.inverter_battery_1_fault"}), hv_ids)
    check("HV: kod błędu F56 nadal alarmem", "sensor.inverter_fault_code" in hv_ids, hv_ids)
    check("LV: flagi baterii nadal alarmem", {"binary_sensor.inverter_battery_1_alarm", "binary_sensor.inverter_battery_1_fault"} <= lv_ids, lv_ids)
    print(f"LOGCLEAR PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(main())
