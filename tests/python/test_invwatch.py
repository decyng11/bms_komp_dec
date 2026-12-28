"""Zmiany w falowniku poza EMS: odróżnianie od własnych zapisów, zwłoka, jedna wiadomość, przywracanie tylko bezpiecznych ustawień, oprogramowanie, restart."""
import asyncio, types
from datetime import datetime, timedelta, timezone
import common
from common import build, check, stubs
from custom_components.bms_komp_dec import invwatch as W

W.callback = lambda f: f
T0 = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)

def env():
    hass, c, opt, rt = build(); S = hass.states
    c.config["notify_service"] = "notify.mobile_app_tel"; S.set("switch.bms_notifications_enabled", "on")
    vals = {"select.inverter_work_mode": ("Zero Export To Load", {"options": ["Selling First", "Zero Export To Load"]}), "select.inverter_time_of_use": ("Week", {"options": ["Week", "Disabled"]}),
            "number.inverter_battery_max_charging_current": ("100", {"min": 0, "max": 185}), "number.inverter_export_surplus_power": ("9700", {}), "number.inverter_program_1_soc": ("20", {"friendly_name": "Inverter Program 1 SOC"}),
            "time.inverter_program_2_time": ("05:00:00", {}), "select.inverter_program_1_charging": ("Disabled", {"options": ["Disabled", "Grid"]}), "number.inverter_grid_voltage_protection_high": ("253", {}),
            "switch.inverter_battery_grid_charging": ("on", {}), "sensor.inverter_device_control_board_firmware_version": ("1174", {}), "sensor.inverter_battery_1_software_version": ("5", {}),
            "number.bms_soc_min": ("10", {}), "number.inny_termostat": ("21", {})}
    for e, (v, a) in vals.items(): S.set(e, v, a)
    lis = []; hass.bus = types.SimpleNamespace(async_listen=lambda ev, fn: (lis.append((ev, fn)), lambda: None)[1])
    rt.inv_watch.start(); own = lambda dom, eid: lis[0][1](types.SimpleNamespace(data={"domain": dom, "service": "x", "service_data": {"entity_id": eid}}))
    orig = hass.services.async_call
    async def call(d, s, data, **k): own(d, data.get("entity_id")); await orig(d, s, data)
    hass.services.async_call = call
    return hass, S, rt, rt.inv_watch, own

clock = {"t": T0}
W.dt_util = types.SimpleNamespace(now=lambda: clock["t"])
async def go(w, minutes, step=30):
    end = clock["t"] + timedelta(minutes=minutes)
    while clock["t"] < end: clock["t"] += timedelta(seconds=step); await w.tick(clock["t"])
push = lambda h: [c[2] for c in h.services.calls if c[0] == "notify"]

async def run():
    hass, S, rt, w, own = env(); await go(w, 1)
    st = rt.state["inv_watch"]
    check("śledzone tylko ustawienia falownika (bez encji EMS i obcych)", set(st["vals"]) >= {"number.inverter_program_1_soc", "time.inverter_program_2_time"} and not any("bms_" in e or "termostat" in e for e in st["vals"]), st["vals"])
    own("number", "number.inverter_program_1_soc"); S.set("number.inverter_program_1_soc", "30", {}); await go(w, 15)
    check("zapis z Home Assistanta nie jest zgłaszany", not push(hass) and not w.pending() and st["vals"]["number.inverter_program_1_soc"] == "30")
    S.set("number.inverter_program_1_soc", "65535", {}); await go(w, 1); S.set("number.inverter_program_1_soc", "30.0", {}); await go(w, 10)
    check("chwilowy błędny odczyt nie jest zgłaszany", not push(hass) and not st["open"])
    S.set("number.inverter_program_1_soc", "unavailable", {}); await go(w, 10); S.set("number.inverter_program_1_soc", "30", {}); await go(w, 5)
    check("brak łączności to nie zmiana", not push(hass))

    # ktoś zmienia trzy rzeczy na ekranie w ciągu 4 minut
    S.set("number.inverter_program_1_soc", "80", {"friendly_name": "Inverter Program 1 SOC"}); await go(w, 2); S.set("time.inverter_program_2_time", "06:30:00", {}); await go(w, 2); S.set("number.inverter_grid_voltage_protection_high", "260", {}); await go(w, 2)
    S.set("number.moj_program_3_soc", "1", {"friendly_name": "Rezerwa wieczorna"})
    check("nazwy: polska dla znanych ustawień, własna nazwa użytkownika ma pierwszeństwo", w.name("time.inverter_program_2_time") == "Godzina programu 2" and w.name("number.moj_program_3_soc") == "Rezerwa wieczorna", (w.name("time.inverter_program_2_time"), w.name("number.moj_program_3_soc")))
    check("w trakcie zmian cisza", not push(hass))
    await go(w, 3); p = push(hass)
    check("jedna wiadomość z kompletem zmian i przyciskami", len(p) == 1 and "SOC programu 1: 30 → 80" in p[0]["message"] and "05:00 → 06:30" in p[0]["message"] and [a["title"] for a in p[0]["data"]["actions"]] == ["Przywróć", "Zostaw"], p)
    b = w.banner(); check("baner: 3 zmiany, 2 do przywrócenia", b["n"] == 3 and b["can"] == 2, b)
    await go(w, 60); check("bez powtórek", len(push(hass)) == 1)
    hass.services.calls.clear(); text = await w.decide(True); wr = [(c[1], c[2]["entity_id"], c[2].get("value", c[2].get("time"))) for c in hass.services.calls if c[0] in ("number", "time", "select", "switch")]
    check("przywrócone dokładnie dwa bezpieczne ustawienia", sorted(wr) == [("set_value", "number.inverter_program_1_soc", 30.0), ("set_value", "time.inverter_program_2_time", "05:00:00")], wr)
    check("zabezpieczenia sieci nie ruszone, nowa wartość przyjęta", st["vals"]["number.inverter_grid_voltage_protection_high"] == "260" and not w.pending(), text)
    hist = [h["what"] for h in w.view()["history"]]; check("historia", hist.count("zmiana poza EMS") == 3 and hist.count("przywrócono") == 2 and hist.count("zostawiono") == 1, hist)
    await go(w, 20); check("po przywróceniu spokój", not w.pending() and not push(hass))

    # niebezpieczne „przywracanie”
    S.set("select.inverter_work_mode", "Selling First", {"options": ["Selling First", "Zero Export To Load"]}); await go(w, 5)
    check("włączona ręcznie sprzedaż: da się wrócić do zera", w.pending()[0]["why_not"] is None, w.pending())
    await w.decide(False); check("Zostaw: nic nie zapisano, wartość przyjęta", st["vals"]["select.inverter_work_mode"] == "Selling First" and not w.pending())
    S.set("select.inverter_work_mode", "Zero Export To Load", {"options": ["Selling First", "Zero Export To Load"]}); S.set("select.inverter_time_of_use", "Week", {"options": ["Week", "Disabled"]}); await go(w, 5)
    check("nie wracamy do sprzedaży", "sprzedaż" in w.pending()[0]["why_not"], w.pending()); await w.decide(True)
    check("why_not: ładowanie z sieci poza planem, prąd 0, wartość nieznana", all(w.why_not(e, v) for e, v in (("select.inverter_time_of_use", "Disabled"), ("number.inverter_battery_max_charging_current", 0), ("number.inverter_program_1_soc", "unknown"), ("switch.inverter_power", "on"))))
    check("falownik niedostępny → pominięte, nie wyjątek", (S.set("number.inverter_program_1_soc", "unavailable", {}), await w.apply({"number.inverter_program_1_soc": "20", "number.obce": "1"}, "test"))[1]["done"] == [])

    # pomiar wystawiony przez profil falownika jako pole do edycji (współczynnik mocy) to nie ustawienie
    hass, S, rt, w, own = env(); pf = "number.inverter_grid_power_factor"; S.set(pf, "56.3", {})
    rt.state["inv_watch"] = {"vals": {pf: "56.3"}, "open": {pf: {"from": "56.3", "to": "76.1", "ts": T0.timestamp(), "told": True}}}
    await go(w, 1); check("stary fałszywy alarm o współczynniku mocy znika z panelu", not w.pending() and w.banner() is None, w.pending())
    S.set(pf, "76.1", {}); await go(w, 10); check("współczynnik mocy nie daje powiadomienia", not w.pending() and not push(hass), push(hass))
    S.set("number.inverter_export_surplus_power", "5000", {}); await go(w, 10); check("prawdziwa zmiana nadal zgłaszana", len(w.pending()) == 1 and len(push(hass)) == 1, w.pending())

    # nieudany zapis zostaje do ponowienia
    hass, S, rt, w, own = env(); await go(w, 1); S.set("number.inverter_program_1_soc", "55", {}); await go(w, 5)
    real = hass.services.async_call
    async def boom(d, s, data, **k):
        if d == "number": raise RuntimeError("zapis wyłączony")
        await real(d, s, data)
    hass.services.async_call = boom; text = await w.decide(True)
    check("nieudany zapis: powód i zostaje do ponowienia", "zapis wyłączony" in text and len(w.pending()) == 1, text)

    # restart: encje sterowane przez EMS nie są zgłaszane, inne tak
    hass, S, rt, w, own = env(); await go(w, 1); saved = rt.state["inv_watch"]
    hass, S, rt, w, own = env(); rt.state["inv_watch"] = saved
    S.set("number.inverter_battery_max_charging_current", "0", {}); S.set("number.inverter_program_1_soc", "90", {}); await go(w, 6)
    check("po restarcie: zmiana z czasu przerwy zgłoszona, encja sterowana przez EMS nie", [x["eid"] for x in w.pending()] == ["number.inverter_program_1_soc"], w.pending())

    # nieudany zapis i restart nie mogą po cichu skasować pytania
    hass, S, rt, w, own = env(); await go(w, 1); S.set("number.inverter_battery_max_charging_current", "70", {}); await go(w, 5)
    own("number", "number.inverter_battery_max_charging_current"); await go(w, 3)
    check("nieudana próba zapisu nie kasuje pytania", len(w.pending()) == 1, w.pending())
    saved = rt.state["inv_watch"]; val = S.get("number.inverter_battery_max_charging_current").state
    hass, S, rt, w, own = env(); rt.state["inv_watch"] = saved; S.set("number.inverter_battery_max_charging_current", val, {}); await go(w, 3)
    check("pytanie sprzed restartu zostaje, także dla encji sterowanej przez EMS", len(w.pending()) == 1, w.pending())

    # oprogramowanie
    hass, S, rt, w, own = env(); await go(w, 1); S.set("sensor.inverter_device_control_board_firmware_version", "0", {}); await go(w, 15); check("wersja 0 przy starcie falownika ignorowana", not push(hass))
    S.set("sensor.inverter_battery_1_software_version", "6", {}); S.set("sensor.inverter_device_control_board_firmware_version", "1180", {}); S.set("number.inverter_program_1_soc", "15", {}); await go(w, 2)
    S.set("select.inverter_work_mode", "Tryb X", {"options": ["Tryb X"]}); await go(w, 15); p = push(hass)
    fwm = [x for x in p if "oprogramowanie" in x["title"]]
    check("nowe oprogramowanie: jedna wiadomość z wersjami i sprawdzeniem sterowania", len(fwm) == 1 and "1174 → 1180" in fwm[0]["message"] and "sterowanie może nie działać" in fwm[0]["message"], p)
    check("bateria nie jest falownikiem", "software" not in str(p)); n = len(p); await go(w, 60); check("wersja zgłoszona raz", len(push(hass)) == n)
    check("7 dni bez decyzji → przyjęte", (clock.update(t=clock["t"] + timedelta(days=8)), await w.tick(clock["t"]), not w.pending())[2])
    check("kopia: tylko ustawienia, które umiemy przywrócić", "number.inverter_program_1_soc" in w.snapshot() and "number.inverter_grid_voltage_protection_high" not in w.snapshot(), w.snapshot())

asyncio.run(run())
print(f"INVWATCH PASS={common.PASS} FAIL={common.FAIL}"); raise SystemExit(1 if common.FAIL else 0)
