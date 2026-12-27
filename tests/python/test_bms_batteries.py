"""Zakładka „Baterie BMS”, część w integracji: sprawdzenie i dodanie, praca w tle, ponowne łączenie, kWh dobowe i miesięczne, suma,
alarmy, encje z progiem zmiany, baterie z encji Home Assistanta, Gateway i Remote przez MQTT, zapis i odczyt po restarcie."""
import asyncio, importlib, json, sys, types, time
from datetime import datetime, timedelta, timezone
import common, stubs
from bms_sim import Bms, Bus
P = "custom_components.bms_komp_dec.bmsbat."
M = importlib.import_module(P + "manager"); S = importlib.import_module(P + "sample"); SRC = importlib.import_module(P + "sources"); ML = importlib.import_module(P + "mqttlink")
NC = importlib.import_module("custom_components.bms_komp_dec.notify_cfg")
ok = bad = 0
def check(name, cond, info=""):
    global ok, bad
    if cond: ok += 1
    else: bad += 1; print("FAIL", name, info)

DISK = {}
class MemStore:
    def __init__(self, hass, v, key, delay=60, **k): self.key = hass.pfx + key; self.version = v; self.src = None
    async def async_load(self): return json.loads(json.dumps(DISK.get(self.key)))
    def request_save(self, f): self.src = f
    async def async_save_now(self, d): DISK[self.key] = json.loads(json.dumps(d))
    def flush(self):
        if self.src: DISK[self.key] = json.loads(json.dumps(self.src()))
M.ThrottledStore = MemStore

class St:
    def __init__(self, eid, state, **a): self.entity_id, self.state, self.attributes = eid, str(state), a
class Hass:
    def __init__(self, pfx=""):
        self.pfx = pfx; self.data = {}; self.st = {}; self.config = types.SimpleNamespace(components=set())
        self.states = types.SimpleNamespace(get=lambda e: self.st.get(e)); self.config_entries = types.SimpleNamespace(async_entries=lambda d: self.entries); self.entries = []
    async def async_add_executor_job(self, f, *a): return f(*a)
class Notes:
    def __init__(self): self.sent = []
    def cfg(self): return NC.effective({})
    async def send(self, kind, title, msg, **k): self.sent.append((kind, title, msg, k.get("level"))); return True
class RT:
    def __init__(self, pfx=""):
        self.hass = Hass(pfx); self.monitor = types.SimpleNamespace(notifier=Notes()); self.log = types.SimpleNamespace(add=lambda *a, **k: None)
    def soc(self): return 71.0

async def until(fn, s=6.0):
    end = time.monotonic() + s
    while time.monotonic() < end:
        if fn(): return True
        await asyncio.sleep(0.02)
    return False
async def raises(coro, part=""):
    try: await coro
    except ValueError as e: return part in str(e)
    return False

def pure():
    s = S.clean({"voltage": 53.2, "current": -20, "soc": 60, "cells": [3.3, 3.31, 0, 0], "temps": [{"v": 25, "k": "cell"}, {"v": -200, "k": "cell"}, {"v": 40, "k": "mosfet"}], "cap_ah": 280})
    check("czyszczenie", s["power"] == -1064 and s["cells"] == [3.3, 3.31] and s["delta_mv"] == 10 and s["temp_max"] == 25 and s["temp_mos"] == 40 and s["remain_ah"] == 168, s)
    s = S.clean({"voltage": float("nan"), "current": "x", "soc": 140, "cells": [None, 3.2, float("inf")], "temps": "abc" and [], "problems": [{"k": "zzz", "level": "?"}, 5]})
    check("śmieci odrzucone", s["voltage"] is None and s["soc"] is None and s["problems"][0]["k"] == "unknown" and not S.usable(s), s)
    check("pojemność", S.capacity_kwh({"cap_ah": 280, "cells": [3.3] * 16}) == 14.34 and S.capacity_kwh({"cap_ah": 50, "cells": [4.0] * 13}) == 2.37 and S.capacity_kwh({"cap_ah": 280}, 10) == 10)
    def r(soc, p, cap, okk=True, tot=True): return {"ok": okk, "total": tot, "cap_kwh": cap, "s": {**S.clean({"voltage": 52, "current": p / 52, "power": p, "soc": soc, "cells": [3.25] * 16})}}
    t = S.combine([r(50, 1000, 10), r(80, -200, 5), r(10, 5, 5, False), r(0, 9000, 5, tot=False)])
    check("suma ważona", t["soc"] == 60 and t["power"] == 800 and t["cap_kwh"] == 15 and t["energy_kwh"] == 9 and t["n"] == 3 and t["live"] == 2 and t["soc_kind"] == "weighted", t)
    t = S.combine([r(50, 0, None), r(80, 0, 5)]); check("brak jednej pojemności: średnia", t["soc"] == 65 and t["soc_kind"] == "mean" and t["cap_kwh"] is None)
    for c, part in (({"src": "zzz"}, "sposób"), ({"src": "ble", "mac": "x"}, "adres"), ({"src": "ble", "mac": "aa:bb:cc:dd:ee:ff", "type": "../x"}, "rodzaj"), ({"src": "cable", "proto": "jbd", "port": "/etc/passwd"}, "port"),
                    ({"src": "cable", "proto": "jbd", "via": "tcp", "host": "8.8.8.8", "port": 502}, "adres"), ({"src": "cable", "proto": "jbd", "via": "tcp", "host": "127.0.0.1", "port": 502, "cloud": True}, "adres"),
                    ({"src": "cable", "proto": "jbd", "via": "tcp", "host": "dom.lan", "port": 502, "cloud": True}, "adres"), ({"src": "cable", "proto": "jk_pb", "port": "/dev/ttyUSB0", "addr": 99}, "Numer"),
                    ({"src": "ha", "device_id": "a b"}, "urządzenie"), ({"src": "mqtt", "gw": "X", "bid": "1"}, "drugiego"), ({"src": "cable", "proto": "jbd", "port": "/dev/ttyUSB0", "kwh": "abc"}, "Pojemność")):
        try: M.clean_cfg(c); check(f"zły wpis {c}", False)
        except ValueError as e: check(f"zły wpis {part}", part in str(e), e)

async def cable_part():
    rt = RT(); m = M.Manager(rt); await m.async_load(); await m.start()
    x = Bms("jbd"); bus = await Bus(x).pty(); y = Bms("seplos_v3", 1); bus2 = await Bus(y, baud=19200).pty()
    r = await m.op({"op": "probe", "src": "cable", "via": "serial", "port": bus.path, "proto": "jbd"})
    check("próba", r["ok"] and r["s"]["voltage"] == 15.6 and r["info"].get("model", "").startswith("JBD") and r["cfg"]["baud"] == 9600, r)
    check("bez sprawdzenia nie doda", await raises(m.op({"op": "add", "token": "x"}), "wygasło"))
    a = await m.op({"op": "add", "token": r["token"], "name": "  Garaż  ", "kwh": 5.12}); check("dodana", a["ok"])
    check("token jednorazowy", await raises(m.op({"op": "add", "token": r["token"]}), "wygasło"))
    check("odczyt w tle", await until(lambda: m.live()["bats"][0]["ok"]))
    check("ta sama drugi raz", await raises(m.op({"op": "probe", "src": "cable", "via": "serial", "port": bus.path, "proto": "jbd"}), "Garaż"))
    # wykrywanie rodzaju
    r = await m.op({"op": "probe", "src": "cable", "via": "serial", "port": bus2.path}); check("wykryty Seplos V3", r["ok"] and r["cfg"]["proto"] == "seplos_v3" and r["cfg"]["addr"] == 1 and r["cfg"]["baud"] == 19200, r)
    b = await m.op({"op": "add", "token": r["token"], "name": "Salon"})
    check("dwie na żywo", await until(lambda: m.live()["total"]["live"] == 2)); L = m.live()
    check("suma z pojemności", L["total"]["soc_kind"] == "weighted" and L["total"]["cap_kwh"] == round(5.12 + 14.34, 2), L["total"])
    check("SOC falownika do porównania", L["inv_soc"] == 71)
    json.dumps(L)
    # zerwanie i powrót
    gid = a["id"]; B = m.bats[gid]; x.mute = True; m.opts["poll"] = 3
    B._wake.set(); check("cisza: błąd po polsku", await until(lambda: B.fails >= 1, 8) and "nie odpowiada" in B.err, B.err)
    B.at -= 60; check("po 30 s brak połączenia", B.state == "lost" and m.live()["bats"][0]["ok"] is False)
    B.fails = 2; x.mute = False
    for _ in range(40):
        B._wake.set(); await asyncio.sleep(0.05)
        if B.ok: break
    check("sama wraca", B.ok and B.reconnects == 1 and B.fails == 0, (B.fails, B.reconnects))
    # przerwa
    await m.op({"op": "pause", "id": gid, "minutes": 10}); check("przerwa", await until(lambda: B.state == "paused" and B.src._drv is None)); await m.op({"op": "pause", "id": gid, "minutes": 0}); check("koniec przerwy", await until(lambda: B.ok and B.src._drv is not None))
    # edycja
    await m.op({"op": "edit", "id": gid, "name": "Piwnica", "kwh": 6}); check("zmiana nazwy bez zrywania", B.cfg["name"] == "Piwnica" and B.cap() == 6 and B.src._drv is not None)
    await m.op({"op": "edit", "id": gid, "on": False}); check("wyłączona", B.state == "off" and B.task is None); check("wyłączona zwalnia port", await until(lambda: B.src is None or B.src._drv is None))
    await m.op({"op": "edit", "id": gid, "on": True}); check("włączona", await until(lambda: B.ok))
    check("zły numer w edycji", await raises(m.op({"op": "edit", "id": b["id"], "addr": 99}), "Numer")); check("nieznana bateria", await raises(m.op({"op": "edit", "id": "zz"}), "Nie ma"))
    # falownik na kablu
    rt.hass.entries = [types.SimpleNamespace(data={}, options={"transport": "serial", "host": "/dev/ttyUSB7"}, title="Deye")]
    check("kabel falownika zajęty", await raises(m.op({"op": "probe", "src": "cable", "via": "serial", "port": "/dev/ttyUSB7", "proto": "jbd"}), "Deye"))
    m.store.flush(); m.hist_store.flush(); await m.shutdown(); check("po zamknięciu porty wolne", not m.links._all, m.links._all)
    # restart
    m2 = M.Manager(RT()); await m2.async_load(); check("po restarcie te same baterie", [b.cfg["name"] for b in m2.bats.values()] == ["Piwnica", "Salon"] and m2.gw_id == m.gw_id)
    await m2.start(); check("po restarcie czyta", await until(lambda: m2.live()["total"]["live"] == 2))
    await m2.op({"op": "remove", "id": gid}); check("usunięta", len(m2.bats) == 1 and gid not in m2.stats and len(DISK["bms_komp_dec_batteries"]["list"]) == 1); await m2.shutdown()
    await bus.stop(); await bus2.stop()
    # zepsuty plik
    DISK["bms_komp_dec_batteries"] = {"gw": 5, "opts": {"poll": 7, "share": "tak"}, "list": [{"id": "../x"}, 7, {"id": "abcd", "src": "ble", "mac": "AA:BB:CC:DD:EE:FF", "type": "jbd_bms"}], "stats": {"abcd": {"days": {"x": 1, "2026-01-01": [1]}, "tot": "z", "lo": ["a"]}}}
    m3 = M.Manager(RT()); await m3.async_load(); check("zepsuty zapis", list(m3.bats) == ["abcd"] and m3.opts["poll"] == 3 and m3.stats["abcd"]["tot"] == [0, 0]); DISK.clear()

async def stats_part():
    rt = RT(); m = M.Manager(rt); await m.async_load()
    m.bats["aaaa"] = b = M.Battery(m, "aaaa", M.clean_cfg({"src": "ble", "mac": "AA:BB:CC:DD:EE:FF", "type": "jikong_bms", "name": "A", "kwh": 10}))
    t0 = datetime(2026, 12, 31, 23, 0, tzinfo=timezone(timedelta(hours=1)))
    def smp(p, soc=50, d=10): return S.clean({"voltage": 52.0, "current": p / 52, "power": p, "soc": soc, "cells": [3.25, 3.25 + d / 1000, 3.251, 3.252], "temps": [{"v": 20, "k": "cell"}]})
    for i in range(0, 7201, 5): m.apply(b, smp(2000 if i < 3600 else -1000), t0 + timedelta(seconds=i), 1000.0 + i)
    st = m.stats["aaaa"]; days = sorted(st["days"])
    check("kWh dobowe przez północ i nowy rok", len(days) == 2 and abs(st["days"][days[0]][0] - 2) < 0.01 and abs(st["days"][days[1]][1] - 1) < 0.01 and st["days"][days[1]][0] < 0.01, st["days"])
    check("miesiące", abs(st["months"][days[0][:7]][0] - 2) < 0.01 and abs(st["months"][days[1][:7]][1] - 1) < 0.01); check("łącznie", abs(st["tot"][0] - 2) < 0.01 and abs(st["tot"][1] - 1) < 0.01)
    tot = list(st["tot"]); m.apply(b, smp(3000), t0 + timedelta(hours=4), 1000 + 14400); check("przerwy nie doliczamy", st["tot"] == tot)
    m.apply(b, smp(3000), t0 + timedelta(hours=4, seconds=5), 1000 + 14405); check("po przerwie liczy dalej", st["tot"][0] > tot[0])
    w = m.weak_cells("aaaa"); check("słabe ogniwo", w and w["lo"] == 1 and w["hi"] == 2 and w["hi_pct"] == 100, w)
    h = m.hist["aaaa"]; check("historia co 5 minut", len(h) == 26 and h[0][0] % 300 == 0 and h[1][2] == 2000, len(h))
    for i in range(3000): m.apply(b, smp(0), t0 + timedelta(minutes=5 * i), 1e6 + 300 * i)
    check("historia ograniczona", len(m.hist["aaaa"]) == M.HIST_N)
    for i in range(500): m.apply(b, smp(0), t0 + timedelta(days=i), 5e6 + 86400 * i)
    check("dni ograniczone, miesiące zostają", len(st["days"]) == M.DAYS_N and len(st["months"]) >= 2 and "2026-12" in st["months"])
    b.s, b.at, b.avg_p = smp(2000, 60), time.monotonic(), 2000.0; row = b.row()
    check("czas do pełna", m.eta(b, row) == {"to": "full", "h": 2.0}, m.eta(b, row)); b.avg_p = -3000.0; check("czas do pusta", m.eta(b, row) == {"to": "empty", "h": 2.0}); b.avg_p = 5.0; check("spoczynek", m.eta(b, row) is None)
    # alarmy
    N = rt.monitor.notifier.sent
    async def tick(sec):                                       # przesuwa początek trwania warunków wstecz
        for k in m._warn: m._warn[k] -= sec
        b.at = time.monotonic(); await m.tick(datetime.now())
    b.s = smp(0); await tick(0); check("bez alarmu cisza", not N)
    b.s = S.clean({**smp(0), "problems": [S.problem("cell_ov")]}); await tick(0); check("alarm od razu", [x[0] for x in N] == ["bms_alarm"] and "Za wysokie napięcie ogniwa" in N[0][1] and N[0][3] == "error", N); N.clear()
    b.s = S.clean({**smp(0), "problems": [S.problem("low_soc", "warn")]}); await tick(0); b.s = smp(0); await tick(0); N.clear()
    b.s = S.clean({**smp(0), "problems": [S.problem("low_soc", "warn")]}); await tick(0); check("ostrzeżenie dopiero po minucie", not N); await tick(61); check("ostrzeżenie", [x[0] for x in N] == ["bms_alarm"]); N.clear()
    b.s = smp(0, d=200); await tick(0); check("różnica: czeka", not N); await tick(301); check("różnica ogniw", [x[0] for x in N] == ["bms_delta"] and "200 mV" in N[0][2] and "ogniwo 2" in N[0][2], N); N.clear()
    b.s = S.clean({**smp(0), "temps": [{"v": 55, "k": "cell"}, {"v": 1, "k": "cell"}]}); await tick(0); await tick(301); check("gorąca i zimna", {x[0] for x in N} == {"bms_temp_high", "bms_temp_low"}, N); N.clear()
    b.s = smp(0); await tick(0); b.at = time.monotonic() - 1000; await m.tick(datetime.now()); m._warn["lost_aaaa"] -= 601; await m.tick(datetime.now()); check("brak połączenia po 10 min", [x[0] for x in N] == ["bms_lost"], N); N.clear()
    b.cfg["on"] = False; await m.tick(datetime.now()); check("wyłączona nie alarmuje", not N)

def dev_env(hass, ents, devs):
    er = types.ModuleType("homeassistant.helpers.entity_registry"); er.async_get = lambda h: types.SimpleNamespace(entities={e.entity_id: e for e in ents})
    dr = types.ModuleType("homeassistant.helpers.device_registry"); dr.async_get = lambda h: types.SimpleNamespace(async_get=lambda d: devs.get(d))
    H = sys.modules["homeassistant.helpers"]; H.entity_registry, H.device_registry = er, dr
    sys.modules["homeassistant.helpers.entity_registry"], sys.modules["homeassistant.helpers.device_registry"] = er, dr

async def ha_part():
    rt = RT(); h = rt.hass; ents = []; devs = {}
    def dev(did, name, rows, platform="esphome"):
        devs[did] = types.SimpleNamespace(name=name, name_by_user=None, manufacturer="X", model="Y")
        for eid, val, a in rows:
            h.st[eid] = St(eid, val, **a); ents.append(types.SimpleNamespace(entity_id=eid, device_id=did, platform=platform, disabled_by=None))
    V = lambda u, d=None: {"unit_of_measurement": u, **({"device_class": d} if d else {})}
    dev("jk", "JK ESPHome", [(f"sensor.jk_cell_voltage_{i}", 3.3 + i / 1000, V("V", "voltage")) for i in range(1, 17)] + [("sensor.jk_min_cell_voltage", 3.3, V("V")), ("sensor.jk_delta_cell_voltage", 0.015, V("V")), ("sensor.jk_total_voltage", 52.94, V("V", "voltage")),
        ("sensor.jk_current", -12.5, V("A", "current")), ("sensor.jk_power", -661.7, V("W", "power")), ("sensor.jk_charging_power", 0, V("W")), ("sensor.jk_discharging_power", 661.7, V("W")), ("sensor.jk_state_of_charge", 64, V("%", "battery")), ("sensor.jk_state_of_health", 99, V("%")),
        ("sensor.jk_power_tube_temperature", 31, V("°C")), ("sensor.jk_temperature_sensor_1", 22, V("°C")), ("sensor.jk_capacity_remaining", 179.2, V("Ah")), ("sensor.jk_full_charge_capacity", 280, V("Ah")), ("sensor.jk_charging_cycles", 41, V("")), ("sensor.jk_balancing_current", 0.4, V("A"))])
    dev("ble", "BMS BLE", [("sensor.smart_voltage", 13.3, V("V", "voltage")), ("sensor.smart_current", 4.2, V("A", "current")), ("sensor.smart_power", 55.9, V("W", "power")), ("sensor.smart_battery", 88, V("%", "battery")), ("sensor.smart_delta_voltage", 0.004, {**V("V"), "cell_voltages": [3.32, 3.324, 3.321, 3.322]}),
        ("sensor.smart_temperature", 71.6, V("°F", "temperature")), ("sensor.smart_cycles", 12, {}), ("binary_sensor.smart_problem", "on", {"device_class": "problem", "friendly_name": "Smart Problem"})], "bms_ble")
    dev("inv", "Deye", [("sensor.inverter_battery_voltage", 52.1, V("V", "voltage")), ("sensor.inverter_battery_current", 3, V("A", "current")), ("sensor.inverter_battery", 60, V("%", "battery")), ("sensor.inverter_battery_power", 156, V("W", "power"))], "solarman")
    dev("own", "EMS", [("sensor.bms_soc", 60, V("%", "battery"))], "bms_komp_dec"); dev_env(h, ents, devs)
    m = M.Manager(rt); await m.async_load(); r = await m.op({"op": "scan", "src": "ha"}); check("znalezione baterie, bez falownika", [x["device_id"] for x in r["rows"]] == ["ble", "jk"] and [x["cells"] for x in r["rows"]] == [4, 16], r)
    p = await m.op({"op": "probe", "src": "ha", "device_id": "jk"}); s = p["s"]
    check("JK z encji", p["ok"] and s["voltage"] == 52.94 and s["current"] == -12.5 and s["power"] == -662 and s["soc"] == 64 and s["soh"] == 99 and len(s["cells"]) == 16 and s["cap_ah"] == 280 and s["remain_ah"] == 179.2 and s["cycles"] == 41 and s["temp_max"] == 22 and s["temp_mos"] == 31, s)
    p = await m.op({"op": "probe", "src": "ha", "device_id": "ble"}); s = p["s"]; check("BMS BLE z encji", s["cells"] == [3.32, 3.324, 3.321, 3.322] and s["temp_max"] == 22 and s["problems"][0]["text"] == "Smart Problem" and s["cap_ah"] is None, s)
    p = await m.op({"op": "probe", "src": "ha", "device_id": "jk", "invert": True}); check("odwrócony znak", p["s"]["current"] == 12.5 and p["s"]["power"] == 662)
    for e in list(h.st):
        if e.startswith("sensor.jk_"): h.st[e].state = "unavailable"
    p = await m.op({"op": "probe", "src": "ha", "device_id": "jk"}); check("niedostępne encje", not p["ok"] and "niedostępne" in p["why"], p)

async def mqtt_part():
    subs, retained = [], {}
    q = types.ModuleType("homeassistant.components.mqtt")
    async def sub(hass, topic, cb):
        subs.append((topic, cb))
        for t, p in list(retained.items()): cb(types.SimpleNamespace(topic=t, payload=p, retain=True))
        return lambda: subs.remove((topic, cb))
    async def pub(hass, topic, payload, qos, retain):
        if payload: retained[topic] = payload
        else: retained.pop(topic, None)
        for _t, cb in list(subs): cb(types.SimpleNamespace(topic=topic, payload=payload, retain=False))
    q.async_subscribe, q.async_publish = sub, pub; sys.modules["homeassistant.components.mqtt"] = q; sys.modules["homeassistant.components"].mqtt = q
    DISK.clear(); a, b = RT("a"), RT("b"); ga, rb = M.Manager(a), M.Manager(b); await ga.async_load(); await rb.async_load(); check("różne identyfikatory", ga.gw_id != rb.gw_id)
    check("Gateway bez MQTT mówi, co zrobić", await raises(ga.op({"op": "options", "share": True}), "MQTT")); a.hass.config.components.add("mqtt"); b.hass.config.components.add("mqtt")
    bus = await Bus(Bms("jbd")).tcp(); p = await ga.op({"op": "probe", "src": "cable", "via": "tcp", "host": "127.0.0.1", "port": bus.port, "proto": "jbd"}); r = await ga.op({"op": "add", "token": p["token"], "name": "Stodoła"})
    await ga.start(); await ga.op({"op": "options", "share": True, "gw_name": "Raspberry"}); check("Gateway nadaje", await until(lambda: bool(retained)))
    await until(lambda: json.loads(list(retained.values())[0])["bats"][0]["ok"], 5)
    sc = await rb.op({"op": "scan", "src": "mqtt"}); check("Remote widzi", sc["rows"] and sc["rows"][0]["name"] == "Stodoła" and sc["rows"][0]["gw_name"] == "Raspberry", sc)
    p = await rb.op({"op": "probe", "src": "mqtt", "gw": ga.gw_id, "bid": r["id"]}); check("Remote czyta", p["ok"] and p["s"]["voltage"] == 15.6 and len(p["s"]["cells"]) == 4, p); await rb.op({"op": "add", "token": p["token"], "name": "Zdalna"})
    check("Remote na żywo", await until(lambda: rb.live()["total"]["live"] == 1)); rb.opts["share"] = True; await rb.mq.share([x.row() for x in rb.bats.values()], 0); check("bez pętli", json.loads(retained[f"ems_bms/{rb.gw_id}/state"])["bats"] == [])
    rb.mq._on(types.SimpleNamespace(topic="ems_bms/zlybms/state", payload="{", retain=False)); rb.mq._on(types.SimpleNamespace(topic="ems_bms/zlybms/state", payload='{"bats":[1,{"id":"x"}]}', retain=False)); check("śmieci z brokera", rb.mq.gws.get("zlybms", {"bats": {}})["bats"] == {})
    rb.mq.gws[ga.gw_id]["at"] -= 100; check("stara wiadomość to nie odczyt", "przestał" in rb.mq.battery(ga.gw_id, r["id"])); rb.mq.gws[ga.gw_id]["at"] = 0.0; check("zapamiętana to nie odczyt", "Czekam" in rb.mq.battery(ga.gw_id, r["id"]))
    await ga.op({"op": "options", "share": False}); check("wyłączony Gateway sprząta", await until(lambda: f"ems_bms/{ga.gw_id}/state" not in retained)); await ga.shutdown(); await rb.shutdown(); await bus.stop()

async def ble_part():
    """Atrapa biblioteki: sama biblioteka ma własne testy; tu sprawdzamy nasze łączenie, zwalnianie i komunikaty."""
    BLE = importlib.import_module(P + "ble") if False else None
    log = []
    class Kind(str):
        @property
        def value(self): return str(self)
    class T(float): kind = "mosfet"
    class Fake:
        ACCEPT_SECRET = True; fail = 0
        def __init__(self, dev, config): self.c = config; log.append(("open", dev, config.keep_alive, config.secret))
        async def update(self):
            if Fake.fail: Fake.fail -= 1; raise type("BMSConnectionError", (Exception,), {})()
            return {"voltage": 53.0, "current": 10.0, "battery_level": 70, "cell_voltages": [3.31] * 16, "temperatures": [T(33)], "design_capacity": 100, "charge_mosfet": True, "balancing_cells": 0,
                    "problems": [types.SimpleNamespace(kind=Kind("low_soc"), level=types.SimpleNamespace(name="WARN"))]}
        async def device_info(self): return {"manufacturer": "Jikong", "model": "JK_PB2A16S15P", "sw_version": "15.38"}
        async def disconnect(self, reset=False): log.append(("close", reset))
    async def _mod(self, name):
        if name == "utils":
            async def g(t): return Fake if t == "jikong_bms" else None
            return types.SimpleNamespace(get_bms_cls=g)
        return types.SimpleNamespace(BMSConfig=lambda keep_alive, secret: types.SimpleNamespace(keep_alive=keep_alive, secret=secret))
    async def device(self, mac): return mac
    SRC.Ble._mod, SRC.Ble.device = _mod, device; DISK.clear()
    rt = RT(); m = M.Manager(rt); await m.async_load()
    check("brak Bluetooth w HA: co zrobić", "Bluetooth" in (await m.op({"op": "scan", "src": "ble"}))["why"])
    p = await m.op({"op": "probe", "src": "ble", "mac": "aa-bb-cc-dd-ee-ff", "type": "jikong_bms", "pin": "1234"}); check("Bluetooth: próba", p["ok"] and p["info"]["model"].startswith("JK") and p["s"]["temp_mos"] == 33 and p["s"]["bal"] is False and "pin" not in p["cfg"] and p["cfg"]["pin_set"] and log[0][3] == "1234" and log[-1] == ("close", True), (p, log))
    r = await m.op({"op": "add", "token": p["token"], "name": "BT"}); await until(lambda: m.live()["total"]["live"] == 1); check("PIN nie wychodzi do panelu", "1234" not in json.dumps(m.live()))
    Fake.fail = 1; n = len(log); B = m.bats[r["id"]]; B._wake.set(); check("po błędzie zamyka i mówi o telefonie", await until(lambda: len(log) > n) and "telefonie" in B.err, B.err); B._wake.set(); check("łączy od nowa", await until(lambda: log[-1][0] == "open" and B.fails == 0))
    await m.op({"op": "edit", "id": r["id"], "release": True}); check("zwalnianie Bluetooth", await until(lambda: log[-1][0] == "open" and log[-1][2] is False) and B.period == 30); await m.shutdown(); check("po zamknięciu rozłączone", log[-1][0] == "close")

async def entities_part():
    E = importlib.import_module(P + "entities"); DISK.clear(); rt = RT(); m = M.Manager(rt); await m.async_load()
    m.bats["aaaa"] = b = M.Battery(m, "aaaa", M.clean_cfg({"src": "ble", "mac": "AA:BB:CC:DD:EE:FF", "type": "jikong_bms", "name": "Garaż Łódź", "kwh": 10}))
    m.apply(b, S.clean({"voltage": 53.0, "current": 10, "soc": 70, "cells": [3.31] * 16, "temps": [20], "cycles": 5}))
    got = []; m.attach("sensor", E.build_sensors, got.extend); ids = [e.entity_id for e in got]
    check("encje baterii i sumy", "sensor.bateria_bms_garaz_lodz_stan_naladowania" in ids and "sensor.bateria_bms_razem_moc" in ids and len(ids) == len(set(ids)) and len({e._attr_unique_id for e in got}) == len(got), ids)
    check("ogniwa domyślnie wyłączone", sum(not getattr(e, "_attr_entity_registry_enabled_default", True) for e in got) == 16); check("bez pól, których BMS nie podaje", not any("kondycja" in i for i in ids))
    check("osobne urządzenia", {next(iter(e.device_info["identifiers"]))[1] for e in got} == {"bat_aaaa", "bat_sum"} and got[0].device_info["name"] == "BMS Garaż Łódź")
    e = next(x for x in got if x.entity_id.endswith("lodz_moc")); w = []; e.async_write_ha_state = lambda: w.append(e._attr_native_value); e._tick(); check("pierwszy zapis", w == [530]); e._tick(); check("bez zmian nie pisze", len(w) == 1)
    b.s = {**b.s, "power": 532}; e._wrote_at -= 5; e._tick(); check("drobna zmiana nie pisze", len(w) == 1); b.s = {**b.s, "power": 700}; e._tick(); check("istotna pisze", w[-1] == 700); b.s = {**b.s, "power": 900}; e._tick(); check("nie częściej niż co 3 s", w[-1] == 700); e._wrote_at -= 3; e._tick(); check("po 3 s pisze", w[-1] == 900)
    b.s = {**b.s, "power": 901}; e._wrote_at -= 61; e._tick(); check("raz na minutę pisze każdą zmianę", w[-1] == 901); b.at -= 100; e._wrote_at -= 4; e._tick(); check("cisza: niedostępna", e._attr_available is False)
    n = len(got); m.bats["bbbb"] = M.Battery(m, "bbbb", {**b.cfg, "mac": "11:22:33:44:55:66", "name": "Druga"}); m._sync_entities(); check("nowa bateria dostaje encje od razu, suma bez powtórki", len(got) > n and not any(x._bid != "bbbb" for x in got[n:]))
    al = E.BatAlarm(m, "aaaa"); al.async_write_ha_state = lambda: None; b.at = time.monotonic(); b.s = S.clean({**b.s, "problems": [S.problem("cell_ov")]}); al._tick(); check("alarm w encji", al._attr_is_on and al._attr_extra_state_attributes["opis"] == ["Za wysokie napięcie ogniwa"])

async def main():
    pure()
    for f in (cable_part, stats_part, ha_part, mqtt_part, ble_part, entities_part): await f()
asyncio.run(main()); print(f"OK={ok} FAIL={bad}"); sys.exit(bool(bad))
