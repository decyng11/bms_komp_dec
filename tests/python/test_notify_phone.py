"""Telefon do powiadomień wybierany z listy w panelu (zamiast wpisywania nazwy usługi w konfiguracji integracji)."""
import asyncio
import types

import common
from common import build, check, stubs
from homeassistant.exceptions import HomeAssistantError
from custom_components.bms_komp_dec import notify_cfg as N, diagnostics, health

pkg = common.pkg


def push(h): return [c[1] for c in h.services.calls if c[0] == "notify"]


async def run():
    hass, c, opt, rt = build()
    c.config["notify_service"] = "notify.mobile_app_stary"
    for s in ("persistent_notification", "send_message", "telegram", "mobile_app_iphone_jana", "mobile_app_stary"):
        hass.services.known.add(("notify", s))
    hass.states.set("switch.bms_notifications_enabled", "on")

    async def _u(uid): return types.SimpleNamespace(is_admin=(uid == "admin"))
    hass.auth = types.SimpleNamespace(async_get_user=_u)
    pkg._register_services(hass)
    hass.data = {"bms_komp_dec": {"e": c}}
    pkg._get_runtime = lambda h: rt
    H = {n: h for (d, n), (h, _r) in hass.services.handlers.items() if d == "bms_komp_dec"}
    call = lambda data, uid="admin": types.SimpleNamespace(data=data, context=types.SimpleNamespace(user_id=uid))

    async def test_to():
        hass.services.calls.clear()
        r = await H["notify_test"](call({}))
        return r, push(hass)

    r = await H["notify_settings_get"](call({}))
    check("lista: telefony na początku, bez usług technicznych",
          r.get("services") == ["notify.mobile_app_iphone_jana", "notify.mobile_app_stary", "notify.telegram"], r.get("services"))
    check("bez wyboru: działa usługa z konfiguracji integracji",
          r["notify_service"] == "notify.mobile_app_stary" and r.get("option_service") == "notify.mobile_app_stary" and r["settings"].get("notify_service") == "", r)

    await H["notify_settings_set"](call({"settings": {"notify_service": "notify.mobile_app_iphone_jana"}}))
    res, sent = await test_to()
    check("wybrany telefon ma pierwszeństwo", sent == ["mobile_app_iphone_jana"] and res["notify_service"] == "notify.mobile_app_iphone_jana", (res, sent))

    await H["notify_settings_set"](call({"settings": {"kinds": {"sale": {"on": True}}}}))       # starsza karta / automatyzacja bez pola
    check("zapis bez pola telefonu nie kasuje wyboru", rt.state["notify_cfg"]["notify_service"] == "notify.mobile_app_iphone_jana", rt.state["notify_cfg"].get("notify_service"))

    for bad in ("notify.nie_ma_takiej", "light.turn_on", "notify.x y"):
        try:
            await H["notify_settings_set"](call({"settings": {"notify_service": bad}})); ok = False
        except HomeAssistantError:
            ok = True
        check("odrzucona nieistniejąca / obca usługa: " + bad, ok and rt.state["notify_cfg"]["notify_service"] == "notify.mobile_app_iphone_jana", rt.state["notify_cfg"].get("notify_service"))

    try:
        await H["notify_settings_set"](call({"settings": {"notify_service": "notify.mobile_app_stary"}}, uid="user")); denied = False
    except Exception as e:  # noqa: BLE001
        denied = "Unauthorized" in type(e).__name__
    check("zwykły użytkownik nie zmieni telefonu", denied)

    chk = [x for x in health.health_check(rt)["checks"] if x["id"] == "notify"][0]
    check("autokontrola sprawdza wybrany telefon", chk["status"] == "ok" and "mobile_app_iphone_jana" in chk["detail"], chk)

    hass.services.known.discard(("notify", "mobile_app_iphone_jana"))                          # telefon usunięty z HA
    await H["notify_settings_set"](call({"settings": {"notify_service": "notify.mobile_app_iphone_jana", "kinds": {}}}))
    check("znikniony telefon nie blokuje zapisu innych ustawień", rt.state["notify_cfg"]["notify_service"] == "notify.mobile_app_iphone_jana")
    chk = [x for x in health.health_check(rt)["checks"] if x["id"] == "notify"][0]
    check("autokontrola zgłasza zniknięty telefon", chk["status"] == "error", chk)

    red = diagnostics._redact(rt.monitor.notifier.cfg())
    check("diagnostyka zamazuje wybrany telefon", "iphone_jana" not in str(red), red)

    await H["notify_settings_set"](call({"settings": {"notify_service": ""}}))
    res, sent = await test_to()
    check("powrót do ustawienia z integracji", sent == ["mobile_app_stary"], sent)

    c.config["notify_service"] = ""
    res, sent = await test_to()
    check("nic nie wybrane nigdzie: tylko HA", sent == [] and res["phone"] is False, (res, sent))
    await H["notify_settings_set"](call({"settings": {"notify_service": "notify.telegram"}}))
    res, sent = await test_to()
    check("sam wybór z listy wystarcza (bez konfiguracji integracji)", sent == ["telegram"] and res["phone"] is True, (res, sent))

    check("śmieci w zapisanym stanie są ignorowane", N.effective({"notify_service": ["x"]})["notify_service"] == "")

    print(f"NOTIFYPHONE PASS={common.PASS} FAIL={common.FAIL}")


asyncio.run(run())
