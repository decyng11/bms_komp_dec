"""0.9.6.9: weryfikacja skutku wstrzymania baterii — jeśli falownik ignoruje SOC programu Time of Use, tryb się wyłącza na 7 dni."""
import asyncio, sys, types
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
import common
from custom_components.bms_komp_dec import batteryhold as B, brands

fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
TZ = timezone(timedelta(hours=1))
class St:
    def __init__(self, v, attrs=None): self.state = str(v); self.attributes = attrs or {}
class Hass:
    def __init__(self): self.states = types.SimpleNamespace(get=self.get, async_all=lambda *a: [], async_entity_ids=lambda d: []); self.s = {}; self.data = {}
    def get(self, e): return self.s.get(e)

def add_programs(h, soc0=20):
    """6 programów Time of Use startujących tuż po północy (aktywny o dowolnej porze jest program 6), ładowanie wyłączone."""
    for n in range(1, 7):
        h.s[f"time.inverter_program_{n}_time"] = St(f"00:0{n - 1}:00")
        h.s[f"number.inverter_program_{n}_soc"] = St(soc0, {"min": 0, "max": 100})
        h.s[f"select.inverter_program_{n}_charging"] = St("Disabled")
    h.s["select.inverter_time_of_use"] = St("Week")

def mk(batt_w, load_w=1800.0):
    h = Hass(); eid = "number.inverter_program_6_soc"
    add_programs(h)
    logs, saves = [], []
    class Lock:
        async def __aenter__(s): return s
        async def __aexit__(s, *a): return False
    class Store:
        async def async_save_now(self, d): saves.append(1)
    n = datetime.now(TZ).replace(minute=30, second=0, microsecond=0); key = n.replace(minute=0, tzinfo=None).isoformat()
    coord = types.SimpleNamespace(get_float_opt=lambda k: 230.0, config={}, data={"load_power": load_w, "pv_power": 0.0, "battery_power": batt_w})
    rt = types.SimpleNamespace(hass=h, cfg={}, state={}, coordinator=coord, _lock=Lock(), log=types.SimpleNamespace(add=lambda k, m, l="info", **e: logs.append((l, m))),
        monitor=types.SimpleNamespace(_thr=lambda k: 100.0), brand=lambda: brands.DEYE, soc=lambda: 80.0, _state_store=Store(), _save_state=lambda: None,
        battery_sign=lambda: {"sign": 1},
        _plan={"generated_at": n.isoformat(), "hold_hours": [key], "hold_info": {key: [0.68, 1.16]}, "inverter_floor": 20.0})
    async def call(dom, e, v): h.s[e] = St(v, h.s[e].attributes)
    rt._call = call
    return h, rt, logs, n, eid

async def main():
    global fails
    B.dt_util = types.SimpleNamespace(as_local=lambda d: d, now=lambda: datetime.now(TZ))
    B.switch_on = lambda hass, key, d=False: True
    # 1. bateria posłuchała (moc ~0): potwierdzenie, tryb trwa
    h, rt, logs, n, eid = mk(batt_w=30.0)
    bh = B.BatteryHold(rt); await bh.tick(n)
    for i in range(1, 20): await bh.tick(n + timedelta(seconds=5 * i))
    check("bateria nie oddaje: wstrzymanie potwierdzone i trwa", rt.state["battery_hold"].get("verified") is True and rt.state["battery_hold"].get("active"), rt.state.get("battery_hold"))
    check("wpis o potwierdzeniu", any("potwierdzone" in m for _, m in logs), logs)
    # 2. falownik ignoruje program: bateria oddaje 1500 W (znak ujemny = rozładowanie)
    h, rt, logs, n, eid = mk(batt_w=-1500.0)
    bh = B.BatteryHold(rt); await bh.tick(n)
    for i in range(1, 20): await bh.tick(n + timedelta(seconds=5 * i))
    check("falownik ignoruje program: SOC programu przywrócony do 20", h.s[eid].state in ("20", "20.0") and not rt.state["battery_hold"].get("active"), (h.s[eid].state, rt.state.get("battery_hold")))
    check("zablokowane na tydzień + ostrzeżenie w dzienniku", "battery_hold_blocked" in rt.state and any(l == "warn" and "nie działa" in m for l, m in logs), (rt.state, logs))
    calls_before = h.s[eid].state
    await bh.tick(n + timedelta(minutes=5))
    check("po wykryciu ignorowania nie próbuje ponownie", h.s[eid].state == calls_before and not rt.state["battery_hold"].get("active"))
    n8 = n + timedelta(days=8); k8 = n8.replace(minute=0, tzinfo=None).isoformat()
    rt._plan = {"generated_at": n8.isoformat(), "hold_hours": [k8], "hold_info": {k8: [0.68, 1.16]}, "inverter_floor": 20.0}
    rt.coordinator.data["battery_power"] = 20.0
    await bh.tick(n8)
    check("po 7 dniach znów próbuje", rt.state["battery_hold"].get("active") is True, rt.state.get("battery_hold"))
    # 3. mały pobór domu: brak oceny (bateria i tak oddaje mało), tryb trwa
    h, rt, logs, n, eid = mk(batt_w=-100.0, load_w=200.0)
    bh = B.BatteryHold(rt); await bh.tick(n)
    for i in range(1, 20): await bh.tick(n + timedelta(seconds=5 * i))
    check("mały pobór: bez oceny, bez zwolnienia", rt.state["battery_hold"].get("active") and not rt.state["battery_hold"].get("verified"))
    # 4. brak odczytu mocy baterii: bez oceny
    h, rt, logs, n, eid = mk(batt_w=None)
    bh = B.BatteryHold(rt); await bh.tick(n)
    for i in range(1, 20): await bh.tick(n + timedelta(seconds=5 * i))
    check("brak odczytu mocy baterii: bez zwolnienia", rt.state["battery_hold"].get("active"))
    print(f"HOLDVERIFY PASS FAIL={fails}")
    sys.exit(1 if fails else 0)
asyncio.run(main())
