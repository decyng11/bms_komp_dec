"""Reguły tygodniowe: powtarzane okna „ładuj / nie sprzedawaj / nie ładuj”, ręczne nadpisanie wygrywa, wynik po oknie."""
import asyncio, sys
from datetime import timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import weekly as W
from custom_components.bms_komp_dec.overrides import OverrideError

MON = at(2026, 12, 21, 10, 0)          # poniedziałek
def rule(**kw):
    return dict({"kind": "no_sell", "days": [0, 1, 2, 3, 4], "start": "17:00", "end": "21:00"}, **kw)

def fails(fn):
    try: fn(); return None
    except OverrideError as e: return str(e)

rules = W.save([], rule(), MON.timestamp())
check("dodana z id", len(rules) == 1 and rules[0]["id"].startswith("w") and W.describe(rules[0]) == "nie sprzedawaj z baterii, pn–pt 17:00–21:00", rules)
w = W.windows(rules, MON)
check("okna na 48 h: pn i wt (śr 17:00 to już 55 h)", [x["id"][-10:] for x in w] == ["2026-12-21", "2026-12-22"], w)
check("w weekend brak okien", W.windows(rules, at(2026, 12, 26, 10, 0)) == [], W.windows(rules, at(2026, 12, 26, 10, 0)))
night = W.save([], rule(kind="charge", days=[6], start="23:00", end="02:00", target=80), MON.timestamp())
w = W.windows(night, at(2026, 12, 21, 1, 0))
check("przez północ: okno z niedzieli trwa w poniedziałek o 01:00", len(w) == 1 and w[0]["start"] < at(2026, 12, 21, 1, 0).timestamp() < w[0]["end"] and w[0]["target"] == 80, w)
for bad in (rule(days=[]), rule(start="25:00"), rule(start="10:00", end="10:00"), rule(kind="x"), rule(kind="charge", target=3), rule(days=[7])):
    check(f"odrzucona: {bad['kind']} {bad['days']} {bad['start']}", fails(lambda: W.save([], bad, 1)) is not None)
two = W.save(rules, rule(kind="no_grid", start="18:00", end="19:00"), MON.timestamp())
check("różne akcje mogą się nakładać", len(two) == 2 and two[0]["id"] != two[1]["id"])
msg = fails(lambda: W.save(two, rule(kind="charge", days=[0], start="18:30", end="20:00"), MON.timestamp()))
check("ładuj kontra nie ładuj w tym samym czasie → błąd z nazwą reguły", msg and "nie ładuj z sieci" in msg, msg)
check("kolizja przez koniec tygodnia", W.conflicts(W.clean_rule(rule(kind="charge", days=[6], start="23:00", end="03:00")), W.clean_rule(rule(kind="no_grid", days=[0], start="01:00", end="02:00"))))
off = W.save(rules, dict(rules[0], on=False), MON.timestamp())
check("wyłączona nie daje okien", W.windows(off, MON) == [] and off[0]["on"] is False)
manual = [{"id": "m", "kind": "charge", "start": at(2026, 12, 21, 17, 0).timestamp(), "end": at(2026, 12, 21, 19, 0).timestamp()}]
m = W.merge(manual, W.windows(W.save([], rule(kind="no_grid"), 1), MON))
check("ręczne „ładuj” wypiera dzisiejsze okno reguły „nie ładuj”, jutrzejsze zostaje", [o["id"][-10:] for o in m if o.get("rule")] == ["2026-12-22"], m)

async def main():
    hass, c, opt, rt = build(); S = hass.states
    at(2026, 12, 21, 16, 0)
    c.data.update({"soc": 60.0, "energy_grid_import_today": 2.0, "energy_grid_export_today": 5.0})
    S.set("sensor.inverter_battery", 60)
    res = rt.week_rule_set(rule())
    check("runtime: reguła zapisana z opisem", res["week_rules"][0]["text"] == "nie sprzedawaj z baterii, pn–pt 17:00–21:00", res)
    check("okno jest na liście nadpisań, ale nie w ręcznych", any(o.get("rule") for o in rt.override_list()) and rt.state["overrides"] == [])
    check("przed godziną reguły plan nie jest blokowany w całości", "sell" not in rt.blocked_kinds(), rt.blocked_kinds())
    now = at(2026, 12, 21, 17, 1)
    check("w oknie: zakaz sprzedaży", "nie sprzedawaj" in (rt.sell_block_reason() or ""), rt.sell_block_reason())
    check("w oknie: plan pomija sprzedaż", "sell" in rt.blocked_kinds())
    await rt.override_tick(now)
    check("tick nie zapisuje okien reguły do ręcznych nadpisań", rt.state["overrides"] == [], rt.state["overrides"])
    pr = {"bateria_sprzedaz_start": {"proposed": "18:00", "reason": "r"}, "bateria_sprzedaz_stop": {"proposed": "19:00", "reason": "r"},
          "bateria_sprzedaz_start_2": {"proposed": "07:00", "reason": "r"}, "bateria_sprzedaz_stop_2": {"proposed": "08:00", "reason": "r"}}
    at(2026, 12, 21, 16, 0)
    rt.skip_rule_proposals(pr, stubs.CLOCK["now"])
    check("propozycja sprzedaży w godzinach reguły oznaczona jako pominięta", pr["bateria_sprzedaz_start"].get("skip") and pr["bateria_sprzedaz_stop"].get("skip")
          and "reguła tygodniowa" in pr["bateria_sprzedaz_start"]["reason"] and not pr["bateria_sprzedaz_start_2"].get("skip"), pr)
    await rt.override_tick(at(2026, 12, 21, 17, 2))
    c.data.update({"soc": 45.0, "energy_grid_import_today": 2.5, "energy_grid_export_today": 5.0}); S.set("sensor.inverter_battery", 45)
    await rt.override_tick(at(2026, 12, 21, 21, 1))
    last = rt.week_rules_view()[0].get("last")
    check("po oknie: wynik z SOC i energią", last and "60% → 45%" in last and "pobrano 0,5 kWh" in last and "oddano 0,0 kWh" in last, last)
    check("wynik w dzienniku", sum("Reguła tygodniowa zakończona" in str(e) for e in rt.log.entries) == 1)
    rid = rt.state["week_rules"][0]["id"]
    res = rt.week_rule_delete(rid)
    check("usunięcie", res["week_rules"] == [] and rt.override_list() == [] and not rt.state.get("week_results"), res)

    rt.week_rule_set(rule())
    data = rt.settings_export()
    rt.state["week_rules"] = []
    out = await rt.settings_import(data, True)
    check("kopia ustawień przenosi reguły", len(rt.state["week_rules"]) == 1 and any("reguły tygodniowe" in x for x in out["extras"]), out["extras"])
    rt.week_rule_delete(rt.state["week_rules"][0]["id"])

    # reguła „ładuj” steruje ładowaniem, ale szanuje wyłączone ładowanie z sieci
    at(2026, 12, 21, 1, 0)
    rt.week_rule_set(rule(kind="charge", start="02:00", end="04:00"))
    S.set("switch.bms_grid_charge_enabled", "off")
    check("ładowanie z sieci wyłączone → okno „ładuj” nie działa", [o for o in rt.override_list(at(2026, 12, 21, 2, 5))] == [])
    S.set("switch.bms_grid_charge_enabled", "on")
    check("włączone → działa", len(rt.override_active(at(2026, 12, 21, 2, 5), "charge")) == 1)
asyncio.run(main())
print(f"WEEKLY PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
