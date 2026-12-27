"""Przyciski w powiadomieniach: zatwierdzenie/odrzucenie planu z telefonu, uprawnienia, jednorazowość, nieaktualny plan, inne usługi bez przycisków."""
import asyncio, types
import common
from common import build, check, stubs
from custom_components.bms_komp_dec import automation as A, phoneactions as P, inbox

P.callback = lambda f: f
EV = lambda a, uid=None: types.SimpleNamespace(data={"action": a}, context=types.SimpleNamespace(user_id=uid))

def sent(h): return [c for c in h.services.calls if c[0] == "notify"]

async def run():
    hass, c, opt, rt = build()
    c.config["notify_service"] = "notify.mobile_app_tel"
    async def _u(uid): return types.SimpleNamespace(is_admin=(uid == "admin"))
    hass.auth = types.SimpleNamespace(async_get_user=_u)
    hass.states.set("switch.bms_notifications_enabled", "on"); hass.states.set("switch.bms_auto_apply", "off")
    keys = {"start_grid_charge": "23:00", "stop_grid_charge": "02:00"}
    for k, v in keys.items(): hass.states.set(f"time.bms_{k}", v + ":00")
    props = {"start_grid_charge": {"label": "Start", "current": "23:00", "proposed": "22:00", "confidence": "low"},
             "stop_grid_charge": {"label": "Stop", "current": "02:00", "proposed": "05:00", "confidence": "low"},
             "bateria_sprzedaz_start": {"skip": True, "reason": "x"}, "bateria_sprzedaz_stop": {"skip": True, "reason": "x"}}
    class Opt:
        async def suggest(self): return {"proposals": props}
    rt.plan = lambda: {"proposals": props}
    listeners = []; hass.bus = types.SimpleNamespace(async_listen=lambda ev, fn: (listeners.append((ev, fn)), lambda: listeners.clear())[1], async_fire=lambda *a, **k: None)
    tasks = []; hass.async_create_task = lambda coro, *a, **k: tasks.append(asyncio.ensure_future(coro)) or tasks[-1]
    stop = rt.phone_actions.start()
    check("nasłuch zdarzeń aplikacji", listeners and listeners[0][0] == P.EVENT)
    async def tap(a, uid="admin"):
        listeners[0][1](EV(a, uid)); await asyncio.gather(*tasks); tasks.clear()

    async def ask():
        hass.services.calls.clear(); await A.async_daily_suggest(rt, hass, Opt())
        s = sent(hass); return s[-1] if s else None
    n = await ask(); d = n[2] if n else {}
    acts = (d.get("data") or {}).get("actions") or []
    check("domyślnie idzie na telefon z dwoma przyciskami", len(acts) == 2 and [a["title"] for a in acts] == ["Zatwierdź", "Odrzuć"] and all(a["authenticationRequired"] for a in acts), n)
    yes, no = (a["action"] for a in acts)
    times = lambda: {k: hass.states.get(f"time.bms_{k}").state[:5] for k in keys}

    hass.services.calls.clear(); await tap(yes, "domownik")
    check("nie administrator: nic się nie zmienia, telefon dostaje powód", times() == keys and "administrator" in sent(hass)[-1][2]["message"], sent(hass))
    calls = lambda: [(x[1], x[2]["entity_id"], x[2].get("time")) for x in hass.services.calls if x[0] == "time"]
    hass.services.calls.clear(); await tap(yes)
    check("Zatwierdź: zapisane obie godziny mimo niskiej pewności (świadoma zgoda)", sorted(x[2] for x in calls()) == ["05:00:00", "22:00:00"], calls())
    check("odpowiedź podmienia powiadomienie (ten sam tag)", sent(hass)[-1][2]["data"]["tag"] == d["data"]["tag"] and "Zatwierdzono" in sent(hass)[-1][2]["message"], sent(hass)[-1])
    check("da się cofnąć", rt.state.get("last_applied") == keys, rt.state.get("last_applied"))
    check("zestawów sprzedaży nie ruszamy", not [x for x in hass.services.calls if x[0] == "switch" and "sprzedaz" in str(x[2])])
    hass.services.calls.clear(); await tap(yes)
    check("drugie dotknięcie nic nie robi", not calls() and "nieaktualna" in sent(hass)[-1][2]["message"], hass.services.calls)

    for k, v in keys.items(): hass.states.set(f"time.bms_{k}", v + ":00")
    n = await ask(); yes = n[2]["data"]["actions"][0]["action"]; props["stop_grid_charge"] = {**props["stop_grid_charge"], "proposed": "04:00"}
    hass.services.calls.clear(); await tap(yes)
    check("plan się przeliczył → nic nie zapisujemy", not calls() and "przeliczył" in sent(hass)[-1][2]["message"], sent(hass))
    n1 = await ask(); n2 = await ask()
    hass.services.calls.clear(); await tap(n1[2]["data"]["actions"][0]["action"])
    check("nowsze powiadomienie unieważnia przyciski starszego", not calls())
    await tap(n2[2]["data"]["actions"][1]["action"])
    check("Odrzuć: propozycje zapamiętane jako odrzucone", inbox.is_rejected(rt.state, "start_grid_charge", "22:00") and inbox.is_rejected(rt.state, "stop_grid_charge", "04:00") and not calls(), rt.state.get("rejected_props"))
    check("po odrzuceniu ta sama propozycja nie wraca na telefon", await ask() is None)
    rt.state["rejected_props"] = {}
    n = await ask(); rt.state["phone_actions"] = {k: {**v, "exp": 1} for k, v in rt.state["phone_actions"].items()}
    hass.services.calls.clear(); await tap(n[2]["data"]["actions"][0]["action"]); check("po czasie przycisk nie działa", not calls())
    await tap("EMSKD_zzz_Y"); await tap("INNA_APKA"); check("obce i zmyślone przyciski bez skutku", not calls())

    # trwa ładowanie z sieci → bezpiecznie odmawia i mówi czemu
    n = await ask(); rt.grid_charging_on = lambda: True; hass.services.calls.clear(); await tap(n[2]["data"]["actions"][0]["action"])
    check("trwa ładowanie z sieci: wstrzymane z powodem", not calls() and "trwa ładowanie z sieci" in sent(hass)[-1][2]["message"], sent(hass)); rt.grid_charging_on = lambda: False

    # inne kanały: bez pola data
    c.config["notify_service"] = "notify.facebook_text"; n = await ask()
    check("CallMeBot i inne: sama treść, bez przycisków", n and "data" not in n[2], n)
    # auto-stosowanie włączone: nikt nie pyta
    c.config["notify_service"] = "notify.mobile_app_tel"; hass.states.set("switch.bms_auto_apply", "on"); n = await ask()
    check("przy auto-stosowaniu telefon nie pyta o zgodę", not any((x[2].get("data") or {}).get("actions") for x in sent(hass)), sent(hass))
    # wyłączenia prądu
    seen = []; rt.outage_watch = types.SimpleNamespace(decide=lambda k, a: seen.append((k, a)), tick=lambda *a, **k: asyncio.sleep(0))
    hass.services.calls.clear(); await rt.monitor.notifier.send("planned_outage", "Wyłączenie", "x", key="planned_outage:1", ask={"act": "outage", "data": {"key": "k1"}, "yes": "Przygotuj baterię", "no": "Nie trzeba"})
    a = sent(hass)[-1][2]["data"]["actions"]; await tap(a[0]["action"]); check("wyłączenie prądu: zgoda z telefonu", seen == [("k1", True)] and a[0]["title"] == "Przygotuj baterię", (seen, a))
    stop(); check("wyrejestrowanie nasłuchu", not listeners)

asyncio.run(run())
print(f"PHONE-ACTIONS PASS={common.PASS} FAIL={common.FAIL}"); raise SystemExit(1 if common.FAIL else 0)
