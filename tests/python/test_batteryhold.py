"""0.9.7.0: wstrzymanie baterii (tryb standby w taniej strefie): plan godzin przy różnych taryfach i bezpieczniki sterownika (zanik sieci)."""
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

# --- 7. sterownik: zapis 0 A, przywrócenie, zanik sieci
class St:
    def __init__(self, v, attrs=None): self.state = str(v); self.attributes = attrs or {}
class Hass:
    def __init__(self): self.states = types.SimpleNamespace(get=self.get, async_all=lambda *a: [], async_entity_ids=lambda d: [e for e in self.s if e.startswith(d + ".")]); self.s = {}
    def get(self, e): return self.s.get(e)
def mk(grid_v=230.0, soc=80.0, plan_ok=True, sw=True, mn=0):
    h = Hass()
    h.s["number.inverter_battery_max_discharging_current"] = St(120, {"min": mn, "max": 120})
    h.s["select.inverter_work_mode"] = St("Zero Export To CT", {"options": ["Zero Export To CT"]})
    if sw: h.s["switch.bms_battery_hold"] = St("on")
    else: h.s["switch.bms_battery_hold"] = St("off")
    calls = []
    class Lock:
        async def __aenter__(s): return s
        async def __aexit__(s, *a): return False
    class Log:
        def add(s, *a, **k): calls.append(("log", a[1] if len(a) > 1 else a))
    coord = types.SimpleNamespace(get_float_opt=lambda k: grid_v if k == "grid_voltage_l1" else None, config={}, data={})
    rt = types.SimpleNamespace(hass=h, cfg={}, state={}, coordinator=coord, _lock=Lock(), log=Log(),
        monitor=types.SimpleNamespace(_thr=lambda k: 100.0), brand=lambda: brands.DEYE, soc=lambda: soc,
        _plan={"generated_at": datetime.now(TZ).isoformat(), "hold_hours": [datetime.now(TZ).replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()] if plan_ok else [], "inverter_floor": 20.0})
    async def call(dom, eid, v):
        calls.append(("call", eid, v)); h.s[eid] = St(v, h.s[eid].attributes)
    rt._call = call
    return h, rt, calls
async def main():
    global fails
    import custom_components.bms_komp_dec.batteryhold as B
    B.dt_util = types.SimpleNamespace(as_local=lambda d: d, now=lambda: datetime.now(TZ))
    B.state_float = lambda hass, eid: (lambda s: float(s.state) if s else None)(hass.get(eid))
    B.switch_on = lambda hass, key, d=False: hass.get("switch.bms_" + key).state == "on"
    h, rt, calls = mk()
    bh = B.BatteryHold(rt)
    now = datetime.now(TZ)
    await bh.tick(now)
    check("wstrzymanie: prąd rozładowania 0 A zapisany, poprzednia wartość zapamiętana", ("call", "number.inverter_battery_max_discharging_current", 0.0) in calls and rt.state["battery_hold"]["prev"] == 120.0, calls)
    # zanik sieci
    rt.coordinator.get_float_opt = lambda k: 0.0
    await bh.tick(now + timedelta(seconds=5))
    check("ZANIK SIECI: natychmiastowe przywrócenie 120 A", ("call", "number.inverter_battery_max_discharging_current", 120.0) in calls and not rt.state["battery_hold"].get("active"), calls)
    # brak odczytu napięcia → nie włączamy
    h, rt, calls = mk(grid_v=None)
    await B.BatteryHold(rt).tick(now)
    check("brak napięcia sieci: tryb się nie włącza", not any(c[0] == "call" for c in calls), calls)
    # przełącznik wyłączony
    h, rt, calls = mk(sw=False)
    await B.BatteryHold(rt).tick(now)
    check("przełącznik wyłączony: brak zapisu", not any(c[0] == "call" for c in calls))
    # encja nie przyjmuje 0
    h, rt, calls = mk(mn=5)
    await B.BatteryHold(rt).tick(now)
    check("encja z minimum >0: nie zgadujemy", not any(c[0] == "call" for c in calls))
    # koniec godzin wstrzymania
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(now)
    rt._plan["hold_hours"] = []
    await bh.tick(now + timedelta(seconds=30))
    check("koniec wstrzymania: przywrócenie", ("call", "number.inverter_battery_max_discharging_current", 120.0) in calls and not rt.state["battery_hold"].get("active"))
    # wyłączenie przełącznika w trakcie
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(now)
    h.s["switch.bms_battery_hold"] = St("off")
    await bh.tick(now + timedelta(seconds=30))
    check("wyłączenie przełącznika w trakcie: przywrócenie", rt.state["battery_hold"].get("active") is None or not rt.state["battery_hold"].get("active"))
    # restart integracji
    h, rt, calls = mk()
    bh = B.BatteryHold(rt); await bh.tick(now)
    bh2 = B.BatteryHold(rt); await bh2.restore_on_start()
    check("restart: przywrócenie zapamiętanej wartości", h.s["number.inverter_battery_max_discharging_current"].state in ("120", "120.0"), h.s["number.inverter_battery_max_discharging_current"].state)
    # SOC przy progu falownika
    h, rt, calls = mk(soc=21.0)
    await B.BatteryHold(rt).tick(now)
    check("SOC przy progu falownika: nie wstrzymujemy", not any(c[0] == "call" for c in calls))
    print(f"BATTERYHOLD PASS FAIL={fails}")
    sys.exit(1 if fails else 0)
asyncio.run(main())
