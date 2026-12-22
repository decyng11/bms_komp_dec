"""Domownik bez uprawnień administratora tylko ogląda: nie zmienia encji sterujących i nie widzi danych z kont PGE/operatora."""
import asyncio, sys, types
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import button as bt, number as nm, switch as sw, time as tm
from datetime import time as dt_time
Unauthorized = sys.modules["homeassistant.exceptions"].Unauthorized


async def denied(coro):
    try:
        await coro
    except Unauthorized:
        return True
    except Exception:  # noqa: BLE001 — przeszło kontrolę, padło dalej
        return False
    return False


def who(hass, entity, uid):
    entity.hass = hass
    entity._context = None if uid == "brak" else types.SimpleNamespace(user_id=uid)
    entity.async_write_ha_state = lambda: None
    return entity


async def main():
    hass, c, opt, rt = build()
    async def get_user(uid):
        return None if uid == "usuniety" else types.SimpleNamespace(is_admin=(uid == "admin"))
    hass.auth = types.SimpleNamespace(async_get_user=get_user)
    hass.data.setdefault("bms_komp_dec", {})["x"] = c

    def number():
        e = nm.BmsNumber.__new__(nm.BmsNumber); e._value = 10.0; return e

    def switch():
        e = sw.BmsSwitch.__new__(sw.BmsSwitch); e._key, e._is_on = "auto_apply", False; return e

    def timee():
        e = tm.BmsTime.__new__(tm.BmsTime); e._value = dt_time(5, 0); return e

    for uid in ("domownik", "usuniety"):
        n, s, t = who(hass, number(), uid), who(hass, switch(), uid), who(hass, timee(), uid)
        check(f"{uid}: liczba zablokowana", await denied(n.async_set_native_value(55)) and n._value == 10.0, n._value)
        check(f"{uid}: włączenie przełącznika zablokowane", await denied(s.async_turn_on()) and s._is_on is False)
        s._is_on = True
        check(f"{uid}: wyłączenie przełącznika zablokowane", await denied(s.async_turn_off()) and s._is_on is True)
        check(f"{uid}: godzina zablokowana", await denied(t.async_set_value(dt_time(7, 0))) and t._value == dt_time(5, 0), t._value)
        for cls in (bt.BmsButton, bt.BmsClearHistoryButton, bt.BmsResetPvLearningButton, bt.BmsControlTestButton):
            b = who(hass, cls.__new__(cls), uid)
            b._coordinator, b._key = c, "nadwyzka_9700w"
            n_calls = len(hass.services.calls)
            check(f"{uid}: przycisk {cls.__name__} zablokowany", await denied(b.async_press()) and len(hass.services.calls) == n_calls)

    # administrator, automatyzacja (kontekst bez użytkownika) i wywołanie wewnętrzne (bez kontekstu) działają
    for uid in ("admin", None, "brak"):
        n, s, t = who(hass, number(), uid), who(hass, switch(), uid), who(hass, timee(), uid)
        await n.async_set_native_value(55); await s.async_turn_on(); await t.async_set_value(dt_time(7, 0))
        check(f"{uid}: zmiany przechodzą", n._value == 55 and s._is_on is True and t._value == dt_time(7, 0), (n._value, s._is_on, t._value))

    # Rachunek: kwota i termin z PGE oraz licznik operatora tylko dla administratora
    common.pkg._register_services(hass)
    common.pkg._get_runtime = lambda h: rt
    rt.pge.summary = lambda: {"amount": 123.45, "due": "2026-01-10", "bank_kwh": 5}
    rt.osd.summary = lambda *a: {"provider": "tauron", "periods": []}
    rt.state["invoices"] = [{"from": "2026-01-01", "to": "2026-01-31", "import_kwh": 100, "src": "pge"},
                            {"from": "2026-02-01", "to": "2026-02-28", "import_kwh": 90}]
    H = {n: h for (dd, n), (h, _r) in hass.services.handlers.items() if dd == "bms_komp_dec"}
    call = lambda uid: types.SimpleNamespace(data={}, context=types.SimpleNamespace(user_id=uid))
    r = await H["energybill_get"](call("domownik"))
    check("domownik: rachunek bez danych z kont", r.get("pge") is None and r.get("osd") is None and "since" in r, (r.get("pge"), r.get("osd")))
    r = await H["energybill_get"](call("domownik"))
    check("domownik: bez faktur pobranych z konta, ręczne zostają", [i["from"] for i in r["invoices"]] == ["2026-02-01"], r["invoices"])
    for uid in ("admin", None):
        r = await H["energybill_get"](call(uid))
        check(f"{uid}: wszystkie faktury", len(r["invoices"]) == 2, r["invoices"])
        check(f"{uid}: rachunek z danymi z kont", (r.get("pge") or {}).get("amount") == 123.45 and r.get("osd"), r.get("pge"))


asyncio.run(main())
print(f"ADMIN_ENTITIES PASS={common.PASS} FAIL={common.FAIL}")
