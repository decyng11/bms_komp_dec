"""Plan: szacunek kosztu w zł względem „bez planu”, dwa scenariusze PV, powód braku wstrzymania, ostrzeżenie o rozjechanej cenie."""
import asyncio, sys
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
today = [1.2,1.1,1.0,0.9,0.9,1.0,1.4,1.8,2.0,1.9,1.8,1.7,1.6,1.6,1.7,1.9,2.0,2.07,2.04,2.04,1.99,1.83,1.72,1.45]
tomor = [1.57,1.2,0.9,0.7,0.67,0.7,1.0,1.6,2.0,2.0,1.9,1.8,1.7,1.6,1.6,1.7,1.9,2.0,2.1,2.0,1.9,1.8,1.7,1.5]
async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 6, 17, 15), soc=48.0, mode="dynamic", buy=("bankilo", today, tomor), pv=0.0, load=30.0, sw={"grid_charge_enabled": True, "battery_hold": True})
    r = await sch.suggest()
    a = r["assumptions"]
    pc = a.get("plan_cost")
    chk("jest szacunek kosztu planu", isinstance(pc, dict) and pc["hours"] > 10, pc)
    chk("ładowanie w taniej nocy daje oszczędność względem „bez planu”", pc and pc["saving"] > 0, pc)
    sc = a.get("scenarios") or {}
    chk("dwa scenariusze PV", set(sc) == {"weak", "good"}, sc)
    chk("scenariusz słaby nie ma więcej SOC niż dobry na końcu", sc["weak"]["end_soc"] <= sc["good"]["end_soc"], sc)
    chk("powód wstrzymania: brak programów TOU", a.get("hold_reason") and "Time of Use" in a["hold_reason"], a.get("hold_reason"))
    chk("brak ostrzeżenia ceny, gdy encja zgodna z tabelą", a.get("price_warning") is None, a.get("price_warning"))
    hass.states.set("sensor.pstryk_buy_price", 3.5, hass.states.get("sensor.pstryk_buy_price").attributes)
    r2 = await sch.suggest()
    chk("ostrzeżenie o rozjechanej cenie", bool(r2["assumptions"].get("price_warning")), r2["assumptions"].get("price_warning"))
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
