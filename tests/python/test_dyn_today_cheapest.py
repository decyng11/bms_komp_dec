"""Taryfa dynamiczna: plan bierze pod uwagę całą resztę bieżącego dnia — najtańszy blok może być w dzień (tanie godziny 11–13),
a nie tylko po zmierzchu."""
import asyncio, sys
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
fails = 0
def chk(n, c, d=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" {d}"))
    if not c: fails += 1
today = [1.2,1.1,1.0,0.9,0.9,1.0,1.4,1.8,2.0,1.9,1.5,0.45,0.40,0.45,1.2,1.5,1.9,2.07,2.04,2.04,1.99,1.83,1.72,1.45]
tomor = [1.3,1.2,1.1,1.0,1.0,1.1,1.4,1.8,2.0,2.0,1.9,1.8,1.7,1.6,1.6,1.7,1.9,2.0,2.1,2.0,1.9,1.8,1.7,1.5]
async def main():
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 6, 9, 15), soc=40.0, mode="dynamic", buy=("bankilo", today, tomor), pv=0.3, load=30.0, sw={"grid_charge_enabled": True})
    p = (await sch.suggest())["proposals"]
    st = p["start_grid_charge"]
    chk("jest propozycja", not st["skip"], st["reason"][:120])
    chk("start w tanich godzinach dnia (11–13), nie wieczorem", st["proposed"] in ("11:00", "12:00", "13:00"), st["proposed"])
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
