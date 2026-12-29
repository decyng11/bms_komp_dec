"""Łącznik z chmurą: co wolno serwerowi, czego nie widać z zewnątrz, adres; bezpieczna podmiana wersji (selfupdate)."""
import asyncio, hashlib, io, json, pathlib, sys, tempfile, types, zipfile
import common
from common import build, check

def install_er(hass, rows):
    """Rejestr encji: (encja, integracja, urządzenie)."""
    ents = {e: types.SimpleNamespace(entity_id=e, platform=p, device_id=d, translation_key=None, name=None, disabled_by=None, config_entry_id=p) for e, p, d in rows}
    sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda h: types.SimpleNamespace(entities=ents, async_get=ents.get)
import datetime as _dt
_m = types.ModuleType("homeassistant.helpers.aiohttp_client"); _m.async_get_clientsession = lambda hass: None
sys.modules.setdefault("homeassistant.helpers.aiohttp_client", _m)
if not hasattr(sys.modules["homeassistant.core"], "Context"): sys.modules["homeassistant.core"].Context = lambda user_id=None: types.SimpleNamespace(id="c", user_id=user_id)
import stubs
_t = _dt.datetime(2026, 12, 26, tzinfo=_dt.timezone.utc)
stubs.State.last_changed = stubs.State.last_updated = _t; stubs.State.context = types.SimpleNamespace(id="c")
class _Store:
    def __init__(self, *a, **k): pass
    async def async_load(self): return None
    async def async_save(self, d): pass
from custom_components.bms_komp_dec import cloud as C, selfupdate as U
C.Store = _Store

class Entry:
    def __init__(self, eid, data, options=None): self.entry_id, self.data, self.options, self.title = eid, data, options or {}, eid

def link(pi=False):
    hass, c, opt, rt = build(); hass.data = {C.DOMAIN: {"e1": types.SimpleNamespace(runtime=rt)}}
    if pi: hass.data["ems_local"] = {"port": 1, "token": "x", "build": 1}
    entries = [Entry("e1", {"soc": "sensor.inverter_battery", "price_buy_entity": "sensor.cena", "x": "lock.drzwi"}), Entry("i1", {"kind": "inverter"}, {"host": "1.2.3.4", "allow_write": False})]
    hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: entries, async_update_entry=lambda e, options=None: setattr(e, "options", options))
    S = hass.states
    for e, v in (("sensor.inverter_battery", "50"), ("number.inverter_program_1_soc", "20"), ("sensor.cena", "0.8"), ("lock.drzwi", "locked"), ("person.jan", "home"), ("sensor.telefon_jana", "55"),
                 ("alarm_control_panel.dom", "armed"), ("weather.dom", "sunny"), ("sensor.bms_plan_view", "ok"), ("switch.bojler", "off"), ("switch.brama", "off")): S.set(e, v, {})
    rt.devices.devices = [{"id": "b", "switch": "switch.bojler"}]
    install_er(hass, [("sensor.inverter_battery", "solarman", "d1"), ("number.inverter_program_1_soc", "solarman", "d1"), ("sensor.cena", "pstryk", "d2"), ("sensor.bms_plan_view", C.DOMAIN, None),
                      ("lock.drzwi", "nuki", "d3"), ("sensor.telefon_jana", "mobile_app", "d4"), ("switch.brama", "mqtt", "d5"), ("switch.bojler", "mqtt", "d6"), ("person.jan", "person", None)])
    rt.inv_watch._anchor = lambda: "sensor.inverter_battery"
    return hass, rt, C.CloudLink(hass)

def refused(l, m):
    try: l._check_ws(m); return ""
    except C.Refused as e: return str(e)
svc = lambda d, s, data=None, target=None: {"type": "call_service", "domain": d, "service": s, "service_data": data or {}, **({"target": target} if target else {})}

async def run():
    hass, rt, l = link(); v = l.visible()
    check("widać EMS, falownik, encje z ustawień, urządzenia EMS i pogodę", v == {"sensor.inverter_battery", "number.inverter_program_1_soc", "sensor.cena", "sensor.bms_plan_view", "weather.dom", "switch.bojler"}, v)
    ok = [svc(C.DOMAIN, "records_get"), svc(C.DOMAIN, "devices_set", {"devices": [{"id": "b", "switch": "switch.bojler", "power": "sensor.nie_ma"}]}), {"type": "frontend/set_user_data", "key": "bms_komp_dec_look", "value": 1}, svc("number", "set_value", {"entity_id": "number.inverter_program_1_soc", "value": 5}), svc("switch", "turn_on", {"entity_id": "switch.bojler"}), svc("weather", "get_forecasts", {"entity_id": "weather.dom"}),
          {"type": "history/history_during_period", "entity_ids": ["sensor.cena"]}, {"type": "bms_komp_dec/pge_status"}, {"type": "recorder/statistics_during_period", "statistic_ids": ["test:siec"]}]
    check("polecenia panelu przechodzą", not any(refused(l, m) for m in ok), [refused(l, m) for m in ok])
    no = [svc("lock", "unlock", {"entity_id": "lock.drzwi"}), svc("switch", "turn_on", {"entity_id": "switch.brama"}), svc("switch", "turn_on", {"entity_id": ["switch.bojler", "switch.brama"]}), svc("switch", "turn_on", {"entity_id": "all"}),
          svc("switch", "turn_on", {}, {"area_id": "dom"}), svc("switch", "turn_on", {"entity_id": "switch.bojler", "area_id": "dom"}), svc("switch", "turn_on"), svc("number", "set_value", {"entity_id": "switch.bojler"}), svc("homeassistant", "restart"), svc("shell_command", "x"),
          svc("script", "turn_on", {"entity_id": "script.x"}), svc(C.DOMAIN, "cloud_unpair"), svc(C.DOMAIN, "cloud_pair"), svc(C.DOMAIN, "cloud_update"), svc(C.DOMAIN, "backup_make", {"parts": ["secrets"]}), svc(C.DOMAIN, "backup_restore", {"parts": ["energy", "secrets"]}),
          {"type": "auth/long_lived_access_token"}, {"type": "config_entries/get"}, {"type": "get_states"}, {"type": "history/history_during_period", "entity_ids": ["person.jan"]}, {"type": "config/entity_registry/get", "entity_id": "lock.drzwi"},
          svc(C.DOMAIN, "devices_set", {"devices": [{"id": "x", "switch": "switch.brama"}]}), svc(C.DOMAIN, "devices_discover"), svc(C.DOMAIN, "backup_restore", {"parts": ["config"]}), {"type": "frontend/set_user_data", "key": "core", "value": 1},
          {"type": "bms_komp_dec/pge_x; drop"}, "tekst", None, {"type": "call_service", "domain": "switch", "service": "turn_on", "service_data": ["x"]}]
    check("reszta odmówiona", all(refused(l, m) for m in no), [m for m in no if not refused(l, m)])
    m = svc(C.DOMAIN, "batteries", {"op": "live"}); check("baterie BMS przez chmurę: odczyt i kabel tak, urządzenia Home Assistanta nie", not refused(l, m) and m["service_data"]["cloud"] is True
          and not refused(l, svc(C.DOMAIN, "batteries", {"op": "scan", "src": "cable"})) and "tylko w domu" in refused(l, svc(C.DOMAIN, "batteries", {"op": "scan", "src": "ha"})) and refused(l, svc(C.DOMAIN, "batteries", {"op": "probe", "src": "ha", "device_id": "d2"})))
    D = lambda x: svc(C.DOMAIN, "devices_set", {"devices": [{"id": "x", "switch_eid": x}]})
    sly = [D(x) for x in (" switch.brama", "Switch.Brama", "switch.bojler,switch.brama", "switch.brama" + " " * 30000, "\tswitch.brama\n", {"switch.brama": 1}, '{"a":"switch.brama"}', [[[[[[[[[[["switch.brama"]]]]]]]]]]])] + [
           svc(C.DOMAIN, "settings_import", {"data": json.dumps({"x": "switch.brama"}), "apply": True}), svc(C.DOMAIN, "fleet_set", {"cfg": {"ups_eid": "SWITCH.BRAMA"}})]
    check("obca encja ukryta w poleceniu też odmówiona", all(refused(l, m) for m in sly), [i for i, m in enumerate(sly) if not refused(l, m)])
    import base64
    from custom_components.bms_komp_dec import backup as BK
    hass.async_add_executor_job = getattr(hass, "async_add_executor_job", None) or (lambda f, *a: asyncio.sleep(0, f(*a)))
    async def restore(parts, want=("settings",)):
        m = svc(C.DOMAIN, "backup_restore", {"parts": list(want), "data": base64.b64encode(BK.pack(parts, "x")).decode()})
        l._check_ws(m)
        try: await l._check_backup(m); return ""
        except (C.Refused, ValueError) as e: return str(e)
    evil = await restore({"settings": {"state": {"fleet": {"inverters": [{"relay": "switch.brama"}]}}}})
    fine = await restore({"settings": {"state": {"fleet": {"inverters": [{"relay": "switch.bojler"}]}}}, "energy": {}})
    broken = svc(C.DOMAIN, "backup_restore", {"parts": ["settings"], "data": "zzz"})
    try: await l._check_backup(broken); b2 = ""
    except ValueError as e: b2 = str(e)
    check("kopia z obcym urządzeniem nie przejdzie przez chmurę, własna tak", "spoza EMS" in evil and fine == "" and "uszkodzony" in b2, (evil, fine, b2))
    snap = l._snapshot(); check("zrzut stanów bez zamków, osób i telefonów", not any(x in json.dumps(snap, default=str) for x in ("lock.drzwi", "person.jan", "telefon_jana", "alarm_control_panel")), list(snap["states"]))
    try: await l._local("POST", "update", {}); bad = False
    except C.Refused: bad = True
    check("wgranie kodu i przywrócenie kopii z hasłami tylko lokalnie", bad and not {"update", "restore", "setup", "login", "release_settings", "backup", "tunnel"} & C.PI_PATHS)

    # zapis do falownika w Home Assistant: potwierdzenie i ślad
    e = hass.config_entries.async_entries()[1]
    try: await l._ha_write({"allow": True}); bad = False
    except ValueError: bad = True
    await l._ha_write({"allow": True, "confirm": True}); on = e.options["allow_write"]; await l._ha_write({"allow": False})
    check("zapis: bez potwierdzenia odmowa, z potwierdzeniem włącza, wyłączenie od razu", bad and on is True and e.options == {"host": "1.2.3.4", "allow_write": False}, e.options)
    async def user(uid): return types.SimpleNamespace(id=uid, is_active=True, is_admin=uid == "admin")
    hass.auth = types.SimpleNamespace(async_get_user=user); l.cfg["user"] = "gosc"
    try: await l._ha_user(); bad = False
    except C.Refused: bad = True
    l.cfg["user"] = "admin"; check("odebranie uprawnień administratora zamyka zdalne polecenia", bad and (await l._ha_user()).id == "admin")

    # adres
    good = {"ems.dom.pl": "https://ems.dom.pl", "https://ems.dom.pl/": "https://ems.dom.pl", "http://192.168.1.5:8090": "http://192.168.1.5:8090", "http://ems.local": "http://ems.local"}
    check("adres chmury: poprawne", all(C.check_url(a) == b for a, b in good.items()), {a: C.check_url(a) for a in good})
    def fails(u):
        try: C.check_url(u); return False
        except ValueError: return True
    check("domyślny serwer", C.CLOUD_URL == C.check_url(C.CLOUD_URL) == "https://decspec.eu")
    check("adres chmury: http w internecie, ścieżka, hasło w adresie i śmieci odrzucone", all(fails(u) for u in ("http://ems.dom.pl", "https://a.pl/x", "https://u:p@a.pl", "ftp://a.pl", "", "javascript:x", "https://a.pl?x=1")))

    # wydania: przypomnienie raz, zły rodzaj ignorowany, klucz zapamiętany
    sent = []
    async def send(kind, title, msg, **k): sent.append((kind, title)); return True
    rt.monitor.notifier.send = send
    await l._offer({"kind": "ha", "version": "99.0.0", "build": 5, "notes": "x"}); await l._offer({"kind": "ha", "version": "99.0.0", "build": 5})
    check("nowa wersja: jedno powiadomienie", sent == [("update_available", "⬆ EMS: nowa wersja 99.0.0")], sent)
    await l._offer({"kind": "pi", "version": "100.0", "build": 9}); check("paczka dla innego urządzenia ignorowana", l.release is None)
    await l._offer({"kind": "ha", "version": "0.0.1", "build": 9}); check("starsza wersja nie jest nowością", not l.newer(l.release) and l.view()["release"] is None)
    try: await l.install(); bad = False
    except ValueError: bad = True
    check("nie instaluje starszej", bad)

    # historia: luka uzupełniana z lokalnej bazy
    l.cfg.update(id="x", owner="a"); got = []
    async def acked(d): got.append(d)
    l._acked = acked; now = 1_800_000_000.0
    async def stats(eid, a, b): return {eid: [{"start": a // 3600 * 3600 + 3600 * i, "mean": 1.0 + i, "state": 5.0} for i in range(3)]}
    async def states(eid, a, b): return [(now - 1500, "10"), (now - 900, "unavailable"), (now - 300, "20")]
    l._local_stats, l._local_states = stats, states
    await l._backfill("sensor.inverter_battery", now - 20 * 86400, now); rows = got[0]["r"]
    check("dosyłanie: dane godzinowe i punkty co 5 minut, przerwa bez punktów", len([r for r in rows if r[1] < now - 9 * 86400]) == 3 and [r[2] for r in rows if r[1] > now - 86400] == [10.0, 20.0, 20.0], rows)
    check("same punkty 5-minutowe, tylko nowsze niż ostatni znany", all(r[1] % 300 == 0 for r in rows))

    # ------------------------------------------------------------ selfupdate
    def pack(files, **over):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for n, t in files.items(): z.writestr(n, t)
        blob = b.getvalue(); return {"kind": "ha", "version": "99.0.0", "build": 2, "file": "a.zip", "sha256": hashlib.sha256(blob).hexdigest(), **over}, blob
    files = {"bms_komp_dec/manifest.json": json.dumps({"domain": "bms_komp_dec", "version": "99.0.0"}), "bms_komp_dec/__init__.py": "X = 1\n", "bms_komp_dec/frontend/bms-panel.js": "1"}
    def bad_verify(m, b):
        try: U.verify(m, b); return False
        except ValueError: return True
    m, b = pack(files); U.verify(m, b)
    check("uszkodzona paczka, inny rodzaj i starsza wersja odrzucone", bad_verify(m, b + b"x") and bad_verify(*pack(files, kind="pi")) and bad_verify(*pack(files, version="0.0.1")))
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); here, new, old = d / "cc" / "bms_komp_dec", d / "nowa", d / "stara"; here.mkdir(parents=True); (here / "manifest.json").write_text('{"version":"1"}'); (here / "x.py").write_text("")
        def bad_unpack(f, **o):
            try: U.unpack(*pack(f, **o), new); return False
            except ValueError: return True
        check("uszkodzony plik Pythona, obca integracja, ucieczka z folderu i niezgodna wersja odrzucone", bad_unpack({**files, "bms_komp_dec/zly.py": "def ("}) and bad_unpack({**files, "bms_komp_dec/manifest.json": '{"domain":"inna","version":"99.0.0"}'})
              and bad_unpack({**files, "bms_komp_dec/../../ucieczka.py": "x=1"}) and bad_unpack({**files, "bms_komp_dec/manifest.json": '{"domain":"bms_komp_dec","version":"98"}'}) and not (d / "ucieczka.py").exists())
        check("odrzucona paczka nie rusza obecnej wersji", (here / "manifest.json").read_text() == '{"version":"1"}')
        U.unpack(m, b, new); U.swap(new, here, old)
        check("podmiana: nowa na miejscu, poprzednia zachowana", json.loads((here / "manifest.json").read_text())["version"] == "99.0.0" and not (here / "x.py").exists() and (old / "x.py").exists() and not new.exists())
        U.swap(new, here, old); check("brak przygotowanej wersji → nic się nie dzieje", (here / "__init__.py").exists() and (old / "x.py").exists())

async def notes():
    """Powiadomienia EMS w aplikacji na telefonie: te same zasady co telefon, także bez aplikacji Home Assistant."""
    hass, rt, l = link(); hass.data[C.DATA] = l; hass.states.set("switch.bms_notifications_enabled", "on"); out = []; N = rt.monitor.notifier; rt.cfg.pop("notify_service", None)
    async def wire(d): out.append(d)
    l._send = wire; l.online = True
    await N.send("battery_temp_high", "x", "y"); await asyncio.sleep(0); check("bez konta w chmurze nic nie wychodzi", not out and not l._notes)
    l.cfg["owner"] = "a***@x.pl"; await N.send("alarm", "🔴 EMS: alarm", "F56"); await asyncio.sleep(.01)
    check("alarm idzie do aplikacji, choć nie wybrano telefonu", len(out) == 1 and out[0]["t"] == "note" and out[0]["v"]["group"] == "Falownik" and out[0]["v"]["crit"] is True and out[0]["v"]["text"] == "F56", out)
    rt.state["notify_cfg"] = {"kinds": {"alarm": {"on": True, "phone": False, "cooldown": 0}, "comm_loss": {"on": False}}}; await N.send("alarm", "x", "y"); await N.send("comm_loss", "x", "y"); await asyncio.sleep(.01); check("rodzaj „tylko HA” i wyłączony nie idą", len(out) == 1, out)
    rt.state["notify_cfg"] = {}; hass.states.set("switch.bms_notifications_enabled", "off"); await N.send("grid_outage", "x", "y"); await asyncio.sleep(.01); check("główny wyłącznik działa", len(out) == 1, out)
    hass.states.set("switch.bms_notifications_enabled", "on"); l.online = False
    for i in range(30): l.note("alarm", "Falownik", f"n{i}", "", True)
    l._notes[0]["ts"] -= 4000; check("bez łączności czeka najwyżej 20", len(l._notes) == 20 and len(out) == 1)
    l.online = True; await l._send_notes(); check("po powrocie dosyła tylko świeże, po kolei", [x["v"]["title"] for x in out[1:]] == [f"n{i}" for i in range(11, 30)], out[1:])
    async def broken(d): raise ConnectionResetError
    l._send = broken; l.note("alarm", "Falownik", "z", "", True); await asyncio.sleep(.01); check("zerwane połączenie: powiadomienie zostaje do dosłania", [x["title"] for x in l._notes] == ["z"])

asyncio.run(run())
asyncio.run(notes())
print(f"CLOUD PASS={common.PASS} FAIL={common.FAIL}"); raise SystemExit(1 if common.FAIL else 0)
