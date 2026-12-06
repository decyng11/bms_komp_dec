"""Taryfa dynamiczna: jutro zaczyna się krótkim szczytem od 00:00, a tania noc jest dopiero po nim → ładowanie w tanich godzinach nocy,
nie w drogich godzinach wieczoru (zrzut z drugiego serwera: „Ładuj z sieci” 17–23 po 1,5–2,1 zł)."""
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
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 6, 17, 15), soc=48.0, mode="dynamic", buy=("bankilo", today, tomor), pv=0.0, load=30.0, sw={"grid_charge_enabled": True})
    p = (await sch.suggest())["proposals"]
    st, sp = p["start_grid_charge"], p["stop_grid_charge"]
    chk("jest propozycja ładowania", not st["skip"], st["reason"][:120])
    chk("start w tanich godzinach nocy (01–06), nie wieczorem", st["proposed"] in ("01:00", "02:00", "03:00", "04:00", "05:00"), st["proposed"])
    chk("stop do 06:00", sp["proposed"] in ("04:00", "05:00", "06:00"), sp["proposed"])
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
