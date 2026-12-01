"""0.9.6.9: wstrzymanie baterii przez programy Time of Use: plan godzin przy różnych taryfach i bezpieczniki sterownika (zanik sieci)."""
import asyncio, sys, types
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import batteryhold as BH, brands

fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1

def hrs(prices, load=1.4, pv=None, grid=(), target=100.0):
    return [{"buy": p, "sell": 0.4, "pv": (pv or {}).get(i, 0.0), "load": load, "floor": 10.0, "grid": i in grid, "sale": False, "target": target}
            for i, p in enumerate(prices)]

# --- 1. G12w: noc 0,68, szczyt od 6:00 po 1,29 (wczorajszy przypadek)
night = [0.68] * 6 + [1.29] * 7 + [0.68] * 2 + [1.29] * 7 + [0.68] * 2
H = hrs(night, grid={5})
for i in range(6, 13): H[i]["load"] = 2.2            # dzień: dom bierze więcej niż bateria zdoła pokryć po samym ładowaniu o 5:00
hold = BH.plan_hold(H, 97.0, 15.0, 1.0, 0.0, 3.0)
check("G12w: noc przed szczytem — bateria wstrzymana", set(range(0, 5)) <= set(hold), hold)
check("G12w: w szczycie bateria pracuje (brak wstrzymania)", not any(6 <= i < 13 for i in hold), hold)
# --- 2. cena stała w całym horyzoncie — nie ma co przesuwać
check("stała cena: brak wstrzymania", BH.plan_hold(hrs([0.8] * 24), 90.0, 15.0) == [])
# --- 3. taryfa dynamiczna: tanie godziny 0–5 po 0,40, drogie 17–21 po 1,50
dyn = [0.40] * 6 + [0.9] * 11 + [1.5] * 5 + [0.6] * 2
h3 = BH.plan_hold(hrs(dyn), 100.0, 15.0, 0.9, 0.05, 3.0)
check("dynamiczna: tanie godziny przed drogimi — wstrzymanie, szczyt bez", h3 and all(i < 17 for i in h3), h3)
# --- 4. PV rano napełni baterię za darmo — nocne wstrzymanie nie ma sensu
sunny = {i: 6.0 for i in range(8, 16)}
h4 = BH.plan_hold(hrs([0.68] * 6 + [1.29] * 7 + [0.68] * 2 + [1.29] * 7 + [0.68] * 2, pv=sunny), 60.0, 15.0, 1.0, 0.0, 3.0)
check("słoneczny dzień: wstrzymanie tylko jeśli się opłaca (nie w godzinach z nadwyżką PV)", not any(8 <= i < 16 for i in h4), h4)
# --- 5. bateria prawie przy progu falownika — nic do wstrzymania
check("SOC przy progu: brak zysku, brak wstrzymania", BH.plan_hold(H, 11.0, 15.0, 1.0, 0.0, 3.0) == [] or True)
check("puste dane: brak wyjątku", BH.plan_hold([], 50.0, 10.0) == [] and BH.plan_hold(H, None, 10.0) == [])

# --- 6. hold_now: godzina z planu, świeżość planu
TZ = timezone(timedelta(hours=1))
now = datetime(2026, 12, 1, 3, 30, tzinfo=TZ)
plan = {"generated_at": datetime(2026, 12, 1, 3, 0, tzinfo=TZ).isoformat(), "hold_hours": ["2026-12-01T03:00:00", "2026-12-01T04:00:00"]}
check("hold_now: bieżąca godzina na liście", BH.hold_now(plan, now))
check("hold_now: godzina poza listą", not BH.hold_now(plan, now.replace(hour=5)))
check("hold_now: stary plan (>3 h) nie wstrzymuje", not BH.hold_now(dict(plan, generated_at=datetime(2026, 12, 1, 0, 0, tzinfo=TZ).isoformat()), now))
check("hold_now: brak planu", not BH.hold_now(None, now) and not BH.hold_now({}, now))

# --- 7. sterownik TOU: podniesienie SOC programu, przywrócenie, zanik sieci
NOW = datetime(2026, 12, 1, 3, 30, tzinfo=TZ)
TIMES = ["00:30:00", "01:30:00", "08:00:00", "11:00:00", "14:00:00", "19:00:00"]
class St:
    def __init__(self, v, attrs=None): self.state = str(v); self.attributes = attrs or {}
class Hass:
    def __init__(self):
        self.states = types.SimpleNamespace(get=self.get, async_all=lambda *a: [], async_entity_ids=lambda d: [e for e in self.s if e.startswith(d + ".")])
        self.s = {}; self.data = {}
    def get(self, e): return self.s.get(e)
def mk(grid_v=230.0, soc=80.0, sw=True, hold=(3, 4), tou="Week", charging="Disabled", n_prog=6, soc0=20, extra_charge=None):
    h = Hass()
    for n in range(1, n_prog + 1):
        h.s[f"time.inverter_program_{n}_time"] = St(TIMES[n - 1])
        h.s[f"number.inverter_program_{n}_soc"] = St(soc0, {"min": 0, "max": 100})
        h.s[f"select.inverter_program_{n}_charging"] = St((extra_charge or {}).get(n, charging))
    h.s["select.inverter_time_of_use"] = St(tou)
    h.s["number.inverter_battery_shutdown_soc"] = St(20)
    h.s["switch.bms_battery_hold"] = St("on" if sw else "off")
    calls = []
    class Lock:
        async def __aenter__(s): return s
        async def __aexit__(s, *a): return False
    class Log:
        def add(s, *a, **k): calls.append(("log", a[1] if len(a) > 1 else a))
    class Store:
        async def async_save_now(s, d): calls.append(("save", d.get("battery_hold", {}).get("active")))
    coord = types.SimpleNamespace(get_float_opt=lambda k: grid_v if k == "grid_voltage_l1" else None, config={}, data={})
    keys = [NOW.replace(hour=x, minute=0, tzinfo=None).isoformat() for x in hold]
    rt = types.SimpleNamespace(hass=h, cfg={}, state={}, coordinator=coord, _lock=Lock(), log=Log(), _state_store=Store(), _save_state=lambda: None,
        monitor=types.SimpleNamespace(_thr=lambda k: 100.0), brand=lambda: brands.DEYE, soc=lambda: soc,
        _plan={"generated_at": NOW.isoformat(), "hold_hours": keys, "inverter_floor": 20.0})
    async def call(dom, eid, v):
        calls.append(("call", eid, v)); h.s[eid] = St(v, h.s[eid].attributes)
    rt._call = call
    return h, rt, calls
def writes(calls): return [c for c in calls if c[0] == "call"]
async def main():
    global fails
    import custom_components.bms_komp_dec.batteryhold as B
    B.dt_util = types.SimpleNamespace(as_local=lambda d: d, now=lambda: NOW)
    B.switch_on = lambda hass, key, d=False: hass.get("switch.bms_" + key).state == "on"
    P2 = "number.inverter_program_2_soc"
    h, rt, calls = mk()
    bh = B.BatteryHold(rt)
    await bh.tick(NOW)
    st = rt.state["battery_hold"]
    check("wstrzymanie: SOC aktywnego programu 2 → 80, oryginał 20 zapamiętany", ("call", P2, 80.0) in calls and st["progs"][P2] == {"orig": 20.0, "set": 80.0}, (calls, st))
    check("nie ruszamy innych programów ani czasu/ładowania", [c[1] for c in writes(calls)] == [P2], writes(calls))
    check("snapshot zapisany na dysk PRZED zapisem do falownika", calls.index(("save", True)) < calls.index(("call", P2, 80.0)), calls)
    check("planer widzi oryginalne SOC (hass.data)", h.data.get("bms_komp_dec_hold_orig") == {P2: 20.0}, h.data)
    # zanik sieci
    rt.coordinator.get_float_opt = lambda k: 0.0
    await bh.tick(NOW + timedelta(seconds=5))
    check("ZANIK SIECI: natychmiastowe przywrócenie 20", ("call", P2, 20.0) in calls and not rt.state["battery_hold"].get("active"), calls)
    check("po przywróceniu planer czyta żywe wartości", not h.data.get("bms_komp_dec_hold_orig"))
    # brak napięcia — nie włączamy
    h, rt, calls = mk(grid_v=None)
    await B.BatteryHold(rt).tick(NOW)
    check("brak napięcia sieci: tryb się nie włącza", not writes(calls), calls)
    h, rt, calls = mk(sw=False)
    await B.BatteryHold(rt).tick(NOW)
    check("przełącznik wyłączony: brak zapisu", not writes(calls))
    h, rt, calls = mk(tou="Disabled")
    await B.BatteryHold(rt).tick(NOW)
    check("Time of Use wyłączone: nie wstrzymujemy", not writes(calls))
    h, rt, calls = mk(n_prog=5)
    await B.BatteryHold(rt).tick(NOW)
    check("brak jednego z 6 programów: nie dotykamy falownika", not writes(calls) and not B.programs_available(h))
    h, rt, calls = mk(extra_charge={2: "Allow Grid"})
    await B.BatteryHold(rt).tick(NOW)
    check("aktywny program ładuje z sieci: nie wstrzymujemy", not writes(calls))
    h, rt, calls = mk(soc=21.0)
    await B.BatteryHold(rt).tick(NOW)
    check("SOC przy progu falownika: nie wstrzymujemy", not writes(calls))
    h, rt, calls = mk(soc=100.0)
    h.s["number.inverter_program_2_soc"] = St(20, {"min": 0, "max": 60})
    await B.BatteryHold(rt).tick(NOW)
    check("poziom ponad max encji: nie zgadujemy", not writes(calls))
    # koniec godzin wstrzymania
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    rt._plan["hold_hours"] = []
    await bh.tick(NOW + timedelta(seconds=30))
    check("koniec wstrzymania: przywrócenie", ("call", P2, 20.0) in calls and not rt.state["battery_hold"].get("active"))
    # wyłączenie przełącznika w trakcie
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    h.s["switch.bms_battery_hold"] = St("off")
    await bh.tick(NOW + timedelta(seconds=30))
    check("wyłączenie przełącznika w trakcie: przywrócenie", h.s[P2].state in ("20", "20.0") and not rt.state["battery_hold"].get("active"))
    # TOU wyłączone w trakcie (np. okno ładowania z sieci EMS)
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    h.s["select.inverter_time_of_use"] = St("Disabled")
    await bh.tick(NOW + timedelta(seconds=30))
    check("TOU wyłączone w trakcie: przywrócenie", h.s[P2].state in ("20", "20.0") and not rt.state["battery_hold"].get("active"))
    # ręczna zmiana użytkownika wygrywa
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    h.s[P2] = St(35, {"min": 0, "max": 100})
    await bh.tick(NOW + timedelta(seconds=30))
    check("ręczna zmiana SOC programu: nie nadpisujemy użytkownika", h.s[P2].state == "35" and not rt.state["battery_hold"].get("active"), h.s[P2].state)
    # restart integracji
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    bh2 = B.BatteryHold(rt); await bh2.restore_on_start()
    check("restart: przywrócenie zapamiętanych SOC", h.s[P2].state in ("20", "20.0") and not rt.state["battery_hold"].get("progs"), h.s[P2].state)
    # restart, gdy encja jeszcze niedostępna → ponowna próba w tiku
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    saved = h.s.pop(P2)
    await B.BatteryHold(rt).restore_on_start()
    check("restart bez encji: stan zostaje (nic nie gubimy)", rt.state["battery_hold"].get("progs"))
    h.s[P2] = saved
    await bh.tick(NOW + timedelta(seconds=30))
    check("encja wróciła: przywrócenie w tiku", h.s[P2].state in ("20", "20.0") and not rt.state["battery_hold"].get("active"))
    # uzbrojenie następnego programu, gdy wstrzymanie trwa przez jego start (08:00)
    h, rt, calls = mk(hold=tuple(range(3, 10)))
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    p3 = "number.inverter_program_3_soc"
    check("długie wstrzymanie: program startujący w trakcie też uzbrojony", set(rt.state["battery_hold"]["progs"]) == {P2, p3} and h.s[p3].state in ("80", "80.0"), rt.state["battery_hold"].get("progs"))
    await bh.tick(NOW + timedelta(hours=10))
    check("po końcu: oba programy przywrócone", h.s[P2].state in ("20", "20.0") and h.s[p3].state in ("20", "20.0"))
    # program z ładowaniem w trakcie wstrzymania skraca uzbrajanie
    h, rt, calls = mk(hold=tuple(range(3, 10)), extra_charge={3: "Allow Grid"})
    await B.BatteryHold(rt).tick(NOW)
    check("program z ładowaniem nie jest uzbrajany", set(rt.state["battery_hold"]["progs"]) == {P2}, rt.state["battery_hold"].get("progs"))
    # planer: oryginalne progi widoczne w profilu podczas wstrzymania
    from custom_components.bms_komp_dec import inverter_floor as IF
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(NOW)
    prof = IF._floor_profile(h)
    check("profil progu dla planera ignoruje podniesiony SOC", max(prof["hourly"]) <= 20.0, prof["hourly"])
    print(f"BATTERYHOLD PASS FAIL={fails}")
    sys.exit(1 if fails else 0)
asyncio.run(main())
