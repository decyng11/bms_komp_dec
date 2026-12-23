"""Nauka mocy ładowania z sieci: ile bateria naprawdę przyjmuje; planer liczy z tej wartości, gdy jest niższa niż ustawiona."""
import asyncio, sys
from datetime import datetime, timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import chargelearn as CL

T0 = datetime(2026, 12, 23, 22, 0, tzinfo=TZ)


def session(ln, st, kw, req=5.0, minutes=60, day=0, soc0=20.0, cap=20.0, soc_rate=None, **over):
    """Jedna sesja ładowania z sieci: odczyt co 30 s, potem przerwa zamykająca sesję. soc_rate = pkt proc./h (None = z mocy)."""
    start = T0 + timedelta(days=day)
    rate = kw * 0.95 / cap * 100 if soc_rate is None else soc_rate
    n = minutes * 2
    for i in range(n + 1):
        kwargs = dict(active=True, soc=soc0 + rate * i / 120, charge_kw=kw, import_w=kw * 1000 + 400, requested_kw=req, cap_kwh=cap)
        kwargs.update(over)
        ln.add(st, start + timedelta(seconds=30 * i), **kwargs)
    ln.add(st, start + timedelta(seconds=30 * n + 30), active=False, soc=soc0, charge_kw=0.0, import_w=0.0, requested_kw=req, cap_kwh=cap)


def fresh():
    return CL.ChargeLearner(), {}


ln, st = fresh()
session(ln, st, 3.0); session(ln, st, 3.1, day=1)
check("dwie sesje to za mało", CL.limit_kw(st) is None, st)
session(ln, st, 2.9, day=2)
check("trzy sesje poniżej ustawionej mocy → wyuczona mediana", CL.limit_kw(st) == 3.0, (CL.limit_kw(st), st))
v = CL.view(st, 5.0)
check("widok: wyuczona, ustawiona i używana", v == {"limit_kw": 3.0, "configured_kw": 5.0, "used_kw": 3.0, "sessions": 3}, v)
check("ustawiona niższa niż wyuczona: liczy się ustawiona", CL.view(st, 2.0)["used_kw"] == 2.0)

ln, st = fresh()
for d in range(4):
    session(ln, st, 4.8, day=d)
check("bateria przyjmuje prawie tyle, ile ustawione: nic nie ograniczamy", CL.limit_kw(st) is None and not st.get("sessions"), st)

ln, st = fresh()
for d in range(3):
    session(ln, st, 3.0, day=d)
for d in range(3, 8):
    session(ln, st, 2.9, req=2.9, day=d)          # sam EMS zmniejszył prąd (dopasowanie do okna)
check("sesje z prądem ograniczonym przez EMS nie kasują ani nie zmieniają nauki", CL.limit_kw(st) == 3.0, st)
session(ln, st, 4.8, day=9)
check("bateria przyjęła dużo więcej: ograniczenie znika od razu", CL.limit_kw(st) is None, CL.limit_kw(st))
session(ln, st, 3.0, day=10)
check("znowu przyjmuje mniej (np. zimna noc): limit wraca od razu", CL.limit_kw(st) == 3.0, CL.limit_kw(st))
session(ln, st, 3.9, req=4.2, day=11)
check("częściowa poprawa (3,9 kW z 4,2): limit rośnie do 3,9", CL.limit_kw(st) == 3.9, CL.limit_kw(st))

for name, kwargs in (("bez okna ładowania", dict(active=False)), ("powyżej 90% SOC", dict(soc=93.0)),
                     ("bez poboru z sieci (ładuje PV)", dict(import_w=0.0)), ("brak SOC", dict(soc=None))):
    ln, st = fresh()
    for d in range(3):
        session(ln, st, 1.5, day=d, **kwargs)
    check(f"{name}: nie uczy się", CL.limit_kw(st) is None and not st.get("sessions"), st)

ln, st = fresh()
for d in range(3):
    session(ln, st, 3.0, minutes=15, day=d)
check("za krótka sesja (po rozbiegu) nie liczy się", not st.get("sessions"), st)

ln, st = fresh()
for d in range(3):
    session(ln, st, 0.9, day=d, soc_rate=25.0)    # SOC rośnie jak przy 5 kW, a czujnik mocy pokazuje 0,9 kW
check("moc niezgodna ze wzrostem SOC (błąd czujnika): sesja odrzucona", not st.get("sessions"), st)

ln, st = fresh()
for d in range(3):
    session(ln, st, 0.4, day=d)
check("bardzo niska moc: nie schodzimy poniżej 0,8 kW", CL.limit_kw(st) == 0.8, CL.limit_kw(st))
check("uszkodzony zapis nie wywraca", CL.limit_kw({"sessions": "x"}) is None and CL.limit_kw({"sessions": [1, {"p": "a"}]}) is None and CL.limit_kw(None) is None)


async def main():
    hass, c, opt, rt = build()
    from custom_components.bms_komp_dec import scheduler as sch
    base = 6.0
    real = sch.ScheduleOptimizer._grid_chg_kw                     # noqa: SLF001
    class O:                                                 # sam planer: tylko to, czego używa _grid_chg_kw
        def __init__(self): self.hass, self.coordinator = hass, c
        def _cfg_num(self, key, default): return base * 1000.0
    o = O()
    c.runtime = rt
    check("planer bez nauki: ustawiona moc", real(o) == base, real(o))
    rt.state["charge_learn"] = {"sessions": [{"p": 3.0, "req": 6.0, "limited": True}] * 3}
    check("planer liczy z wyuczonej mocy", real(o) == 3.0, real(o))
    hass.states.set("number.bms_grid_charge_power_kw", 2.0)
    check("ustawienie użytkownika poniżej wyuczonej wygrywa", real(o) == 2.0, real(o))
    hass.states.set("number.bms_grid_charge_power_kw", 0.0)

    # tik runtime: zbiera odczyty z encji falownika podczas okna ładowania
    rt.state["charge_learn"] = {}
    rt.optimizer.config["max_charge_power_w"] = 8000
    hass.states.set("number.inverter_battery_grid_charging_current", 100, {"max": 185})
    hass.states.set("number.inverter_battery_max_charging_current", 170, {"max": 185})
    hass.states.set(c.config["battery_voltage"], 52)
    rt.grid_charging_on = lambda: True
    for i in range(121):
        now = at(2026, 12, 23, 23, 0, 0) + timedelta(seconds=30 * i)
        common.stubs.CLOCK["now"] = now
        hass.states.set(c.config["soc"], 30 + 2.9 * 0.95 / const.DEFAULT_BATTERY_CAPACITY_KWH * 100 * i / 120)
        c.data = {"battery_power": -2900.0, "grid_power": 3300.0}      # Deye: ładowanie = moc ujemna
        await rt.charge_learn_tick(now)
    rt.grid_charging_on = lambda: False
    rt.in_grid_charge_window = lambda now: False
    await rt.charge_learn_tick(now + timedelta(seconds=30))
    ses = (rt.state.get("charge_learn") or {}).get("sessions") or []
    check("tik: sesja zapisana (żądane = prąd × napięcie = 5,2 kW, przyjęte 2,9)", len(ses) == 1 and ses[0]["p"] == 2.9 and ses[0]["req"] == 5.2 and ses[0]["limited"] is True, ses)


asyncio.run(main())
print("CHARGELEARN", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
