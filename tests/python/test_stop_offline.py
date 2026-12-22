"""STOP przy falowniku bez łączności: polecenie jest ponawiane, aż falownik potwierdzi, że sprzedaż / ładowanie się skończyło."""
import asyncio, sys
from datetime import timedelta
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import gridlimit
from homeassistant.util import dt as dt_util

CONTROL = ("select.inverter_work_mode", "select.inverter_time_of_use", "number.inverter_export_surplus_power",
           "number.inverter_battery_max_charging_current")


class Link:
    """Łączność z falownikiem. Po zerwaniu encje są „unavailable” bez atrybutów (jak w HA), a wywołania na nich są
    pomijane bez błędu (mode="cisza") albo kończą się błędem (mode="blad")."""

    def __init__(self, hass, c, mode="cisza"):
        self.hass, self.S, self.mode, self.saved, self.writes = hass, hass.states, mode, {}, []
        self.ents = [e for e in CONTROL + (c.config["soc"],) if self.S.get(e)]
        real = hass.services.async_call

        async def call(domain, service, data=None, **kw):
            eid = (data or {}).get("entity_id")
            st = self.S.get(eid) if eid else None
            if st is not None and st.state == "unavailable":
                if self.mode == "blad":
                    raise RuntimeError("offline")
                return None
            self.writes.append((domain, service, data))
            return await real(domain, service, data, **kw)

        hass.services.async_call = call

    def down(self):
        self.saved = {e: (self.S.get(e).state, dict(self.S.get(e).attributes or {})) for e in self.ents}
        for e in self.ents:
            self.S.set(e, "unavailable")

    def up(self):
        for e, (s, a) in self.saved.items():
            self.S.set(e, s, a)


def base(hour):
    return dt_util.now().replace(hour=hour, minute=0, second=0, microsecond=0)


async def start(kind, mode="cisza"):
    """Okno z harmonogramu wystartowało i trwa: sprzedaż 17:00–18:00 albo ładowanie z sieci 05:00–06:00."""
    hass, c, opt, rt = build(); S = hass.states
    c.data = {"energy_battery_charge_today": 0.0, "energy_pv_today": 30.0}
    if kind == "sale":
        t0 = base(17)
        S.set("time.bms_bateria_sprzedaz_start", "17:00:00"); S.set("time.bms_bateria_sprzedaz_stop", "18:00:00")
        S.set("switch.bms_bateria_sprzedaz_1", "on")
    else:
        t0 = base(5)
        S.set("time.bms_start_grid_charge", "05:00:00"); S.set("time.bms_stop_grid_charge", "06:00:00")
        S.set("switch.bms_ladowanie_z_sieci_1", "on")
    active = rt.is_selling if kind == "sale" else rt.grid_charging_on
    await rt.process_rules(t0); await settle(hass)
    rt._startup_done = True                                        # HA działa od dawna
    check(f"{kind}: warunek testu — okno wystartowało", active())
    return hass, c, rt, Link(hass, c, mode), t0, active


async def minutes(hass, rt, t0, first, last):
    for m in range(first, last):
        now = t0 + timedelta(minutes=m)
        try:
            await rt.process_rules(now)
        except Exception:  # noqa: BLE001
            pass
        await rt.enforce_guard(now)
        await settle(hass)


def entries(rt):
    ents = list(rt.log.entries.values()) if isinstance(rt.log.entries, dict) else list(rt.log.entries)
    return [e["msg"] for e in ents]


async def main():
    # --- krótka (4 min) i długa (45 min) przerwa w chwili końca okna
    for kind in ("sale", "grid"):
        for mode in ("cisza", "blad"):
            for down, up in ((59, 63), (55, 101)):
                hass, c, rt, link, t0, active = await start(kind, mode)
                await minutes(hass, rt, t0, 1, down)
                link.down()
                await minutes(hass, rt, t0, down, up)
                link.up()
                check(f"{kind}/{mode}/{up - down} min: po powrocie falownik nadal w starym trybie (warunek testu)", active())
                await minutes(hass, rt, t0, up, up + 2)
                check(f"{kind}/{mode}/{up - down} min: STOP ponowiony od razu po powrocie", not active(), entries(rt)[-4:])
                await minutes(hass, rt, t0, up + 2, up + 20)
                n = len(link.writes)
                await minutes(hass, rt, t0, up + 20, up + 60)
                check(f"{kind}/{mode}/{up - down} min: potwierdzone — brak dalszych zapisów i pusta lista", len(link.writes) == n
                      and not rt.state.get("pending_stop"), (link.writes[n:], rt.state.get("pending_stop")))

    # --- zwykły STOP przy łączności: nic nie jest ponawiane
    hass, c, rt, link, t0, active = await start("sale")
    await minutes(hass, rt, t0, 1, 90)
    stops = [w for w in link.writes if (w[2] or {}).get("option") == "Zero Export To Load"]
    check("zwykły STOP: jedno polecenie, lista pusta", not active() and len(stops) == 1 and not rt.state.get("pending_stop"), stops)

    # --- falownik z opóźnieniem pokazuje nowy stan: nie ponawiamy przed upływem zwłoki
    hass, c, rt, link, t0, active = await start("sale")
    await minutes(hass, rt, t0, 1, 60)
    mode0 = hass.states.get("select.inverter_work_mode")
    old = (mode0.state, dict(mode0.attributes or {}))
    await rt.run_command("nadwyzka_9700w", source="ręcznie"); await settle(hass)
    hass.states.set("select.inverter_work_mode", *old)             # odczyt jeszcze stary
    n = len(link.writes)
    await rt.enforce_guard(t0 + timedelta(minutes=60, seconds=10)); await settle(hass)
    await rt.enforce_guard(t0 + timedelta(minutes=60, seconds=70)); await settle(hass)
    check("opóźniony odczyt: brak ponowienia w pierwszych 2 minutach", len(link.writes) == n, link.writes[n:])
    hass.states.set("select.inverter_work_mode", "Zero Export To Load", old[1])
    await rt.enforce_guard(t0 + timedelta(minutes=64)); await settle(hass)
    check("opóźniony odczyt: potwierdzone bez ponawiania", len(link.writes) == n and not rt.state.get("pending_stop"))

    # --- nowy start po nieudanym STOP kasuje zaległe polecenie
    hass, c, rt, link, t0, active = await start("grid")
    link.down()
    await rt.run_command("wylacz_ladowanie_siec", source="ręcznie"); await settle(hass)
    check("STOP bez łączności zapamiętany", "grid" in (rt.state.get("pending_stop") or {}), rt.state.get("pending_stop"))
    link.up()
    await rt.run_command("wlacz_ladowanie_siec", source="ręcznie"); await settle(hass)
    await rt.enforce_guard(t0 + timedelta(minutes=20)); await settle(hass)
    check("nowy start: ładowanie zostaje, zaległy STOP skasowany", active() and not rt.state.get("pending_stop"), rt.state.get("pending_stop"))

    # --- restart HA przy falowniku offline: STOP z harmonogramu w ogóle nie zadziałał — znacznik zostaje
    hass, c, rt, link, t0, active = await start("sale")
    link.down()
    rt.fired.clear(); rt._guard_last.clear()
    await rt.enforce_guard(t0 + timedelta(minutes=70)); await settle(hass)
    check("offline po restarcie: znacznik okna nie przepada", bool(rt.state.get("sale_sched")))
    rt._startup_done = False
    rt._startup_t0 = t0
    await rt._startup_check(t0 + timedelta(minutes=75))
    check("samokontrola przy falowniku offline: znacznik nie przepada", bool(rt.state.get("sale_sched")))
    link.up()
    await rt.enforce_guard(t0 + timedelta(minutes=80)); await settle(hass)
    check("po powrocie: awaryjny STOP kończy sprzedaż", not active(), entries(rt)[-4:])

    # --- szybka akcja kończy się bez łączności
    hass, c, opt, rt = build(); S = hass.states
    rt._startup_done = True
    await rt.quick_set("sell", 0.5); await settle(hass)
    link = Link(hass, c)
    link.down()
    later = dt_util.now() + timedelta(minutes=31)
    await rt.quick_tick(later); await settle(hass)
    link.up()
    check("szybka sprzedaż: warunek testu — nadal sprzedaje", rt.is_selling())
    await rt.enforce_guard(later + timedelta(minutes=2)); await settle(hass)
    check("szybka sprzedaż: kończy się po powrocie łączności", not rt.is_selling(), entries(rt)[-4:])

    # --- „Wymuś ładowanie” wyłączone bez łączności
    hass, c, opt, rt = build(); S = hass.states
    rt._startup_done = True
    from custom_components.bms_komp_dec import switch as sw_mod
    hass.data.setdefault("bms_komp_dec", {})["x"] = c
    sw = sw_mod.BmsSwitch.__new__(sw_mod.BmsSwitch)
    sw.hass, sw._key, sw._is_on, sw._entry = hass, "force_charge_battery", False, None
    sw._cfg = lambda: c.config
    sw.async_write_ha_state = lambda: None
    await sw.async_turn_on()
    check("wymuś ładowanie: warunek testu — ładuje", rt.grid_charging_on())
    link = Link(hass, c)
    opts = dict(S.get("select.inverter_time_of_use").attributes or {})
    S.set("select.inverter_time_of_use", "unavailable", opts)
    await sw.async_turn_off(); await settle(hass)
    S.set("select.inverter_time_of_use", "Disabled", opts)
    await rt.enforce_guard(base(12)); await rt.enforce_guard(base(12) + timedelta(minutes=3)); await settle(hass)
    check("wymuś ładowanie: wyłączenie dochodzi po powrocie łączności", not rt.grid_charging_on(), rt.state.get("pending_stop"))

    # --- tryb awaryjny w trakcie okna: po powrocie danych okno trwa dalej
    hass, c, rt, link, t0, active = await start("grid")
    await minutes(hass, rt, t0, 1, 10)
    link.down()
    await minutes(hass, rt, t0, 10, 35)
    check("tryb awaryjny zadziałał (warunek testu)", rt.failsafe_active())
    link.up()
    await minutes(hass, rt, t0, 35, 40)
    check("okno nadal otwarte: ładowanie nie jest przerywane po powrocie", active(), entries(rt)[-4:])
    await minutes(hass, rt, t0, 40, 70)
    check("koniec okna: ładowanie wyłączone", not active())

    # --- limit przyłącza: przywrócenie prądu nie przepada przy braku łączności
    hass, c, opt, rt = build(); S = hass.states
    eid = "number.inverter_battery_grid_charging_current"
    S.set(eid, 20, {"max": 185})
    rt.state["grid_limit"] = {"auto": 20.0, "base": 100.0}
    gl = gridlimit.GridLimiter(rt)
    real_eid = gridlimit.grid_charge_current_eid
    gridlimit.grid_charge_current_eid = lambda h, cfg: eid
    S.set(eid, "unavailable", {"max": 185})
    await gl.tick(base(12))
    check("limit przyłącza: brak łączności — prąd sprzed redukcji nadal pamiętany", (rt.state.get("grid_limit") or {}).get("base") == 100.0,
          rt.state.get("grid_limit"))
    S.set(eid, 20, {"max": 185})
    await gl.tick(base(12) + timedelta(minutes=1))
    check("limit przyłącza: po powrocie prąd przywrócony", float(S.get(eid).state) == 100.0, S.get(eid).state)
    await gl.tick(base(12) + timedelta(minutes=2))
    check("limit przyłącza: potwierdzone i wyczyszczone", not rt.state.get("grid_limit"), rt.state.get("grid_limit"))
    gridlimit.grid_charge_current_eid = real_eid


asyncio.run(main())
print(f"STOP_OFFLINE PASS={common.PASS} FAIL={common.FAIL}")
