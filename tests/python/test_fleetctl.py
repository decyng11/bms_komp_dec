"""Kilka falowników, tryb testów: zasady podziału mocy (losowo), opis poleceń, brak jakiegokolwiek zapisu, encje dodatkowych falowników poza sterowaniem."""
import ast, copy, random, sys, types
from common import *  # noqa: F401,F403
import importlib
C = importlib.import_module("custom_components.bms_komp_dec.fleetctl")
H = importlib.import_module("custom_components.bms_komp_dec.helpers")
B = importlib.import_module("custom_components.bms_komp_dec.brands")
I = importlib.import_module("custom_components.bms_komp_dec.inverter_ctl")
F = importlib.import_module("custom_components.bms_komp_dec.fleet")
PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1
    else: FAIL += 1; print("FAIL", name, str(extra)[:600])


def S(i, **k):
    return {**{"id": i, "name": f"Zestaw {i}", "group": "g1", "battery": True, "soc": 80.0, "cap": 10.0, "floor": 50.0, "charge_w": 0.0, "max_charge_w": 5000.0,
               "max_discharge_w": 5000.0, "offline": False, "main": i == "A", "grid_kwh": 0.0}, **k}


act = lambda r: {i: (o["action"], o["w"]) for i, o in r["sets"].items()}
G = lambda **k: {"g1": {"grid_w": 0.0, "import_limit_w": None, "export_limit_w": None, **k}}
# ---- przykłady
r = C.plan("sell", [S("A"), S("B", cap=20.0)], G(), 3000.0); check("sprzedaż według energii ponad rezerwę", act(r) == {"A": ("sell", 3000.0), "B": ("sell", 5000.0)} and r["kind"] == "sell", r)
r = C.plan("sell", [S("A"), S("B", cap=20.0, max_discharge_w=20000.0)], G(export_limit_w=6000.0), 3000.0); check("wspólny limit oddawania", act(r) == {"A": ("sell", 2000.0), "B": ("sell", 4000.0)} and "limicie" in r["sets"]["A"]["why"], r)
r = C.plan("sell", [S("A", charge_w=2000.0), S("B")], G(grid_w=-4000.0, export_limit_w=6000.0), 3000.0); check("limit liczy panele: bez ładowania baterii do sieci szłoby 6 kW", r["kind"] == "normal" and "miejsca" in r["stop"] and set(a for a, _ in act(r).values()) == {"normal"}, r)
r = C.plan("sell", [S("A"), S("B", soc=40.0)], G(), 3000.0); check("zestaw bez zapasu nie ładuje się cudzą energią", act(r)["B"] == ("block", 0.0) and "rezerwę" in r["sets"]["B"]["why"], r)
r = C.plan("sell", [S("A"), S("B", soc=40.0, group="g2")], {**G(), "g2": {"grid_w": 0.0}}, 3000.0); check("za innym licznikiem pracuje zwykle", act(r)["B"] == ("normal", 0.0), r)
r = C.plan("sell", [S("A"), S("B", grid_kwh=2.0)], G(), 3000.0); check("energia z sieci nie jest sprzedawana", act(r)["B"][0] == "block" and "2,0 kWh z sieci" in r["sets"]["B"]["why"], r)
r = C.plan("sell", [S("A"), S("B", charge_w=3000.0)], G(grid_w=2500.0), 3000.0); check("ktoś ładuje się z sieci: nikt nie sprzedaje", r["kind"] == "normal" and "żaden zestaw nie sprzedaje" in r["stop"], r)
for kind in ("sell", "grid"):
    r = C.plan(kind, [S("A", soc=60.0), S("B", offline=True)], G(), 3000.0, 100.0); check(f"{kind}: jeden nie odpowiada, wszystkie stają", r["kind"] == "normal" and "Zestaw B" in r["stop"] and set(a for a, _ in act(r).values()) == {"normal"}, r)
r = C.plan("grid", [S("A", soc=50.0), S("B", soc=95.0), S("C", soc=70.0)], G(), 3000.0, 90.0); check("ładowanie: razem do celu, pełny czeka", act(r) == {"A": ("grid", 3000.0), "B": ("hold", 0.0), "C": ("grid", 1500.0)}, r)
r = C.plan("grid", [S("A", soc=50.0), S("B", soc=50.0)], G(grid_w=2000.0, import_limit_w=6000.0), 5000.0, 90.0); check("limit poboru: dom 2 kW, na baterie 4 kW", act(r) == {"A": ("grid", 2000.0), "B": ("grid", 2000.0)}, r)
r = C.plan("grid", [S("A", soc=50.0)], G(grid_w=None, import_limit_w=6000.0), 5000.0, 90.0); check("limit bez odczytu licznika: nie zaczynamy", r["kind"] == "normal", r)
r = C.plan("sell", [S("A", max_discharge_w=None), S("B", cap=0.0)], G(), 3000.0); check("brak mocy i pojemności: prośba o uzupełnienie", "moc" in r["sets"]["A"]["why"] and "pojemność" in r["sets"]["B"]["why"], r)
r = C.plan("hold", [S("A"), S("P", battery=False)], G()); check("wstrzymanie dla wszystkich z baterią", act(r) == {"A": ("hold", 0.0), "P": ("none", 0.0)}, r)
# ---- losowo: zasady nie do złamania
rnd = random.Random(7); bad = []
for n in range(40000):
    k = rnd.randint(1, 5); gs = ["g1", "g2"][: rnd.randint(1, 2)]
    sets = [S("ABCDE"[i], group=rnd.choice(gs), battery=rnd.random() > .1, soc=rnd.choice([None, 0.0, 100.0, rnd.uniform(0, 100)]) if rnd.random() < .3 else rnd.uniform(0, 100), cap=rnd.choice([0.0, 5.0, 15.0, 60.0]),
              floor=rnd.uniform(0, 80), charge_w=rnd.uniform(-9000, 9000), max_charge_w=rnd.choice([None, 0.0, 3000.0, 12000.0]), max_discharge_w=rnd.choice([None, 3000.0, 12000.0]), offline=rnd.random() < .05, grid_kwh=rnd.choice([0.0, 0.0, 0.0, 3.0])) for i in range(k)]
    groups = {g: {"grid_w": rnd.choice([None, rnd.uniform(-20000, 20000)]), "import_limit_w": rnd.choice([None, 10000.0]), "export_limit_w": rnd.choice([None, 8000.0])} for g in gs}
    kind = rnd.choice(["sell", "grid", "hold", "block", "normal", "cos"]); keep = copy.deepcopy((sets, groups))
    r = C.plan(kind, sets, groups, rnd.choice([0.0, 2500.0, 9000.0]), rnd.choice([None, 60.0, 100.0])); a = act(r); by = {s["id"]: s for s in sets}
    acts = {x for x, _ in a.values()}
    err = []
    if (sets, groups) != keep: err.append("zmienione dane wejściowe")
    if {"sell", "grid"} <= acts: err.append("sprzedaż i ładowanie naraz")
    for i, (x, w) in a.items():
        s = by[i]
        if (x in ("sell", "grid")) != (w > 0): err.append("moc bez polecenia")
        if x == "sell" and (s["soc"] <= s["floor"] or s["grid_kwh"] > .5 or w > s["max_discharge_w"] or not s["battery"]): err.append("zła sprzedaż")
        if x == "grid" and (w > s["max_charge_w"] or s["soc"] >= 100 or not s["battery"]): err.append("złe ładowanie")
    if acts & {"sell", "grid"} and any(s["battery"] and (s["offline"] or s["soc"] is None) for s in sets): err.append("praca bez kompletu odczytów")
    for g, d in groups.items():
        mine = [s for s in sets if s["group"] == g and s["battery"]]; go = {a[s["id"]][0] for s in mine}
        for x, other in (("sell", "block"), ("grid", "hold")):
            if x in go and not go <= {x, other}: err.append("bateria przelewa się do baterii")
        if d["grid_w"] is not None:
            base = d["grid_w"] - sum(s["charge_w"] for s in mine); sold = sum(a[s["id"]][1] for s in mine if a[s["id"]][0] == "sell"); got = sum(a[s["id"]][1] for s in mine if a[s["id"]][0] == "grid")
            if sold and d["export_limit_w"] and sold - base > d["export_limit_w"] + 1: err.append("ponad limit oddawania")
            if got and d["import_limit_w"] and got + base > d["import_limit_w"] + 1: err.append("ponad limit poboru")
            if sold and any(s["charge_w"] > 300 for s in mine) and d["grid_w"] > 300: err.append("sprzedaż w trakcie ładowania z sieci")
        elif acts & {"sell", "grid"} and (("sell" in go and d["export_limit_w"]) or ("grid" in go and d["import_limit_w"])): err.append("limit bez licznika")
    if err: bad.append((err, kind, sets, groups, r))
check("40 tys. losowych układów: żadna zasada nie złamana", not bad, bad[:1])

# ---- moduł nie ma jak czegokolwiek wysłać
src = open(C.__file__, encoding="utf-8").read(); calls = {n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
check("brak wywołań usług i poleceń", not calls & {"async_call", "call", "run_command", "_call", "execute", "async_write", "write", "set_value"}, calls)


# ---- opis poleceń i encje dodatkowych falowników
class St:
    def __init__(self, eid, state, **a): self.entity_id, self.state, self.attributes = eid, state, a


class States(dict):
    def async_entity_ids(self, dom=None): return [e for e in self if dom is None or e.startswith(dom + ".")]
    def async_all(self, dom=None): return [self[e] for e in self.async_entity_ids(dom)]


def deye(p, mode="Zero Export To Load"):
    return [St(f"select.{p}_work_mode", mode, options=["Export First", "Zero Export To Load"], friendly_name=f"{p} Work Mode"), St(f"number.{p}_export_surplus_power", "9700", min=0, max=8000, unit_of_measurement="W"),
            St(f"select.{p}_time_of_use", "Week", options=["Disabled", "Week"]), St(f"number.{p}_battery_grid_charging_current", "50", min=0, max=240, unit_of_measurement="A"),
            St(f"number.{p}_battery_max_charging_current", "120", min=0, max=240), St(f"sensor.{p}_battery_voltage", "50.0"), St(f"number.{p}_battery_shutdown_soc", "33" if p == "garaz" else "15")]


def mapped(p):
    return [St(f"select.{p}_ems_mode", "Auto", options=["Auto", "Import AC", "Export AC", "Discharge PV", "No Discharge"], ems_control="map"), St(f"number.{p}_ems_power_limit", "0", min=0, max=10000)]


def hass(*groups, others=(), mine=()):
    st, ents, entries = States(), {}, []
    for p, rows, extra, plat in groups:
        entries.append(types.SimpleNamespace(entry_id=p, domain="bms_komp_dec", data={"kind": "inverter", "extra": extra}, options={}))
        for s in rows:
            st[s.entity_id] = s; ents[s.entity_id] = types.SimpleNamespace(entity_id=s.entity_id, config_entry_id=p, device_id=f"dev_{p}", platform=plat, unique_id=s.entity_id, disabled_by=None)
    h = types.SimpleNamespace(states=st, data={H.OTHERS_KEY: (tuple(others), tuple(mine))}, config_entries=types.SimpleNamespace(async_entries=lambda d=None: entries))
    er = sys.modules["homeassistant.helpers.entity_registry"]; er.async_get = lambda _h: types.SimpleNamespace(entities=ents, async_get=ents.get, async_get_entity_id=lambda *a: None)
    H.reset_foreign(); B.reset_cache(); return h


h = hass(("inverter", deye("inverter"), False, "bms_komp_dec"), ("garaz", deye("garaz"), True, "bms_komp_dec"), ("hala", mapped("hala"), True, "bms_komp_dec"))
val = lambda rows: {x["eid"]: x["value"] for x in rows}
s, n = C.steps_for(h, "select.garaz_work_mode", "sell", 6000.0); check("Deye: sprzedaż", val(s) == {"select.garaz_work_mode": "Export First", "number.garaz_export_surplus_power": "6000 W"} and not n, (s, n))
s, n = C.steps_for(h, "select.garaz_work_mode", "sell", 12000.0); check("Deye: moc przycięta do zakresu falownika", val(s)["number.garaz_export_surplus_power"] == "8000 W", s)
s, n = C.steps_for(h, "select.garaz_work_mode", "grid", 3000.0); check("Deye: ładowanie z sieci", val(s) == {"number.garaz_battery_grid_charging_current": "60 A", "select.garaz_time_of_use": "Disabled"}, (s, n))
s, n = C.steps_for(h, "select.garaz_work_mode", "normal", 0); check("Deye: zwykła praca", val(s) == {"select.garaz_work_mode": "Zero Export To Load", "select.garaz_time_of_use": "Week"}, s)
s, n = C.steps_for(h, "select.hala_ems_mode", "grid", 4000.0); check("inna marka: ładowanie", val(s) == {"number.hala_ems_power_limit": "4000", "select.hala_ems_mode": "Import AC"}, (s, n))
s, n = C.steps_for(h, "select.hala_ems_mode", "hold", 0); check("inna marka: wstrzymanie", val(s) == {"select.hala_ems_mode": "No Discharge"}, (s, n))
for e in ("", "select.brak_work_mode", "select.garaz_work_mode_2"):
    s, n = C.steps_for(h, e, "sell", 5000.0); check(f"bez encji: uwaga zamiast poleceń ({e})", s == [] and n, (s, n))
del h.states["number.garaz_export_surplus_power"]; s, n = C.steps_for(h, "select.garaz_work_mode", "sell", 5000.0); check("brak jednej encji: nie bierzemy jej z innego falownika", s == [] and "export_surplus_power" in n, (s, n))

# sterowany falownik nie może „pożyczyć” encji od dodatkowego
main = [x for x in deye("inverter") if not x.entity_id.startswith(("number.inverter_export", "select.inverter_work", "select.inverter_time", "number.inverter_battery_shutdown", "number.inverter_battery_grid"))]
h = hass(("hala", mapped("hala"), True, "bms_komp_dec"), ("garaz", deye("garaz"), True, "bms_komp_dec"), ("inverter", main, False, "bms_komp_dec"))
check("zastępcze encje sterujące nie z dodatkowych falowników", all("garaz" not in I.resolve(h, {}, r) and "hala" not in I.resolve(h, {}, r) for r in ("work_mode", "export_surplus", "tou_select", "charge_current")), [I.resolve(h, {}, r) for r in ("work_mode", "export_surplus", "tou_select")])
check("marka sterowanego nie z dodatkowego", B.detect(h, {}) == B.DEYE and B.role_eid(h, {}, B.MAPPED, "mode") is None, B.detect(h, {}))
FL = importlib.import_module("custom_components.bms_komp_dec.inverter_floor"); check("próg baterii nie z dodatkowego", FL._prefix(h) == "inverter", FL._prefix(h))
GL = importlib.import_module("custom_components.bms_komp_dec.gridlimit"); check("prąd ładowania nie z dodatkowego", GL.grid_charge_current_eid(h, {}) is None, GL.grid_charge_current_eid(h, {}))
h = hass(("gw", mapped("gw"), False, "goodwe"), ("inverter", main, False, "bms_komp_dec"), others=("select.gw_ems_mode",), mine=("sensor.inverter_battery_voltage",))
check("falownik z innej integracji też poza sterowaniem", "number.gw_ems_power_limit" in H.foreign_entities(h) and B.detect(h, {}) == B.DEYE and not {e for e in H.foreign_entities(h) if "inverter" in e}, H.foreign_entities(h))
check("jeden falownik: nic nie wykluczone", not H.foreign_entities(hass(("inverter", deye("inverter"), False, "bms_komp_dec"))))

# ---- ustawienia
rt = types.SimpleNamespace(state={}, log=types.SimpleNamespace(add=lambda *a: None), _save_state=lambda: None); t = C.FleetTrial(rt)
check("domyślnie włączony, bez drugiego falownika nic nie pokazuje", t.on and t.view() is None)
t.set({"on": False, "export_kw": "10,5"}); check("ustawienia", not t.on and rt.state["fleet_trial"]["export_kw"] == 10.5)
for bad_v in ("abc", -1, 5000, "nan", "inf"):
    try: t.set({"export_kw": bad_v}); check(f"zły limit przyjęty: {bad_v}", False)
    except ValueError: check("zły limit odrzucony", True)
sets = [S("B", main=False, soc=50.0, charge_w=2000.0)]
t._track(sets, G(grid_w=2600.0), 1000.0); t._track(sets, G(grid_w=2600.0), 1090.0); check("energia z sieci w baterii innego zestawu", t.mem()["grid"]["B"] == 0.05, t.mem()["grid"])
sets[0]["charge_w"] = -1000.0; t._track(sets, G(grid_w=-1000.0), 1180.0); check("sprzedaż jej nie zmniejsza", t.mem()["grid"]["B"] == 0.05); t._track(sets, G(grid_w=100.0), 1270.0); check("dom ją zużywa", t.mem()["grid"]["B"] == 0.025, t.mem()["grid"])
check("moc baterii w konfiguracji", F.sanitize({"clusters": [{"id": "k1"}], "batteries": [{"id": "b1", "cluster": "k1", "power_kw": "8.5"}]})["batteries"][0]["power_kw"] == 8.5)
print(f"FLEETCTL PASS={PASS} FAIL={FAIL}"); sys.exit(1 if FAIL else 0)
