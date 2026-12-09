"""Wyładowanie wpisu: HA planuje wynik funkcji z async_on_unload jako zadanie — musi to być coroutine, a nie gotowy Task
(wcześniej `lambda: hass.async_create_task(...)` dawało „TypeError: a coroutine was expected, got <Task>”)."""
import re, sys, inspect
from common import *   # noqa
sys.path.insert(0, ".")
src = open("../../custom_components/bms_komp_dec/__init__.py", encoding="utf-8").read()
bad = re.findall(r"async_on_unload\(\s*lambda[^\n]*async_create_task", src)
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
chk("żaden callback unload nie zwraca Task z async_create_task", not bad, bad)
chk("restore_on_start podpięty bezpośrednio", "async_on_unload(runtime.battery_hold.restore_on_start)" in src)
from custom_components.bms_komp_dec.batteryhold import BatteryHold
chk("restore_on_start to funkcja async", inspect.iscoroutinefunction(BatteryHold.restore_on_start))
print("FAILS", fails); sys.exit(1 if fails else 0)
