REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()
"""Ekran „Falowniki”: zestawy z odpowiedzi o baterii, wspólny licznik, bilans domu, próbny odczyt na symulatorach (tylko odczyt)."""
import asyncio, copy, random, sys, types
sys.path.insert(0, ".")
import direct_env; direct_env.install()
import stubs
sys.path.insert(0, REPO)
import importlib
from logger_sim import LoggerSim
from modbus_sim import ModbusSim
from custom_components.bms_komp_dec import fleet as F
INV = importlib.import_module("custom_components.bms_komp_dec.inverters")
prov = importlib.import_module("custom_components.bms_komp_dec.direct.provider")
HomeAssistantError = sys.modules["homeassistant.exceptions"].HomeAssistantError
PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1
    else: FAIL += 1; print("FAIL:", name, extra)


MAIN = {"eids": {"sensor.a_pv_power", "sensor.a_battery"}, "battery": {"name": "Bateria", "capacity_kwh": 10, "type": "LV", "soc_eid": "sensor.a_battery", "power_eid": "sensor.a_batt", "sign": -1},
        "inverter": {"name": "Dach", "entry": "e1", "pv_eid": "sensor.a_pv_power", "grid_eid": "sensor.a_grid", "load_eid": "sensor.a_load", "batt_eid": "sensor.a_batt", "sign": -1}}


def new(cfg, n, **k):
    iid = F._free({i["id"] for i in cfg["inverters"]}, "f")
    cfg["inverters"].append({**{e: "" for e in F._INV_EIDS}, "id": iid, "name": f"F{n}", "cluster": "", "role": "single", "sign": -1, "entry": f"e{n}", "meter": "", "kwp": 0,
                             "pv_eid": f"sensor.f{n}_pv_power", "grid_eid": f"sensor.f{n}_grid", "batt_eid": f"sensor.f{n}_batt", **k})
    return iid, {"name": f"B{n}", "capacity_kwh": 5, "type": "LV", "soc_eid": f"sensor.f{n}_battery", "power_eid": f"sensor.f{n}_batt", "sign": -1}


def V(**k): return {"sensor." + e: {"v": v, "s": str(v)} for e, v in k.items()}


def sets_part():
    cfg, main = F.with_main({}, MAIN)
    check("falownik z planera jest na liście sam", main == "f1" and len(cfg["inverters"]) == 1 and cfg["clusters"][0]["name"] == "Zestaw A" and cfg["batteries"][0]["soc_eid"] == "sensor.a_battery", cfg)
    check("ponowne wczytanie nie dodaje go drugi raz", F.with_main(cfg, MAIN) == (cfg, "f1"))
    check("lista ułożona ręcznie bez falownika z planera: niczego nie dopisujemy", len(F.with_main({"inverters": [{"name": "X", "pv_eid": "sensor.x_pv"}]}, MAIN)[0]["inverters"]) == 1)
    i2, b2 = new(cfg, 2)
    cfg = F.place(cfg, i2, "shared", "f1", "f1", "f1", b2)
    r = {i["id"]: (i["cluster"], i["role"], i["meter"]) for i in cfg["inverters"]}
    check("wspólna bateria: jeden zestaw, główny i podrzędny, jedna bateria, jeden licznik", r["f1"][0] == r["f2"][0] and r["f1"][1:] == ("master", "") and r["f2"][1:] == ("slave", "f1") and len(cfg["batteries"]) == 1, r)
    i3, b3 = new(cfg, 3); cfg = F.place(cfg, i3, "own", bat=b3)
    i4, b4 = new(cfg, 4); cfg = F.place(cfg, i4, "shared", "f3", "f4", "", b4)
    r = {i["id"]: (i["cluster"], i["role"]) for i in cfg["inverters"]}
    check("nowy jako główny w zestawie z samodzielnym", r["f4"][1] == "master" and r["f3"][1] == "slave" and [c["name"] for c in cfg["clusters"]] == ["Zestaw A", "Zestaw B"], r)
    i5, b5 = new(cfg, 5); cfg = F.place(cfg, i5, "shared", "f2", "f5", "", b5)
    check("zestaw, który ma już główny, nie dostanie drugiego", [i["role"] for i in cfg["inverters"] if i["cluster"] == r["f1"][0]] == ["master", "slave", "slave"])
    i6, _ = new(cfg, 6); cfg = F.place(cfg, i6, "none")
    f6 = next(i for i in cfg["inverters"] if i["id"] == i6)
    check("bez baterii: własny zestaw bez baterii i bez jej mocy", f6["batt_eid"] == "" and not [b for b in cfg["batteries"] if b["cluster"] == f6["cluster"]] and len(cfg["clusters"]) == 3)
    d = F.drop(copy.deepcopy(cfg), "f1")
    lead = [i for i in d["inverters"] if i["cluster"] == r["f1"][0]]
    check("usunięcie głównego: jest nowy główny, licznik przejęty, bateria zostaje", [i["role"] for i in lead].count("master") == 1 and d["inverters"][0]["meter"] == "" and any(b["cluster"] == lead[0]["cluster"] for b in d["batteries"]), lead)
    d = F.drop(F.drop(copy.deepcopy(cfg), "f3"), "f4")
    check("pusty zestaw znika razem z baterią, nazwy idą po kolei", [c["name"] for c in d["clusters"]] == ["Zestaw A", "Zestaw B"] and all(b["cluster"] in {c["id"] for c in d["clusters"]} for b in d["batteries"]), d["clusters"])
    for bad in (("cos", ""), ("shared", ""), ("shared", "f99"), ("shared", i6)):
        try: F.place(copy.deepcopy(cfg), i6, *bad); ok = False
        except ValueError: ok = True
        check(f"złe dane zestawu odrzucone: {bad}", ok)
    s = F.sanitize({"inverters": [{"id": "a", "name": "A", "meter": "b"}, {"id": "b", "name": "B", "meter": "a"}, {"id": "c", "name": "C", "meter": "zzz"}]})
    check("licznik: bez pętli i bez nieistniejących", all(not i["meter"] for i in s["inverters"]), s["inverters"])
    m = INV.Inverters._set_meter(copy.deepcopy(cfg), "f1", "f2")
    check("zamiana falownika mierzącego sieć", {i["id"]: i["meter"] for i in m["inverters"]}["f1"] == "f2" and {i["id"]: i["meter"] for i in m["inverters"]}["f2"] == "")
    # losowe ciągi operacji: zawsze poprawny układ
    rnd, bad = random.Random(7), 0
    for _ in range(400):
        c, _m = F.with_main({}, MAIN)
        for n in range(2, rnd.randint(3, 11)):
            if rnd.random() < .25 and len(c["inverters"]) > 1: c = F.drop(c, rnd.choice(c["inverters"])["id"])
            if len(c["inverters"]) >= 10: break
            others = [i["id"] for i in c["inverters"]]
            iid, b = new(c, n + 20); mode = rnd.choice(["shared", "own", "none"]) if others else "own"
            mate = rnd.choice(others) if others else ""
            met = rnd.choice(["", mate]); met = next((i["meter"] or i["id"] for i in c["inverters"] if i["id"] == met), "")
            c = F.place(c, iid, mode, mate if mode == "shared" else "", rnd.choice([iid, mate]), met, b)
            if rnd.random() < .3: c = INV.Inverters._set_meter(c, rnd.choice(c["inverters"])["id"], rnd.choice(c["inverters"])["id"])
        ids = {i["id"] for i in c["inverters"]}
        for k in c["clusters"]:
            inv = [i for i in c["inverters"] if i["cluster"] == k["id"]]
            bad += (len(inv) > 1 and [i["role"] for i in inv].count("master") != 1) or (len(inv) == 1 and inv[0]["role"] != "single") or not inv or sum(b["cluster"] == k["id"] for b in c["batteries"]) > 1
        own = {i["id"] for i in c["inverters"] if not i["meter"]}
        bad += any(i["meter"] and (i["meter"] not in own or i["meter"] not in ids) for i in c["inverters"]) or not own
    check("400 losowych układów: zawsze jeden główny, jedna bateria w zestawie i choć jeden licznik", bad == 0, bad)


def sums_part():
    cfg, _ = F.with_main({}, MAIN)
    i2, b2 = new(cfg, 2); cfg = F.place(cfg, i2, "shared", "f1", "f1", "f1", b2)
    r = F.evaluate(cfg, V(a_pv_power=6.0, f2_pv_power=5.0, a_batt=-1.5, f2_batt=-1.0, a_grid=-4.0, f2_grid=-4.0, a_load=9.9, a_battery=70))
    t = r["totals"]
    check("wspólny licznik: sieć liczona raz, dom z bilansu 11 − 4 − 2,5 = 4,5 kW", t["pv_kw"] == 11.0 and t["grid_kw"] == -4.0 and t["charge_kw"] == 2.5 and t["load_kw"] == 4.5, t)
    check("SOC z jednej baterii, moc baterii z obu falowników", t["soc"] == 70.0 and r["clusters"][0]["charge_kw"] == 2.5)
    r = F.evaluate(cfg, V(a_pv_power=6.0, a_batt=-1.5, f2_batt=-1.0, a_grid=-4.0, a_battery=70))
    check("milczy drugi falownik: zużycie domu nieznane zamiast zmyślonego, sumy reszty są", r["totals"]["load_kw"] is None and r["totals"]["pv_kw"] == 6.0 and any("nie odpowiada" in i["text"] for i in F.evaluate(cfg, V(a_pv_power=6.0))["issues"]) , r["totals"])
    r = F.evaluate(cfg, V(a_pv_power=0.0, f2_pv_power=0.0, a_batt=2.0, f2_batt=1.0, a_grid=0.5, a_battery=40))
    check("noc: rozładowanie 3 kW + pobór 0,5 kW = dom 3,5 kW", r["totals"]["charge_kw"] == -3.0 and r["totals"]["load_kw"] == 3.5, r["totals"])
    cfg, _ = F.with_main({}, MAIN)
    i2, b2 = new(cfg, 2, load_eid="sensor.f2_load"); cfg = F.place(cfg, i2, "own", bat=b2)
    t = F.evaluate(cfg, V(a_pv_power=3, f2_pv_power=2, a_load=1, f2_load=.5, a_grid=-1, f2_grid=-.5, a_battery=80, f2_battery=50))["totals"]
    check("osobne liczniki: sieć i dom sumowane, SOC ważony 10 i 5 kWh", t["grid_kw"] == -1.5 and t["load_kw"] == 1.5 and t["soc"] == 70.0, t)
    o = {"a": -4.02, "b": 1.0}
    check("ten sam licznik rozpoznany", F.same_meter(-4.0, o) == "a" and F.same_meter(3.0, o) == "" and F.same_meter(0.02, {"a": 0.02}) == "" and F.same_meter(None, o) == "" and F.same_meter(1.0, {"a": None}) == "")
    check("znak baterii z bilansu", F.guess_sign(5, -1, 2, 2) == 1 and F.guess_sign(5, -1, 2, -2) == -1 and F.guess_sign(5, None, 2, 2) == -1 and F.guess_sign(0, 0, 2, 2) == -1 and F.guess_sign(5, 5, 1, .5) == -1)


class CE:
    def __init__(self): self.e = []
    def async_entries(self, d=None): return self.e
    def async_get_entry(self, i): return next((x for x in self.e if x.entry_id == i), None)


def make():
    hass = stubs.FakeHass(); hass.config = types.SimpleNamespace(path=lambda *p: "/".join(p) or ".", time_zone="Europe/Warsaw"); hass.config_entries = CE()
    cfg, _ = F.with_main({}, MAIN)
    rt = types.SimpleNamespace(hass=hass, cfg={}, state={}, fleet_cfg=lambda: (copy.deepcopy(cfg), "f1"), battery_sign=lambda: {"sign": -1})
    return INV.Inverters(rt), hass


async def err(coro):
    try: await coro
    except HomeAssistantError as e: return str(e)
    return ""


async def probe_part():
    async def nic(hass, address=None):
        async def g():
            return
            yield
        return g()
    prov.discover = nic
    iv, hass = make()
    files = []
    src = open("test_maps.py", encoding="utf-8").read()
    ns = {"__file__": __import__("os").path.abspath("test_maps.py"), "__name__": "mapy"}
    exec(compile(src[: src.rindex("asyncio.run(main())")], "test_maps.py", "exec"), ns)

    async def usun(self): ns["Disk"].files.pop(self.key, None)
    ns["Disk"].async_remove = usun      # te same stany falowników co w teście map
    prov.discover = nic
    for brand, unit, prepare, *_ in ns["CASES"]:
        sim = await ModbusSim().start(); prepare(sim)
        try:
            r = await iv.probe({"host": "127.0.0.1", "port": sim.port, "brand": brand, "slave": unit})
        except Exception as e:  # noqa: BLE001
            check(f"{brand}: próbny odczyt", False, repr(e)); sim.stop(); continue
        v, opts = r["values"], iv._probes[r["token"]]["options"]
        check(f"{brand}: PV 4 kW, 55%, ładowanie 1,5 kW, do sieci 0,8 kW", (v["pv"], v["soc"], v["charge"], v["grid"]) == (4.0, 55, 1.5, -0.8), r)
        check(f"{brand}: żadnego zapisu, opcje z wyłączonym zapisem", not sim.writes() and opts["allow_write"] is False and opts["lookup_file"] == brand + ".yaml", (sim.writes()[:3], opts))
        check(f"{brand}: nazwa marki", not r["label"].startswith("Falownik"), r["label"])
        sim.stop()
    check("próby nie zostawiają plików na dysku", not [k for k in ns["Disk"].files if k.endswith("proba")], list(ns["Disk"].files)[:3])
    # Deye przez logger Solarman, profil rozpoznany sam
    sim = await LoggerSim().start(); sim.regs[0] = 5
    for a, x in {672: 3000, 673: 2500, 588: 68, 590: 65536 - 1400, 625: 65536 - 900, 653: 3200, 529: 182, 540: 1410, 20: 0xD4C0, 21: 1}.items(): sim.regs[a] = x
    r = await iv.probe({"host": "127.0.0.1", "port": sim.port, "brand": "deye"})
    v = r["values"]
    check("Deye: 5,5 kW z paneli, 68%, ładowanie 1,4 kW, 18,2 kWh, 41 °C", (v["pv"], v["soc"], v["charge"], v["today"], v["temp"]) == (5.5, 68, 1.4, 18.2, 41.0), r)
    check("Deye: same odczyty na przewodzie", all(x[0] in (3, 4) for x in sim.log), [x for x in sim.log if x[0] not in (3, 4)][:3])
    hass.states.set("sensor.a_grid", str(v["grid"] * 1000), {"unit_of_measurement": "W"})
    r = await iv.probe({"host": "127.0.0.1", "port": sim.port, "brand": "deye"})
    check("licznik taki sam jak w pierwszym falowniku", r["same_meter"] == "f1", r)
    await sim.stop()
    e = await err(iv.probe({"host": "127.0.0.1", "port": sim.port, "brand": "deye"}))
    check("wyłączony falownik: zrozumiały komunikat", "nie odpowiada" in e, e)
    for bad in ("8.8.8.8", "", "0.0.0.0", "a b", "http://x", "999.1.1.1", "224.0.0.1", "x/../y"):
        check(f"adres odrzucony: {bad!r}", "adres IP" in await err(iv.probe({"host": bad})))
    for bad in ("127.0.0.1", "falownik.local", "169.254.1.1"):
        check(f"przez chmurę odrzucony: {bad}", "adres IP" in await err(iv.probe({"host": bad, "cloud": True})))
    check("zły port", "port" in await err(iv.probe({"host": "192.168.1.5", "brand": "deye", "port": 99999})))
    check("nieznana marka", "marka" in await err(iv.probe({"host": "192.168.1.5", "brand": "../x"})))
    hass.config_entries.e = [types.SimpleNamespace(entry_id="e1", title="Dach", data={"kind": "inverter"}, options={"host": "192.168.1.5", "additional_options": {}})]
    check("ten sam adres drugi raz", "już dodany jako „Dach”" in await err(iv.probe({"host": "192.168.1.5", "brand": "deye"})))
    check("dodanie bez próby odrzucone", "wygasło" in await err(iv.add({"token": "x", "name": "A", "battery": "own"})))
    iv._probes["t"] = {"at": __import__("time").monotonic(), "options": {}, "same": "", "sign": -1}
    for data, word in (({"name": "", "battery": "own"}, "nazwę"), ({"name": "BMS x", "battery": "own"}, "BMS"), ({"name": "dach", "battery": "own"}, "już jest"), ({"name": "Nowy", "battery": "x"}, "baterię"), ({"name": "Nowy", "battery": "shared", "mate": "f9"}, "baterię")):
        check(f"dodanie odrzucone: {data}", word in await err(iv.add({"token": "t", **data})), await err(iv.add({"token": "t", **data})))
    check("nie można usunąć falownika, którym steruje EMS", "steruje EMS" in await err(iv.remove("f1")))
    check("wpis główny: nigdy dodatkowy", INV.main_entry(types.SimpleNamespace(config_entries=types.SimpleNamespace(async_entries=lambda d: [
        types.SimpleNamespace(entry_id="x", data={"kind": "inverter", "extra": True}), types.SimpleNamespace(entry_id="y", data={"kind": "inverter"})]))).entry_id == "y")


async def reload_part():
    """Zmiana ustawień EMS: to, co czekało na zapis, trafia na dysk, a stary obiekt już niczego nie nadpisze."""
    H = importlib.import_module("custom_components.bms_komp_dec.helpers")
    disk = {}

    class St:
        def __init__(self, hass, version, key, **k): self.key, self.func = key, None
        async def async_load(self): return disk.get(self.key)
        async def async_save(self, data): self.func = None; disk[self.key] = copy.deepcopy(data)
        def async_delay_save(self, func, delay=0): self.func = func
    old_store, old_all = H.Store, dict(H.STORES)
    try:
        H.Store = St; H.STORES.clear()
        a, b, c = H.ThrottledStore(None, 1, "a"), H.ThrottledStore(None, 1, "b"), H.ThrottledStore(None, 1, "c")
        data = {"fleet": 4}; a.request_save(lambda: dict(data)); c.request_save(lambda: 1 / 0)
        data["fleet"] = 5
        await H.flush_stores()
        check("zapis przy wyładowaniu: najnowszy stan na dysku", disk == {"a": {"fleet": 5}}, disk)
        data["fleet"] = 1; a.request_save(lambda: dict(data)); await a.async_save_now(dict(data)); await H.flush_stores()
        check("stary obiekt nie nadpisuje pliku", disk == {"a": {"fleet": 5}}, disk)
        n = H.ThrottledStore(None, 1, "a"); check("nowy start czyta świeży stan", await n.async_load() == {"fleet": 5})
    finally:
        H.Store = old_store; H.STORES.clear(); H.STORES.update(old_all)


def names_part():
    B = importlib.import_module("custom_components.bms_komp_dec.direct.common").build_device_info
    ids = lambda serial, entry="w1": {x[1] for x in B(entry, serial, None, "192.168.1.5", None, "Dach")["identifiers"]}
    check("pusty numer seryjny nie skleja falowników", ids("0000000000") == ids("") == ids(None) == {"w1"} and ids("2712345678") == {"w1", "2712345678"}, ids("0000000000"))
    check("numer paczki baterii zostaje", ids("0", None) == {"0"})
    ents = [{"eid": e, "device_id": "x", "device": "F", "unit": u} for e, u in (("sensor.dach_pv_power_2", "W"), ("sensor.dach_pv1_power_2", "W"), ("sensor.dach_battery_2", "%"), ("sensor.dach_battery_power_2", "W"), ("sensor.dach_grid_power_2", "W"))]
    own = F.discover(ents, {}, own=True)
    check("nazwy z dopiskiem _2: własny falownik rozpoznany", own["inverters"] and own["inverters"][0]["pv_eid"] == "sensor.dach_pv_power_2" and own["batteries"][0]["soc_eid"] == "sensor.dach_battery_2", own)
    check("cudza integracja: dopisku _2 nie zgadujemy", F.discover(ents, {})["inverters"] == [])
    row = lambda i, meter, pv, ch, grid: {"id": i, "meter": meter, "power_kw": pv, "charge_kw": ch, "grid_kw": grid}
    res = {"clusters": [{"inverters": [row("f1", "", 6.2, 1.5, -5.9), row("f2", "f1", 5.8, 1.2, None)]}, {"inverters": [row("f3", "", 6.0, 2.0, -2.0)]}]}
    check("dom za wspólnym licznikiem z bilansu", F.group_load_kw(res, "f1") == 3.4, F.group_load_kw(res, "f1"))
    check("osobny licznik albo brak odczytu: bez bilansu", F.group_load_kw(res, "f3") is None and F.group_load_kw({"clusters": [{"inverters": [row("f1", "", 6, 1, None), row("f2", "f1", 5, 1, None)]}]}, "f1") is None and F.group_load_kw(res, "x") is None)


sets_part(); sums_part(); asyncio.run(probe_part()); asyncio.run(reload_part()); names_part()
print(f"INVERTERS PASS={PASS} FAIL={FAIL}")
sys.exit(1 if FAIL else 0)
