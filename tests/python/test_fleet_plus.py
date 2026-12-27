"""Flota: wyszukiwanie falowników, sieć/dom/produkcja, kody błędów, historia alarmów."""
import sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import fleet as F
from custom_components.bms_komp_dec.monitor import fault_text


def E(eid, dev, unit="", dc="", name=None):
    return {"eid": eid, "device_id": dev, "device": name or dev, "unit": unit, "dc": dc}


def inverter(p, dev, name, soc=True):
    out = [E(f"sensor.{p}_pv_power", dev, "W", "power", name), E(f"sensor.{p}_pv1_power", dev, "W", "power", name),
           E(f"sensor.{p}_grid_power", dev, "W", "power", name), E(f"sensor.{p}_grid_l1_power", dev, "W", "power", name),
           E(f"sensor.{p}_load_power", dev, "W", "power", name), E(f"sensor.{p}_radiator_temperature", dev, "°C", "temperature", name),
           E(f"sensor.{p}_battery_temperature", dev, "°C", "temperature", name), E(f"select.{p}_work_mode", dev, name=name),
           E(f"sensor.{p}_today_production", dev, "kWh", "energy", name), E(f"sensor.{p}_total_production", dev, "kWh", "energy", name),
           E(f"sensor.{p}_device_fault", dev, name=name)]
    if soc:
        out += [E(f"sensor.{p}_battery", dev, "%", "battery", name), E(f"sensor.{p}_battery_power", dev, "W", "power", name)]
    return out


ENT = (inverter("inverter", "d1", "Deye 1") + inverter("inverter_2", "d2", "Deye 2", soc=False)
       + [E("sensor.telefon_battery_level", "phone", "%", "battery"), E("sensor.drzwi_battery", "zig", "%", "battery"),
          E("sensor.bms_pv_power", "ems", "W", "power"), E("sensor.bms_battery_soc", "ems", "%", "battery"),
          E("sensor.pylon_battery_soc", "bat", "%", "battery", "Pylontech"), E("sensor.pylon_battery_power", "bat", "W", "power", "Pylontech"),
          E("sensor.pylon_battery_temperature", "bat", "°C", "temperature", "Pylontech"),
          E("sensor.szablon_pv_power", "", "W", "power")])

got = F.discover(ENT, {})
inv = {x["name"]: x for x in got["inverters"]}
check("znajduje dwa falowniki (bez EMS, telefonu i czujników drzwi)", sorted(inv) == ["Deye 1", "Deye 2"], sorted(inv))
a = inv["Deye 1"]
check("dobiera encje falownika", (a["pv_eid"], a["grid_eid"], a["load_eid"], a["temp_eid"], a["mode_eid"], a["day_eid"], a["fault_eid"]) ==
      ("sensor.inverter_pv_power", "sensor.inverter_grid_power", "sensor.inverter_load_power", "sensor.inverter_radiator_temperature",
       "select.inverter_work_mode", "sensor.inverter_today_production", "sensor.inverter_device_fault"), a)
bats = {b["soc_eid"]: b for b in got["batteries"]}
check("baterie: z falownika i osobna, bez telefonu i drzwi", sorted(bats) == ["sensor.inverter_battery", "sensor.pylon_battery_soc"], sorted(bats))
check("bateria: moc i temperatura", bats["sensor.pylon_battery_soc"]["power_eid"] == "sensor.pylon_battery_power"
      and bats["sensor.inverter_battery"]["temp_eid"] == "sensor.inverter_battery_temperature", bats)
again = F.discover(ENT, {"inverters": [{"pv_eid": "sensor.inverter_pv_power"}], "batteries": [{"soc_eid": "sensor.pylon_battery_soc"}]})
check("skonfigurowanych nie proponuje drugi raz", [x["name"] for x in again["inverters"]] == ["Deye 2"]
      and [b["soc_eid"] for b in again["batteries"]] == ["sensor.inverter_battery"], again)

CFG = {"clusters": [{"id": "k1", "name": "Dom", "meter": "master"}, {"id": "k2", "name": "Stodoła"}],
       "inverters": [
           {"id": "a", "name": "A", "cluster": "k1", "role": "master", "pv_eid": "sensor.a_pv", "grid_eid": "sensor.a_g", "load_eid": "sensor.a_l", "day_eid": "sensor.a_d", "fault_eid": "sensor.a_f", "kwp": "6,5"},
           {"id": "b", "name": "B", "cluster": "k1", "role": "slave", "pv_eid": "sensor.b_pv", "grid_eid": "sensor.b_g", "load_eid": "sensor.b_l", "day_eid": "sensor.b_d", "kwp": -3},
           {"id": "c", "name": "C", "cluster": "k2", "role": "single", "pv_eid": "sensor.c_pv", "grid_eid": "sensor.c_g", "load_eid": "sensor.c_l"}],
       "batteries": [{"id": "x", "name": "X", "cluster": "k1", "soc_eid": "sensor.x_s", "power_eid": "sensor.x_p"},
                     {"id": "y", "name": "Y", "cluster": "k1", "soc_eid": "sensor.y_s", "power_eid": "sensor.y_p"}]}
VALS = {"sensor.a_pv": 3.0, "sensor.b_pv": 2.0, "sensor.c_pv": 1.0, "sensor.a_g": 1.5, "sensor.b_g": 9.0, "sensor.c_g": -0.5,
        "sensor.a_l": 2.0, "sensor.b_l": 7.0, "sensor.c_l": 0.4, "sensor.a_d": 12.0, "sensor.b_d": 8.0, "sensor.x_s": 60, "sensor.x_p": 1.0,
        "sensor.y_s": 80, "sensor.y_p": -0.25}
V = {k: {"v": v, "s": str(v)} for k, v in VALS.items()}
V["sensor.a_f"] = {"v": None, "s": "F64"}
r = F.evaluate(CFG, V, describe=fault_text)
t = r["totals"]
check("sieć i dom: klaster „tylko master” bierze mastera, reszta sumowana", t["grid_kw"] == 1.0 and t["load_kw"] == 2.4, t)
dflt = F.evaluate({**CFG, "clusters": [{"id": "k1", "name": "Dom"}, {"id": "k2", "name": "Stodoła"}]}, V)["totals"]
check("domyślnie sieć i dom to suma wszystkich falowników", dflt["grid_kw"] == 10.0 and dflt["load_kw"] == 9.4, dflt)
check("moc baterii i produkcja dziś", t["battery_kw"] == 0.75 and t["today_kwh"] == 20.0, t)
check("SOC bez podanych pojemności: zwykła średnia", t["soc"] == 70.0, t)
ra = r["clusters"][0]["inverters"][0]
check("wiersz falownika: sieć, dom, dziś, moc paneli", (ra["grid_kw"], ra["load_kw"], ra["today_kwh"], ra["kwp"]) == (1.5, 2.0, 12.0, 6.5) and r["clusters"][0]["inverters"][1]["kwp"] == 0, ra)
fa = [i for i in r["issues"] if "F64" in i["text"]]
check("kod błędu z opisem", len(fa) == 1 and "radiatora" in fa[0]["text"] and "F64" in fa[0]["id"], r["issues"])
for ok_state in ("OK", "0", "none", "unavailable", "No fault"):
    V["sensor.a_f"] = {"v": None, "s": ok_state}
    check(f"„{ok_state}” to nie błąd", not [i for i in F.evaluate(CFG, V)["issues"] if ":fault_" in i["id"]])

# historia alarmów
log = []
one = [{"id": "k1:fault_a:F64", "cluster": "k1", "level": "warn", "text": "F64"}]
check("nowy alarm trafia do historii", F.update_log(log, one, 1000.0) and log[0]["start"] == 1000.0 and log[0]["end"] is None, log)
check("trwający alarm nie dubluje", F.update_log(log, one, 1060.0) is False and len(log) == 1)
check("koniec alarmu zapisany", F.update_log(log, [], 1200.0) and log[0]["end"] == 1200.0, log)
check("powrót po chwili to ten sam wpis", F.update_log(log, one, 1500.0) and len(log) == 1 and log[0]["end"] is None, log)
F.update_log(log, [], 1600.0)
check("po dłuższej przerwie nowy wpis", F.update_log(log, one, 5000.0) and len(log) == 2, log)
for i in range(300):
    F.update_log(log, [{"id": f"x{i}", "text": "t"}], 10000.0 + i * 1000)
check("historia ma limit", len(log) == F.LOG_MAX, len(log))


# porównanie produkcji (pełne doby przed dziś)
from datetime import date, timedelta
today = date(2026, 12, 23)
D = lambda v, n=30: {(today - timedelta(days=i)).isoformat(): v for i in range(1, n + 1)}
inv3 = [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}, {"id": "c", "name": "C"}]
daily = {"a": {**D(10.0), today.isoformat(): 99.0}, "b": D(9.5), "c": D(5.0)}
cmpx = {r["id"]: r for r in F.compare(inv3, daily, today)["rows"]}
check("suma 7 i 30 pełnych dni (bez dzisiaj)", (cmpx["a"]["d7"], cmpx["a"]["d30"], cmpx["a"]["days30"]) == (70.0, 300.0, 30), cmpx["a"])
check("słabszy wskazany, zbliżone nie", cmpx["c"]["weak"] and not cmpx["a"]["weak"] and not cmpx["b"]["weak"] and cmpx["c"]["gap_pct"] == 49, cmpx)
kw = [{"id": "a", "name": "A", "kwp": 10}, {"id": "c", "name": "C", "kwp": 5}]
res = F.compare(kw, daily, today)
check("z mocą paneli porównanie na 1 kWp", res["per_kwp"] and not any(r["weak"] for r in res["rows"]), res)
short = F.compare(inv3, {"a": D(10.0, 2), "b": D(10.0, 2), "c": D(1.0, 2)}, today)
check("za mało wspólnych dni → bez werdyktu", not any(r["weak"] for r in short["rows"]) and short["common_days"] == 2, short)
new = F.compare(inv3, {"a": D(10.0), "b": D(10.0), "c": D(10.0, 5)}, today)
check("nowy falownik porównany po wspólnych dniach, nie po sumie", not any(r["weak"] for r in new["rows"]) and new["common_days"] == 5, new)
check("jeden falownik z danymi → bez werdyktu", not any(r["weak"] for r in F.compare(inv3[:1], daily, today)["rows"]))


async def runtime_part():
    hass, c, opt, rt = build()
    from datetime import timedelta
    S = hass.states
    S.set("sensor.a_pv", "3000", {"unit_of_measurement": "W"}); S.set("sensor.a_g", "1500", {"unit_of_measurement": "W"})
    S.set("sensor.a_d", "12000", {"unit_of_measurement": "Wh"}); S.set("sensor.a_f", "F64")
    now = at(2026, 12, 23, 12, 0)
    rt.fleet_set({"clusters": [{"id": "k1", "name": "Dom"}], "inverters": [{"id": "a", "name": "A", "cluster": "k1", "role": "single",
                  "pv_eid": "sensor.a_pv", "grid_eid": "sensor.a_g", "day_eid": "sensor.a_d", "fault_eid": "sensor.a_f"}], "batteries": []})
    res = rt.fleet_get()
    check("jednostki przeliczone (W→kW, Wh→kWh)", res["totals"]["pv_kw"] == 3.0 and res["totals"]["grid_kw"] == 1.5 and res["totals"]["today_kwh"] == 12.0, res["totals"])
    await rt.fleet_tick(now)
    await rt.fleet_tick(now + timedelta(minutes=1))
    log = rt.fleet_get()["log"]
    check("historia w odczycie floty", len(log) == 1 and "F64" in log[0]["text"] and log[0]["end"] is None, log)
    rt.state["fleet_log"] = "śmieci"
    await rt.fleet_tick(now)
    check("zepsuty zapis historii nie wywraca floty", isinstance(rt.state["fleet_log"], list) and len(rt.fleet_get()["log"]) == 1)

    calls = []

    async def stats(eids, start, end):
        calls.append(list(eids))
        return {"sensor.a_d": {(now - timedelta(days=1)).strftime("%Y-%m-%dT10"): 4000.0, (now - timedelta(days=1)).strftime("%Y-%m-%dT11"): 2000.0}}
    rt._bill_stats = stats
    r1 = await rt.fleet_compare(now)
    r2 = await rt.fleet_compare(now + timedelta(minutes=5))
    check("produkcja z rejestratora w kWh (Wh przeliczone), zapytanie raz na godzinę", r1["rows"][0]["d7"] == 6.0 and r2 == r1 and len(calls) == 1, (r1, calls))

    async def boom(eids, start, end):
        raise RuntimeError("brak rejestratora")
    rt._bill_stats = boom
    r3 = await rt.fleet_compare(now + timedelta(hours=2))
    check("brak rejestratora → puste porównanie, nie błąd", r3["rows"] == [] and r3.get("error"), r3)


async def discover_own_inverter():
    """Falownik skonfigurowany przez naszą integrację (platforma bms_komp_dec) musi być znajdowany; encje EMS (bms_*) nie."""
    import types, sys as _s, re, pathlib, yaml
    from custom_components.bms_komp_dec import discover as D
    import homeassistant.helpers as helpers
    hass, c, opt, rt = build()
    defs = yaml.safe_load((pathlib.Path(D.__file__).parent / "direct" / "inverter_definitions" / "deye_p3.yaml").read_text())
    want = {"PV Power", "Grid Power", "Load Power", "Battery", "Battery Power", "Battery Temperature", "Temperature", "DC Temperature",
            "Work Mode", "Today Production", "Total Production", "Device Fault", "Device Alarm", "Battery 1 MOS Temperature", "PV1 Power"}
    reg = {}
    for group in defs["parameters"]:
        for it in group.get("items", []):
            name = it.get("name")
            if name not in want:
                continue
            dom = "select" if name == "Work Mode" else "sensor"
            eid = f"{dom}.inverter_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
            hass.states.set(eid, "1", {"unit_of_measurement": it.get("uom", "")})
            reg[eid] = "dev1"
    hass.states.set("sensor.bms_pv_power", "1", {"unit_of_measurement": "W"}); reg["sensor.bms_pv_power"] = "ems"
    ent = lambda eid: types.SimpleNamespace(platform="bms_komp_dec", device_id=reg[eid], disabled_by=None) if eid in reg else None
    mods = {"entity_registry": types.SimpleNamespace(async_get=lambda h: types.SimpleNamespace(async_get=ent)),
            "device_registry": types.SimpleNamespace(async_get=lambda h: types.SimpleNamespace(
                async_get=lambda i: types.SimpleNamespace(name="inverter" if i == "dev1" else "EMS", name_by_user=None)))}
    saved = {k: (_s.modules.get("homeassistant.helpers." + k), getattr(helpers, k, None)) for k in mods}
    for k, v in mods.items():
        _s.modules["homeassistant.helpers." + k] = v; setattr(helpers, k, v)
    try:
        got = await D.async_fleet_discover(hass, {})
    finally:
        for k, (m, attr) in saved.items():
            if m is None: _s.modules.pop("homeassistant.helpers." + k, None)
            else: _s.modules["homeassistant.helpers." + k] = m
            if attr is None: delattr(helpers, k)
            else: setattr(helpers, k, attr)
    x = got["inverters"][0] if got["inverters"] else {}
    check("falownik dodany przez naszą integrację jest znajdowany z kompletem encji", len(got["inverters"]) == 1 and x == {
        "name": "inverter", "pv_eid": "sensor.inverter_pv_power", "grid_eid": "sensor.inverter_grid_power", "load_eid": "sensor.inverter_load_power",
        "temp_eid": "sensor.inverter_dc_temperature", "mode_eid": "select.inverter_work_mode", "day_eid": "sensor.inverter_today_production",
        "fault_eid": "sensor.inverter_device_fault", "batt_eid": "sensor.inverter_battery_power"}, got)
    check("i jego bateria", [(b["soc_eid"], b["power_eid"], b["temp_eid"]) for b in got["batteries"]] ==
          [("sensor.inverter_battery", "sensor.inverter_battery_power", "sensor.inverter_battery_temperature")], got["batteries"])


asyncio_run = __import__("asyncio").run
asyncio_run(runtime_part())
asyncio_run(discover_own_inverter())
print(f"FLEET+ PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
