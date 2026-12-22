"""Złe wartości w wywołaniu usługi: czytelna odmowa albo wartość domyślna, bez surowych wyjątków i bez nieskończoności w zapisie."""
import asyncio, sys, types, math
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import weekly


async def main():
    hass, c, opt, rt = build()
    async def gu(uid): return types.SimpleNamespace(is_admin=True)
    hass.auth = types.SimpleNamespace(async_get_user=gu)
    common.pkg._register_services(hass)
    common.pkg._get_runtime = lambda h: rt
    H = {n: h for (dd, n), (h, _r) in hass.services.handlers.items() if dd == "bms_komp_dec"}
    call = lambda data: types.SimpleNamespace(data=data, context=types.SimpleNamespace(user_id="admin"))

    for junk in ("abc", [1], {"a": 1}, float("inf"), float("nan"), None, True):
        try:
            r = await H["pv_chart_get"](call({"mode": "range", "days": junk})); err = None
        except Exception as e:  # noqa: BLE001
            r, err = None, repr(e)
        check(f"pv_chart_get days={junk!r}: domyślnie 7 dni", err is None and r["days"] == 7, err or r["days"])

    for junk in (["charge"], {"a": 1}, 5, None):
        try:
            out, err = weekly.clean_rule({"kind": junk, "days": [0], "start": "10:00", "end": "12:00"}), None
        except Exception as e:  # noqa: BLE001
            out, err = None, repr(e)
        check(f"week_rule kind={junk!r}: odrzucona bez wyjątku", err is None and out is None, err or out)

    for field, data in (("expected", {"expected": float("inf")}), ("expected", {"expected": "nan"}), ("expected", {"expected": "-inf"})):
        n = len(rt.watch.items)
        try:
            await H["watch_write"](call({"entity_id": "number.x", **data})); err = None
        except sys.modules["homeassistant.exceptions"].HomeAssistantError:
            err = "odmowa"
        check(f"watch_write {data}: odmowa", err == "odmowa" and len(rt.watch.items) == n, (err, rt.watch.items[-1:]))
    for bad in (float("inf"), float("nan"), "inf"):
        r = await H["watch_write"](call({"entity_id": "number.x", "expected": 5, "tolerance": bad, "previous": bad}))
        it = rt.watch.items[-1]
        nums = [v for v in (it["tolerance"], it["previous"]) if isinstance(v, float)]
        check(f"watch_write tolerancja/poprzednia {bad!r}: bez nieskończoności w zapisie", all(math.isfinite(v) for v in nums), it)
    r = await H["watch_write"](call({"entity_id": "select.x", "expected": "Selling First", "tolerance": 2}))
    check("watch_write: napis i zwykła tolerancja bez zmian", rt.watch.items[-1]["expected"] == "Selling First" and rt.watch.items[-1]["tolerance"] == 2.0)


asyncio.run(main())
print(f"SERVICE_INPUT PASS={common.PASS} FAIL={common.FAIL}")
