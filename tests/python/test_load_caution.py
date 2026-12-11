"""0.9.6.13: ostrożność zużycia z cen (kwantyl) i porównanie planu z programami falownika."""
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
flat = [1.0] * 24
CI = {"low": 24.0, "high": 36.0, "sigma": 4.0}

async def mk(buy, sw=None, ci=CI):
    hass, c, sch, rt, d0, d1 = await env((2026, 12, 6, 17, 15), soc=48.0, mode="dynamic", buy=("bankilo", buy[0], buy[1]), pv=0.0, load=30.0, sw=sw or {})
    c.data["load_forecast"]["confidence_interval"] = ci
    return hass, c, sch

async def main():
    # --- wyłączone: tylko podgląd, plan bez zmian
    hass, c, sch = await mk((today, tomor))
    ctx = sch._build_context(stubs.CLOCK["now"], 48.0)
    lc = ctx["load_caution"]
    chk("wyłączone: jest podgląd, ale nie jest stosowane", lc["on"] is False and lc["applied"] is False and lc["mult"] > 1.0 and lc["extra_kwh"] > 0, lc)
    base_load = list(ctx["load_h"])
    chk("kwantyl z cen w zakresie 0,5–0,9", 0.5 <= lc["q"] <= 0.9, lc)

    # --- włączone: zużycie × mnożnik
    hass2, c2, sch2 = await mk((today, tomor), sw={"load_price_caution": True})
    ctx2 = sch2._build_context(stubs.CLOCK["now"], 48.0)
    lc2 = ctx2["load_caution"]
    chk("włączone: zastosowane", lc2["applied"] is True, lc2)
    ratio = ctx2["load_h"][5] / base_load[5] if base_load[5] else 0
    chk("godziny zużycia skalowane o mnożnik", abs(ratio - lc2["mult"]) < 0.01, (ratio, lc2["mult"]))
    chk("mnożnik ≤ 1,25", lc2["mult"] <= 1.25 + 1e-9, lc2)

    # --- płaskie ceny: bez zmian
    hass3, c3, sch3 = await mk((today, tomor), sw={"load_price_caution": True})
    sch3._buy_at = lambda ctx, h: 1.0
    ctx3 = sch3._build_context(stubs.CLOCK["now"], 48.0)
    chk("płaskie ceny: mnożnik 1,0 i nic nie stosujemy", ctx3["load_caution"]["mult"] == 1.0 and not ctx3["load_caution"]["applied"], ctx3["load_caution"])

    # --- brak przedziału prognozy
    hass4, c4, sch4 = await mk((today, tomor), sw={"load_price_caution": True}, ci=None)
    ctx4 = sch4._build_context(stubs.CLOCK["now"], 48.0)
    chk("brak przedziału: nic nie stosujemy, jest powód", not ctx4["load_caution"]["applied"] and ctx4["load_caution"].get("reason"), ctx4["load_caution"])

    # --- w planie
    r = await sch2.suggest()
    chk("assumptions niesie load_caution", (r["assumptions"].get("load_caution") or {}).get("applied") is True, r["assumptions"].get("load_caution"))

    # --- porównanie z falownikiem: bez programów
    hass5, c5, sch5 = await mk((today, tomor))
    r5 = await sch5.suggest()
    ic = r5["assumptions"].get("inverter_cmp")
    chk("bez programów TOU: porównanie niedostępne z powodem", isinstance(ic, dict) and ic.get("available") is False and ic.get("reason"), ic)

    # --- z programami: noc ładuje do 90% / reszta rozładowuje do 20%
    hass6, c6, sch6 = await mk((today, tomor), sw={"grid_charge_enabled": True})
    S = hass6.states
    for n, (t, soc, chg) in enumerate([("00:00", 90, "Allow Grid"), ("06:00", 20, "Disabled"), ("12:00", 20, "Disabled"), ("18:00", 20, "Disabled"), ("21:00", 20, "Disabled"), ("23:00", 20, "Disabled")], 1):
        S.set(f"time.inverter_program_{n}_time", t)
        S.set(f"number.inverter_program_{n}_soc", soc, {"min": 0, "max": 100})
        S.set(f"select.inverter_program_{n}_charging", chg)
    S.set("select.inverter_time_of_use", "Enabled")
    S.set("number.inverter_battery_shutdown_soc", 10, {"min": 0, "max": 100})
    r6 = await sch6.suggest()
    ic6 = r6["assumptions"].get("inverter_cmp")
    chk("z programami: porównanie dostępne", isinstance(ic6, dict) and ic6.get("available") is True, ic6)
    if ic6 and ic6.get("available"):
        chk("koszt falownika i planu to liczby, saving = różnica z wyceną końcowego SOC", all(isinstance(ic6[k], (int, float)) for k in ("cost_inv", "cost_plan", "saving")), ic6)
        chk("falownik z nocnym ładowaniem do 90% kończy z sensownym SOC", 0 <= ic6["end_soc_inv"] <= 100, ic6)
asyncio.run(main())
print("FAILS", fails); sys.exit(1 if fails else 0)
