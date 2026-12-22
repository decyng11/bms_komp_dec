"""Mini karta „Kiedy włączyć?”: decyzja teraz/poczekaj z powodem — nadwyżka PV, zapas w baterii, tani prąd."""
import asyncio, sys
from datetime import timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import homecard as H

NOW = at(2026, 12, 22, 19, 10)
BASE = NOW.replace(minute=0)
AP = [{"category": "dishwasher"}, {"category": "washer"}, {"category": "dryer"}]

def curve(soc, buy, floor=10.0, pv=None, load=None, grid=None, start=BASE):
    n = len(soc)
    return {"start": start.isoformat(), "soc": soc, "floor": [floor] * n, "buy": buy, "pv": pv or [0.0] * n,
            "load": load or [0.5] * n, "grid": grid or [0] * n}

def run(c, soc=60.0, cap=10.0, res=15.0, sur=0.0, grid=0.0, ap=AP, now=NOW):
    r = H.advise(c, now, cap, soc, res, sur, grid, ap)
    return r, {i["category"]: i for i in r["items"]}

# drogo do 22:00, potem tanio; bateria schodzi najniżej do 49% przed ładowaniem o 22 → wolne 10 kWh·34% − 0,5 = 2,9 kWh
C = curve([57, 53, 49, 60, 70], [1.2, 1.2, 1.2, 0.7, 0.7], grid=[0, 0, 0, 1, 1])
r, it = run(C)
check("zapas z najniższego punktu do ładowania", r["spare_kwh"] == 2.9, r["spare_kwh"])
check("zmywarka i pralka z baterii", it["dishwasher"]["source"] == "battery" and it["washer"]["source"] == "battery", it)
check("pralka mówi, że mieści się razem", "razem: zmywarka" in it["washer"]["reason"], it["washer"]["reason"])
check("suszarka czeka do 22:00 na tani prąd", it["dryer"]["state"] == "wait" and it["dryer"]["from"].startswith("2026-12-22T22:00")
      and "tani prąd" in it["dryer"]["reason"], it["dryer"])

# energia przeznaczona na sprzedaż nie jest wolna: po sprzedaży w planie SOC schodzi do progu
r, it = run(curve([40, 25, 16, 60], [1.2, 1.2, 1.2, 0.7], grid=[0, 0, 0, 1]))
check("po zaplanowanej sprzedaży nie ma zapasu", r["spare_kwh"] == 0.0 and it["dishwasher"]["state"] == "wait", r)

r, it = run(curve([57, 53, 49], [0.7, 1.2, 1.2]))
check("tani prąd teraz", all(i["source"] == "cheap" and i["state"] == "now" for i in r["items"]), r["items"])
r, it = run(curve([15, 15, 15], [0.9, 0.9, 0.9]))
check("cena stała: nic nie jest „tanie”, bez baterii czekamy bez godziny", it["washer"]["state"] == "wait" and it["washer"]["from"] is None, it["washer"])

# słońce: 1,8 kW nadwyżki — zmywarka ze słońca, pralka ze słońca i baterii, na suszarkę za mało
NOON = at(2026, 12, 22, 12, 30)
C = curve([45, 40, 35], [1.2, 0.7, 0.7], start=NOON.replace(minute=0))
r, it = run(C, soc=45.0, sur=1800.0, grid=-1800.0, now=NOON)
check("zmywarka ze słońca", it["dishwasher"]["source"] == "pv", it["dishwasher"])
check("pralka: słońce i zapas w baterii", it["washer"]["source"] == "pv_batt", it["washer"])
check("suszarka: poczekaj do 13:00", it["dryer"]["state"] == "wait" and it["dryer"]["from"].startswith("2026-12-22T13:00"), it["dryer"])
r, it = run(curve([60, 75, 90], [1.2, 1.2, 1.2], pv=[3.0, 3.0, 3.0], start=NOON.replace(minute=0)), soc=16.0, sur=1800.0, grid=0.0, now=NOON)
check("słońce potrzebne baterii (nie ma eksportu, nie napełni się, brak zapasu) — nie „ze słońca”", it["dishwasher"]["source"] != "pv", it["dishwasher"])

r, it = run(curve([57, 53, 49], [1.2, 1.2, 1.2]), ap=[{"category": "dryer", "running": True}, {"category": "dishwasher"}], soc=50.0)
check("pracujące urządzenie zajmuje swoją energię", it["dryer"]["state"] == "running" and it["dishwasher"]["state"] == "wait", r["items"])

r, it = run(curve([57, 53], [1.2, 1.2], start=BASE - timedelta(hours=2)))
check("stary plan jest przesuwany do bieżącej godziny (brak danych = bez zapasu)", r["spare_kwh"] == 0.0, r)
r, it = run(None)
check("brak planu: czekaj, z informacją", it["washer"]["state"] == "wait" and it["washer"]["reason"] == "brak planu EMS" and not r["plan"], it["washer"])

h = []
v = [H.stable_surplus_w(h, 1000 + 60 * i, 3000, 1000) for i in range(12)]
check("nadwyżka liczy się dopiero po ~8 minutach", v[0] == 0.0 and v[7] == 0.0 and v[8] == 2000.0, v)
check("chwilowy skok chmury nie zmienia mediany", H.stable_surplus_w(h, 1000 + 60 * 12, 500, 1000) == 2000.0)
check("brak odczytu czyści historię", H.stable_surplus_w(h, 2000, None, 1000) == 0.0 and h == [])

# przez runtime i sensor
async def main():
    hass, c, opt, rt = build(); S = hass.states
    c.data.update({"pv_power": 0.0, "load_power": 500.0, "grid_power": 0.0})
    rt._plan = {"curve": curve([57, 53, 49, 60], [1.2, 1.2, 1.2, 0.7], grid=[0, 0, 0, 1])}
    at(2026, 12, 22, 19, 10)
    await rt.homecard_tick(stubs.CLOCK["now"])
    a = rt.home_advice()
    check("runtime: trzy urządzenia domyślne", [i["category"] for i in a["items"]] == ["dishwasher", "washer", "dryer"], a)
    s = sensor.BmsRuntimeSensor(c, "home_advice", "EMS Kiedy włączyć", None, "mdi:washing-machine")
    check("sensor: stan = ile można teraz", s.native_value == sum(1 for i in a["items"] if i["state"] == "now"), s.native_value)
    check("sensor: atrybut advice", s.extra_state_attributes.get("advice", {}).get("items"), s.extra_state_attributes)
    check("advice nie trafia do rejestratora", "advice" in sensor.BmsRuntimeSensor._unrecorded_attributes)
    rt.devices.set_devices([{"name": "Pralka Bosch", "category": "washer", "power_eid": "sensor.pralka_moc"}])
    await rt.homecard_tick(stubs.CLOCK["now"])
    check("skonfigurowane urządzenie zastępuje domyślne", [i["name"] for i in rt.home_advice()["items"]] == ["Pralka Bosch"], rt.home_advice()["items"])
asyncio.run(main())
print(f"HOMECARD PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
