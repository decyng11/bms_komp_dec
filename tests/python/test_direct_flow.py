REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()  # katalog główny repozytorium
"""Kreator: menu BMS/falownik, dodanie falownika (walidacja, duplikaty, zapis opcji), opcje falownika, wybór klasy opcji."""
import asyncio, importlib, sys, types
sys.path.insert(0, "."); import direct_env; direct_env.install()
import stubs
cfg = sys.modules["homeassistant.config_entries"]
class CF:
    context = {}
    entries = []
    def __init_subclass__(cls, domain=None, **kw): pass
    def __init__(self): pass
    def _async_current_entries(self): return list(CF.entries)
    def async_show_form(self, **kw): return {"type": "form", **kw}
    def async_show_menu(self, **kw): return {"type": "menu", **kw}
    def async_create_entry(self, **kw): return {"type": "create", **kw}
    def async_abort(self, **kw): return {"type": "abort", **kw}
    def add_suggested_values_to_schema(self, schema, suggested):
        for k in schema:
            if hasattr(k, "key") and suggested and k.key in suggested: k.description = {"suggested_value": suggested[k.key]}
        return schema
class OF(CF): pass
cfg.ConfigFlow = CF; cfg.OptionsFlow = OF
sys.modules["homeassistant.helpers"].selector = sys.modules["homeassistant.helpers.selector"]
sys.path.insert(0, REPO + "")
PKG = "custom_components.bms_komp_dec"
cf = importlib.import_module(PKG + ".config_flow")
disc = importlib.import_module(PKG + ".direct.discovery")
PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1
    else: FAIL += 1; print("FAIL:", name, extra)
run = asyncio.run
class Entry:
    def __init__(self, title, data, options=None, eid="x"): self.title = title; self.data = data; self.options = options or {}; self.entry_id = eid
hass = stubs.FakeHass(); hass.config = types.SimpleNamespace(path=lambda p: "/nonexistent/" + p)
FOUND = []
async def fake_discover(h, address=None):
    async def gen():
        for f in FOUND: yield f
    return gen()
disc.discover = fake_discover
def new_flow():
    f = cf.BmsConfigFlow(); f.hass = hass; return f

# menu: brak wpisów → wybór; wpis BMS już jest → od razu falownik
CF.entries = []
r = run(new_flow().async_step_user())
check("pierwsze dodanie: menu z kreatorem, planerem i falownikiem przez sieć albo kabel", r["type"] == "menu" and r["menu_options"] == ["wizard", "bms", "brand", "cable", "inverter"], r)
CF.entries = [Entry("BMS komp-dec", {"soc": "sensor.x"})]
r = run(new_flow().async_step_user())
check("BMS już jest: wybór sieć albo kabel", r["type"] == "menu" and r["menu_options"] == ["brand", "cable", "inverter"], r)
r = run(new_flow().async_step_bms())
check("drugi BMS jest odrzucany (single_instance_allowed)", r["type"] == "abort" and r["reason"] == "single_instance_allowed", r)

# formularz: pola, podpowiedź adresu z wykrywania, domyślna nazwa
FOUND[:] = [{"ip": "192.168.1.50", "mac": "AA", "hostname": "x", "serial": 1}]
r = run(new_flow().async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("formularz falownika ma pola host/port/transport/profil/zapis/dodatkowe", {"name", "host", "port", "transport", "lookup_file", "allow_write", "additional_options"} <= set(keys), list(keys))
check("podpowiedź adresu z wykrywania UDP", keys["host"].description["suggested_value"] == "192.168.1.50", keys["host"].description)
check("domyślna nazwa", keys["name"].description["suggested_value"] == "Inverter", keys["name"].description)
check("zapis domyślnie wyłączony", keys["allow_write"].default is False, keys["allow_write"].default)

# marka z listy: formularz z instrukcją i gotowymi danymi połączenia
fl = new_flow(); r = run(fl.async_step_brand()); keys = {k.key: k for k in r["data_schema"]}
check("wybór marki: lista i adres podpowiedziany z wykrywania", r["step_id"] == "brand" and {"brand", "host"} <= set(keys) and keys["host"].description["suggested_value"] == "192.168.1.50", r)
r = run(fl.async_step_brand({"brand": "ems_kostal_plenticore", "host": " 192.168.1.77 "})); keys = {k.key: k for k in r["data_schema"]}
got = {k: keys[k].description["suggested_value"] for k in ("host", "port", "transport", "lookup_file", "additional_options")}
check("po wyborze marki port, profil i numer są wpisane", got == {"host": "192.168.1.77", "port": 1502, "transport": "modbus_tcp", "lookup_file": "ems_kostal_plenticore.yaml", "additional_options": {"mb_slave_id": 71}}, got)
check("po wyborze marki jest jej instrukcja", r["step_id"] == "found" and "Plenticore" in r["description_placeholders"]["brand"] and "Modbus" in r["description_placeholders"]["guide"], r.get("description_placeholders"))
r = run(fl.async_step_found({"name": "Kostal", "host": "192.168.1.77", "port": 1502, "transport": "modbus_tcp", "lookup_file": "ems_kostal_plenticore.yaml", "allow_write": False, "additional_options": {"mb_slave_id": 71}}))
check("falownik z mapy dodany, zapis wyłączony", r["type"] == "create" and r["data"].get("kind") == "inverter" and r["options"] == {"host": "192.168.1.77", "port": 1502, "transport": "modbus_tcp", "lookup_file": "ems_kostal_plenticore.yaml", "additional_options": {"mb_slave_id": 71}}, r)
maps = importlib.import_module("custom_components.bms_komp_dec.direct.maps")
async def nobody(host): return []
async def huawei(host): return [{"id": "ems_huawei_sun2000"}]
maps.identify = nobody; r = run(new_flow().async_step_brand({"brand": "auto", "host": "192.168.1.78"})); check("nierozpoznany falownik: podpowiedź zamiast pustego formularza", r["step_id"] == "brand" and r["errors"] == {"base": "not_recognized"}, r)
maps.identify = huawei; r = run(new_flow().async_step_brand({"brand": "auto", "host": "192.168.1.78"})); check("rozpoznany falownik: od razu jego formularz", r["step_id"] == "found" and "Huawei" in r["description_placeholders"]["brand"], r.get("step_id"))

# zapis wpisu: do opcji trafiają tylko wartości inne niż domyślne; data niesie kind
r = run(new_flow().async_step_inverter({"name": "Dom", "host": "192.168.1.50", "port": 8899, "transport": "tcp", "lookup_file": "Auto", "allow_write": False, "additional_options": {"mod": 0, "mppt": 4}}))
check("utworzono wpis falownika", r["type"] == "create" and r["title"] == "Dom" and r["data"] == {"kind": "inverter"}, r)
check("opcje zawierają tylko różnice od domyślnych", r["options"] == {"host": "192.168.1.50"}, r.get("options"))
r = run(new_flow().async_step_inverter({"name": "Dom", "host": "192.168.1.50", "port": 1502, "transport": "modbus_tcp", "lookup_file": "deye_hybrid.yaml", "allow_write": True, "additional_options": {"mppt": 2, "mb_slave_id": 3}}))
check("opcje: port, transport, profil, zapis, dodatkowe", r["options"] == {"host": "192.168.1.50", "port": 1502, "transport": "modbus_tcp", "lookup_file": "deye_hybrid.yaml", "allow_write": True, "additional_options": {"mppt": 2, "mb_slave_id": 3}}, r.get("options"))

# duplikaty
CF.entries = [Entry("BMS komp-dec", {"soc": "sensor.x"}), Entry("Dom", {"kind": "inverter"}, {"host": "192.168.1.50"})]
r = run(new_flow().async_step_inverter({"name": "Inny", "host": "192.168.1.50", "additional_options": {}}))
check("ten sam adres drugi raz → already_configured_device", r["type"] == "form" and r["errors"] == {"base": "already_configured_device"}, r.get("errors"))
r = run(new_flow().async_step_inverter({"name": "Dom", "host": "192.168.1.51", "additional_options": {}}))
check("ta sama nazwa → name_in_use", r["type"] == "form" and r["errors"] == {"base": "name_in_use"}, r.get("errors"))
r = run(new_flow().async_step_inverter({"name": "Drugi", "host": "192.168.1.51", "additional_options": {}}))
check("drugi falownik z innym adresem i nazwą jest dodawany", r["type"] == "create" and r["title"] == "Drugi", r)
r = run(new_flow().async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("domyślna nazwa kolejnego falownika nie koliduje", keys["name"].description["suggested_value"] == "Inverter", keys["name"].description)
CF.entries = [Entry("Inverter", {"kind": "inverter"}, {"host": "1.1.1.1"})]
r = run(new_flow().async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("zajęta nazwa → „Inverter 2”", keys["name"].description["suggested_value"] == "Inverter 2", keys["name"].description)
FOUND[:] = [{"ip": "1.1.1.1", "mac": "AA", "hostname": "x", "serial": 1}]
r = run(new_flow().async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("adres już użyty nie jest podpowiadany", keys["host"].description.get("suggested_value") in (None, ""), keys["host"].description)
FOUND[:] = [{"ip": "1.1.1.1", "mac": "AA", "hostname": "x", "serial": 1}, {"ip": "1.1.1.2", "mac": "BB", "hostname": "y", "serial": 2}]
r = run(new_flow().async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("podpowiadany jest pierwszy NIEUŻYTY adres", keys["host"].description["suggested_value"] == "1.1.1.2", keys["host"].description)

# wybór klasy opcji
inv = Entry("Dom", {"kind": "inverter"}, {"host": "192.168.1.50", "allow_write": True})
bms = Entry("BMS komp-dec", {"soc": "sensor.x"})
check("opcje: falownik → InverterOptionsFlow", type(cf.BmsConfigFlow.async_get_options_flow(inv)).__name__ == "InverterOptionsFlow")
check("opcje: BMS → BmsOptionsFlow", type(cf.BmsConfigFlow.async_get_options_flow(bms)).__name__ == "BmsOptionsFlow")
of = cf.BmsConfigFlow.async_get_options_flow(inv); of.hass = hass
r = run(of.async_step_init())
check("opcje falownika: wybór połączenia", r["type"] == "menu" and r["step_id"] == "connection" and r["menu_options"] == ["inverter", "cable"], r)
r = run(of.async_step_inverter())
keys = {k.key: k for k in r["data_schema"]}
check("opcje falownika: osobny step_id „inverter”", r["type"] == "form" and r["step_id"] == "inverter", r.get("step_id"))
check("opcje falownika: aktualne wartości jako podpowiedzi", keys["host"].description["suggested_value"] == "192.168.1.50" and keys["allow_write"].description["suggested_value"] is True, (keys["host"].description, keys["allow_write"].description))
CALLS = []
async def _unload(eid): CALLS.append("unload"); return True
async def _setup(eid): CALLS.append("setup"); return True
CE = types.SimpleNamespace(async_entries=lambda d=None: list(CF.entries), async_schedule_reload=lambda eid: CALLS.append("reload"), async_unload=_unload, async_setup=_setup)
hass.config_entries = CE
async def _step_and_wait(step, d): r = await step(d); await asyncio.sleep(0.7); return r
r = run(_step_and_wait(of.async_step_inverter, {"host": "192.168.1.60", "allow_write": False, "additional_options": {}}))
check("falownik bez połączenia: nowe ustawienia łączą od razu, bez czekania na ponowną próbę", CALLS == ["reload"], CALLS)
check("opcje falownika: zapis zmiany adresu i wyłączenie zapisu", r["type"] == "create" and r["data"] == {"host": "192.168.1.60"}, r)

# ---- kabel USB-RS485: dodanie, duplikat portu, brak odpowiedzi, przejście Wi-Fi → kabel → Wi-Fi z tym samym wpisem
from serial_sim import CableSim
S = importlib.import_module(PKG + ".direct.serialrtu")
async def cable():
    sim = await CableSim(baud=19200).start(); sim.regs = {0: 5}; CF.entries = []; 
    r = await new_flow().async_step_cable()
    keys = {k.key: k for k in r["data_schema"]}
    check("formularz kabla: pola i brak kabla opisany", r["step_id"] == "cable" and {"name", "host", "baud", "lookup_file", "allow_write", "additional_options"} <= set(keys) and "port" not in keys and "Proxmox" in r["description_placeholders"]["ports"], r["description_placeholders"])
    r = await new_flow().async_step_cable({"name": "Dom", "host": sim.path, "baud": "auto", "lookup_file": "Auto", "allow_write": False, "additional_options": {}})
    check("kabel: utworzono wpis z wykrytą prędkością", r["type"] == "create" and r["options"] == {"host": sim.path, "transport": "serial", "baud": 19200}, r)
    CF.entries = [Entry("Dom", {"kind": "inverter"}, r.get("options"))]
    r = await new_flow().async_step_cable({"name": "Drugi", "host": sim.path, "baud": "auto"})
    check("ten sam kabel drugi raz → port_in_use", r["type"] == "form" and r["errors"] == {"base": "port_in_use"}, r.get("errors"))
    CF.entries = []; sim.drop_next = 10 ** 6
    r = await new_flow().async_step_cable({"name": "Dom", "host": sim.path, "baud": "9600", "additional_options": {}})
    check("cisza na kablu → no_reply i zachowane pola", r["type"] == "form" and r["errors"] == {"base": "no_reply"}, r.get("errors"))
    sim.drop_next = 0
    e = Entry("Dom", {"kind": "inverter"}, {"host": "192.168.1.50", "allow_write": True, "additional_options": {"mb_slave_id": 7, "mppt": 2}}); CF.entries = [e]
    of = cf.InverterOptionsFlow(e); of.hass = hass
    r = await of.async_step_cable(); keys = {k.key: k for k in r["data_schema"]}
    check("Wi-Fi → kabel: adres IP i numer Modbus loggera nie są podpowiadane, reszta zostaje", (keys["host"].description or {}).get("suggested_value") is None and keys["additional_options"].description["suggested_value"] == {"mppt": 2} and keys["allow_write"].description["suggested_value"] is True, (keys["host"].description, keys["additional_options"].description))
    r = await of.async_step_cable({"host": sim.path, "baud": "auto", "allow_write": True, "additional_options": {"mppt": 2}})
    check("Wi-Fi → kabel zapisane w tym samym wpisie", r["type"] == "create" and r["data"] == {"host": sim.path, "transport": "serial", "baud": 19200, "allow_write": True, "additional_options": {"mppt": 2}}, r)
    e.options = r["data"]; e.state = types.SimpleNamespace(value="loaded"); n = len(sim.log)
    r = await of.async_step_cable({"host": sim.path, "baud": "19200", "allow_write": False, "additional_options": {}})
    check("działający kabel: zmiana innej opcji nie sonduje zajętego portu", r["type"] == "create" and r["data"] == {"host": sim.path, "transport": "serial", "baud": 19200} and len(sim.log) == n, r)
    await asyncio.sleep(0.7); CALLS.clear()
    r = await of.async_step_cable({"host": sim.path, "baud": "115200", "allow_write": True, "additional_options": {}})
    check("działający kabel + zła prędkość: błąd w formularzu, a połączenie wraca do działających ustawień", r["type"] == "form" and r["errors"] == {"base": "no_reply"} and CALLS == ["unload", "setup"], (r.get("errors"), CALLS))
    CALLS.clear(); r = await of.async_step_cable({"host": sim.path, "baud": "auto", "allow_write": True, "additional_options": {"mb_slave_id": 1}}); await asyncio.sleep(0.7)
    check("działający kabel: „auto” nie rozłącza i nie wymusza drugiego przeładowania", r["type"] == "create" and r["data"]["baud"] == 19200 and CALLS == [], (r, CALLS))
    r = await of.async_step_inverter(); keys = {k.key: k for k in r["data_schema"]}
    check("kabel → Wi-Fi: ścieżka portu nie jest podpowiadana jako adres", (keys["host"].description or {}).get("suggested_value") in (None, ""), keys["host"].description)
    await sim.stop()
run(cable())
print(f"DIRECT-FLOW PASS={PASS} FAIL={FAIL}")
sys.exit(1 if FAIL else 0)
