"""0.9.6.8: licznik oszczędności wstrzymania baterii (energia z sieci zamiast z baterii × różnica cen) i natychmiastowy zapis stanu."""
import asyncio, sys, types
from datetime import date, datetime, timedelta, timezone
sys.path.insert(0, ".")
import common
from custom_components.bms_komp_dec import batteryhold as B, brands

fails = 0
def check(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1

TZ = timezone(timedelta(hours=1))
now = datetime(2026, 12, 1, 3, 30, tzinfo=TZ)
plan = {"generated_at": now.isoformat(), "hold_hours": ["2026-12-01T03:00:00"], "hold_info": {"2026-12-01T03:00:00": [0.68, 1.16]}}
check("hold_ref: ceny bieżącej godziny", B.hold_ref(plan, now) == (0.68, 1.16), B.hold_ref(plan, now))
check("hold_ref: godzina poza planem / brak planu", B.hold_ref(plan, now.replace(hour=5)) is None and B.hold_ref(None, now) is None and B.hold_ref({}, now) is None)

st = {}
B.add_stats(st, "2026-12-01", 1.0, 0.48, 3600)
B.add_stats(st, "2026-12-01", 0.5, 0.24, 1800)
check("add_stats sumuje w dobie", st["2026-12-01"] == {"kwh": 1.5, "pln": 0.72, "sec": 5400.0}, st)
for i in range(80):
    B.add_stats(st, (date(2026, 9, 1) + timedelta(days=i)).isoformat(), 0.1, 0.01, 60)
check("licznik przycina do 62 dni", len(st) == B.STATS_DAYS, len(st))

sv = B.savings_summary({"2026-11-30": {"kwh": 2.0, "pln": 0.9, "sec": 7200}, "2026-12-01": {"kwh": 1.5, "pln": 0.72, "sec": 5400}}, date(2026, 12, 1))
check("podsumowanie: dziś", sv["today"] == {"hours": 1.5, "kwh": 1.5, "pln": 0.72, "days": 1}, sv["today"])
check("podsumowanie: miesiąc tylko grudzień, razem oba", sv["month"]["pln"] == 0.72 and sv["all"]["pln"] == 1.62 and sv["all"]["hours"] == 3.5, sv)
check("podsumowanie: brak danych", B.savings_summary(None, date(2026, 12, 1)) == {"today": None, "month": None, "all": None})

# --- sterownik: liczenie podczas wstrzymania + natychmiastowy zapis
class St:
    def __init__(self, v, attrs=None): self.state = str(v); self.attributes = attrs or {}
class Hass:
    def __init__(self): self.states = types.SimpleNamespace(get=self.get, async_all=lambda *a: [], async_entity_ids=lambda d: []); self.s = {}; self.data = {}
    def get(self, e): return self.s.get(e)

async def main():
    global fails
    B.dt_util = types.SimpleNamespace(as_local=lambda d: d, now=lambda: datetime.now(TZ))
    B.switch_on = lambda hass, key, d=False: True
    h = Hass()
    eid = "number.inverter_program_6_soc"
    for k in range(1, 7):
        h.s[f"time.inverter_program_{k}_time"] = St(f"00:0{k - 1}:00")
        h.s[f"number.inverter_program_{k}_soc"] = St(20, {"min": 0, "max": 100})
        h.s[f"select.inverter_program_{k}_charging"] = St("Disabled")
    h.s["select.inverter_time_of_use"] = St("Week")
    saves, calls = [], []
    class Lock:
        async def __aenter__(s): return s
        async def __aexit__(s, *a): return False
    class Store:
        async def async_save_now(self, data): saves.append(dict(data))
    n = datetime.now(TZ).replace(minute=30, second=0, microsecond=0)
    key = n.replace(minute=0, tzinfo=None).isoformat()
    coord = types.SimpleNamespace(get_float_opt=lambda k: 230.0, config={}, data={"load_power": 1800.0, "pv_power": 0.0})
    rt = types.SimpleNamespace(hass=h, cfg={}, state={}, coordinator=coord, _lock=Lock(), log=types.SimpleNamespace(add=lambda *a, **k: None),
        monitor=types.SimpleNamespace(_thr=lambda k: 100.0), brand=lambda: brands.DEYE, soc=lambda: 80.0, _state_store=Store(),
        _save_state=lambda: calls.append("save"),
        _plan={"generated_at": n.isoformat(), "hold_hours": [key], "hold_info": {key: [0.68, 1.16]}, "inverter_floor": 20.0})
    async def call(dom, e, v): h.s[e] = St(v, h.s[e].attributes)
    rt._call = call
    bh = B.BatteryHold(rt)
    await bh.tick(n)
    n_saves = len(saves)
    check("start wstrzymania: stan zapisany natychmiast", len(saves) >= 1 and saves[0]["battery_hold"]["progs"][eid]["orig"] == 20.0, saves)
    for i in range(1, 361):                                   # 30 min po 5 s, dom bierze 1,8 kW
        await bh.tick(n + timedelta(seconds=5 * i))
    ds = rt.state["hold_stats"][n.date().isoformat()]
    check("30 min × 1,8 kW = 0,9 kWh", abs(ds["kwh"] - 0.9) < 0.01, ds)
    check("oszczędność 0,9 kWh × (1,16 − 0,68) ≈ 0,43 zł", abs(ds["pln"] - 0.432) < 0.02, ds)
    check("czas wstrzymania ≈ 30 min", abs(ds["sec"] - 1800) < 10, ds)
    check("okresowy zapis licznika", "save" in calls)
    rt._plan["hold_hours"] = []
    await bh.tick(n + timedelta(seconds=5 * 362))
    check("koniec wstrzymania: stan zapisany natychmiast po przywróceniu", len(saves) > n_saves and not saves[-1]["battery_hold"], saves[-1].get("battery_hold"))
    check("po przywróceniu SOC programu 20", h.s[eid].state in ("20", "20.0"))
    print(f"HOLDSAVINGS PASS FAIL={fails}")
    sys.exit(1 if fails else 0)
asyncio.run(main())
