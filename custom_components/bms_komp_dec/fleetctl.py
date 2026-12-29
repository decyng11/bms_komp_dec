"""Sterowanie kilkoma falownikami — TRYB TESTÓW: liczymy polecenia dla każdego zestawu i pokazujemy je w panelu oraz dzienniku.

Ten moduł niczego nie wysyła: nie woła żadnej usługi Home Assistanta i nie dotyka połączenia z falownikiem (pilnuje tego test_fleetctl.py).
Falownikiem, którym steruje EMS, dalej steruje zwykły mechanizm (runtime.run_command); pozostałe są tylko do odczytu.

Zasady podziału (czysta funkcja `plan`):
- wszystkie zestawy za jednym licznikiem robią naraz to samo; nigdy jeden nie ładuje się z sieci, gdy inny sprzedaje,
- sprzedaż dzielona według energii ponad rezerwę, ładowanie według brakującej energii, więc baterie schodzą i ładują się razem,
- moc zestawu nie przekracza jego największej mocy, a suma limitu przyłącza,
- zestaw, który nie bierze udziału, nie ładuje się energią sprzedawaną przez inny i nie oddaje energii na ładowanie innego,
- brak odczytu z któregokolwiek falownika zatrzymuje sprzedaż i ładowanie we wszystkich zestawach,
- energia z sieci zapisana w baterii nie jest sprzedawana."""
from __future__ import annotations

import logging
import math
import re
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from . import brands
from . import inverter_ctl as ictl
from .const import CONF_MAX_CHARGE_POWER_W, CONF_MAX_DISCHARGE_POWER_W, DEFAULT_MAX_CHARGE_POWER_W, DEFAULT_MAX_DISCHARGE_POWER_W
from .helpers import number_value, state_float, switch_on

_LOGGER = logging.getLogger(__name__)

STATE = "fleet_trial"
MIN_W = 300.0                 # mniejszej mocy nie opłaca się zlecać
MIN_KWH = 0.2
FLOW_W = 300.0                # przepływ poniżej tej mocy to szum
LOG_MAX = 60
LOG_GAP_S = 300               # sama zmiana mocy trafia do dziennika najwyżej co 5 minut
TRACK_GAP_S = 180
KINDS = {"sell": "Sprzedaż z baterii do sieci", "grid": "Ładowanie z sieci", "hold": "Wstrzymanie baterii", "block": "Blokada ładowania z paneli", "normal": "Zwykła praca"}
ACTIONS = {"sell": "sprzedaje", "grid": "ładuje się z sieci", "hold": "czeka", "block": "nie ładuje się", "normal": "pracuje zwykle", "none": "bez baterii"}


def _kwh(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") + " kWh"


def _floor100(w: float) -> float:
    return math.floor(w / 100.0 + 1e-6) * 100.0


def _spread(want: dict[str, float], limit: float | None) -> dict[str, float]:
    """Zmniejsza moce w tej samej proporcji, żeby suma zmieściła się w limicie."""
    total = sum(want.values())
    if limit is None or total <= limit or total <= 0:
        return want
    k = max(0.0, limit) / total
    return {i: w * k for i, w in want.items()}


def plan(kind: str, sets: list[dict[str, Any]], groups: dict[str, dict[str, Any]], main_w: float = 0.0, target: float | None = None, grid_tol: float = 0.5) -> dict[str, Any]:
    """Polecenia dla zestawów. sets: [{id, name, group, battery, soc, cap, floor, charge_w, max_charge_w, max_discharge_w, offline, main, grid_kwh}],
    charge_w > 0 = ładowanie; groups: {licznik: {grid_w (pobór > 0), import_limit_w, export_limit_w}}. Zwraca {kind, stop, sets: {id: {action, w, why}}}."""
    out: dict[str, dict[str, Any]] = {s["id"]: {"action": "normal" if s["battery"] else "none", "w": 0.0, "why": ""} for s in sets}
    bats = [s for s in sets if s["battery"]]

    def stop(why: str) -> dict[str, Any]:
        for s in bats:
            out[s["id"]] = {"action": "normal", "w": 0.0, "why": ""}
        return {"kind": "normal", "wanted": kind, "stop": why, "sets": out}

    if kind not in ("sell", "grid"):
        for s in bats:
            out[s["id"]]["action"] = kind if kind in ("hold", "block") else "normal"
        return {"kind": kind if kind in KINDS else "normal", "wanted": kind, "stop": "", "sets": out}

    off = [s["name"] for s in bats if s["offline"] or s["soc"] is None]
    if off:
        return stop(f"Brak odczytu: {', '.join(off)}. Bez kompletu danych EMS nie sprzedaje i nie ładuje z sieci w żadnym zestawie.")
    sell = kind == "sell"
    if sell:
        for s in bats:
            g = (groups.get(s["group"]) or {}).get("grid_w")
            if (s["charge_w"] or 0.0) > FLOW_W and g is not None and g > FLOW_W:
                return stop(f"{s['name']} ładuje się teraz z sieci. Dopóki to trwa, żaden zestaw nie sprzedaje.")

    need: dict[str, float] = {}
    for s in bats:
        o, cap, mx = out[s["id"]], s["cap"] or 0.0, s["max_discharge_w"] if sell else s["max_charge_w"]
        if cap <= 0:
            o["why"] = "Podaj pojemność baterii."
        elif not mx or mx <= 0:
            o["why"] = "Podaj największą moc baterii."
        elif sell and s["grid_kwh"] > grid_tol:
            o["why"] = f"Ma w baterii {_kwh(s['grid_kwh'])} z sieci, a tej energii EMS nie sprzedaje."
        else:
            e = (s["soc"] - s["floor"] if sell else (100.0 if target is None else target) - s["soc"]) * cap / 100.0
            if e > MIN_KWH:
                need[s["id"]] = e
            else:
                o["why"] = "Nie ma energii ponad rezerwę." if sell else "Jest już naładowany do celu."
    if not need:
        return {"kind": "normal", "wanted": kind, "stop": "Żaden zestaw nie może teraz sprzedawać." if sell else "Żaden zestaw nie potrzebuje teraz ładowania z sieci.", "sets": out}

    by = {s["id"]: s for s in bats}
    main = next((i for i in need if by[i]["main"]), None)
    mx = {i: float(by[i]["max_discharge_w"] if sell else by[i]["max_charge_w"]) for i in need}
    rate = main_w / need[main] if main and main_w > 0 else None                      # tempo z planu: wszystkie kończą razem z zestawem sterowanym
    want = {i: min(mx[i], rate * need[i]) if rate else mx[i] for i in need}
    done: dict[str, float] = {}
    for gid in {s["group"] for s in bats}:
        g = groups.get(gid) or {}
        mine = {i: w for i, w in want.items() if by[i]["group"] == gid}
        limit = g.get("export_limit_w") if sell else g.get("import_limit_w")
        room = None
        if limit:
            if g.get("grid_w") is None:
                for i in mine:
                    out[i]["why"] = "Brak odczytu licznika, więc EMS nie wie, ile zmieści się w limicie przyłącza."
                mine = {}
            else:
                base = g["grid_w"] - sum((s["charge_w"] or 0.0) for s in bats if s["group"] == gid)      # sieć bez baterii: dom minus panele
                room = limit + base if sell else limit - base
        cut = room is not None and sum(mine.values()) > room
        mine = {i: _floor100(w) for i, w in _spread(mine, room).items()}
        for i, w in list(mine.items()):
            if w < MIN_W:
                mine.pop(i)
                out[i]["why"] = out[i]["why"] or ("Limit oddawania zajmuje już produkcja z paneli." if sell else "Limit poboru zajmuje już dom.") if cut else "Za mała moc, żeby zaczynać."
            elif cut:
                out[i]["why"] = "Moc zmniejszona, żeby zmieścić się w limicie przyłącza."
        done.update(mine)
        for s in bats:
            if s["group"] != gid:
                continue
            o = out[s["id"]]
            if s["id"] in mine:
                o.update(action=kind, w=mine[s["id"]])
            elif mine:                                                              # nie bierze udziału: bateria nie przelewa się do baterii
                o["action"] = "block" if sell else "hold"
                o["why"] = (o["why"] + " " if o["why"] else "") + ("Nie może się ładować energią, którą sprzedaje inny zestaw." if sell else "Nie może oddawać energii, bo ładowałby nią inny zestaw.")
    if not done:
        return {"kind": "normal", "wanted": kind, "stop": "Na przyłączu nie ma teraz miejsca na " + ("sprzedaż z baterii." if sell else "ładowanie z sieci."), "sets": out}
    return {"kind": kind, "wanted": kind, "stop": "", "sets": out}


# ---------------------------------------------------------------- polecenia dla jednego falownika (tylko opis)
_TAIL = re.compile(r"^select\.(?:(?P<p>.+)_)?(?P<t>work_mode|ems_mode|storage_control_mode)$")


def steps_for(hass, mode_eid: str, action: str, w: float, soc: float | None = None) -> tuple[list[dict[str, Any]], str]:
    """(kroki, uwaga): co EMS ustawiłby w tym falowniku. Encje tylko z jego własnym przedrostkiem, niczego nie szukamy po całym systemie."""
    m = _TAIL.match(mode_eid or "")
    if m is None:
        return [], "EMS nie zna jeszcze poleceń dla tego falownika. Można go tylko odczytywać."
    prefix = m.group("p")
    brand = brands.brand_of(hass, mode_eid)
    if brand is None:
        return [], "Falownik nie podaje listy trybów, więc nie da się ułożyć poleceń."

    def eid(dom: str, tail: str) -> str:
        e = f"{dom}.{prefix}_{tail}" if prefix else f"{dom}.{tail}"
        if hass.states.get(e) is None:
            raise LookupError(tail)
        return e

    def opt(e: str, kind: str) -> str:
        v = ictl.pick_option(hass, e, kind)
        if v is None:
            raise LookupError(f"opcja „{ictl.OPTION_CANDIDATES[kind][0]}”")
        return v

    def num(e: str, v: float) -> float:
        v = ictl.clamp_to_entity(hass, e, v)
        return int(v) if float(v).is_integer() else round(float(v), 1)

    try:
        if brand == brands.DEYE:
            if action == "sell":
                raw = [(mode_eid, opt(mode_eid, "export")), (x := eid("number", "export_surplus_power"), num(x, w))]
            elif action == "grid":
                volts = state_float(hass, eid("sensor", "battery_voltage"))
                if not volts or volts < 10:
                    return [], "Brak napięcia baterii, a z niego liczy się prąd ładowania."
                raw = [(x := eid("number", "battery_grid_charging_current"), num(x, math.floor(w / volts))), (t := eid("select", "time_of_use"), opt(t, "tou_off"))]
            elif action == "block":
                raw = [(eid("number", "battery_max_charging_current"), 0)]
            elif action == "hold":
                if soc is None:
                    return [], "Brak poziomu baterii."
                return [], f"SOC bieżącego programu Time of Use na {soc:.0f}%, żeby bateria stała."
            else:
                raw = [(mode_eid, opt(mode_eid, "zero")), (t := eid("select", "time_of_use"), opt(t, "tou_on"))]
        else:
            key = {"sell": "sprzedaz_6000w", "grid": "wlacz_ladowanie_siec", "block": "zablokuj_ladowanie", "normal": "nadwyzka_9700w"}.get(action)
            if action in ("sell", "block") and brand == brands.MAPPED and brands.pick(hass, mode_eid, "export_ac") is None:
                return [], "Ten falownik nie oddaje prądu do sieci."
            if action == "hold":
                v = brands.pick(hass, mode_eid, "hold")
                if v is None:
                    return [], "Ten falownik nie ma trybu wstrzymania baterii."
                raw = [(mode_eid, v)]
            else:
                raw = [(e, v) for _d, e, v in brands.steps(hass, {"work_mode": mode_eid}, brand, key, sell_w=w, charge_w=w, discharge_w=w, normal_current=None)]
                head = f"{prefix}_" if prefix else ""
                if any(not e.partition(".")[2].startswith(head) for e, _v in raw):
                    return [], "Nie ma kompletu encji sterujących tego falownika."
    except LookupError as err:
        return [], f"Brakuje encji sterującej: {err.args[0]}."
    except Exception as err:  # noqa: BLE001 — opis poleceń nie może zatrzymać reszty
        return [], f"Nie da się ułożyć poleceń: {err}"
    rows = []
    for e, v in raw:
        st = hass.states.get(e)
        attrs = (st.attributes or {}) if st is not None else {}
        rows.append({"eid": e, "name": str(attrs.get("friendly_name") or e), "value": f"{v} {attrs.get('unit_of_measurement') or ''}".strip(), "now": str(st.state) if st is not None else ""})
    return rows, ""


# ---------------------------------------------------------------- dane z EMS → plan → panel i dziennik
class FleetTrial:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._ts: float | None = None

    # ---- ustawienia i pamięć
    def mem(self) -> dict[str, Any]:
        m = self.rt.state.get(STATE)
        if not isinstance(m, dict):
            m = self.rt.state[STATE] = {}
        if not isinstance(m.get("log"), list):
            m["log"] = []
        if not isinstance(m.get("grid"), dict):
            m["grid"] = {}
        return m

    def set(self, data: dict[str, Any]) -> None:
        m = self.mem()
        if "on" in data:
            m["on"] = data["on"] in (True, "true", "on", 1, "1")
            self.rt.log.add("fleet", f"Tryb testów kilku falowników {'włączony' if m['on'] else 'wyłączony'}", "info")
        if "export_kw" in data:
            try:
                v = float(str(data["export_kw"] or 0).replace(",", "."))
            except ValueError as err:
                raise ValueError("Limit oddawania wpisz jako liczbę w kW") from err
            if not 0 <= v <= 1000:
                raise ValueError("Limit oddawania wpisz jako liczbę w kW")
            m["export_kw"] = round(v, 2)
        self.rt._save_state()  # noqa: SLF001

    @property
    def on(self) -> bool:
        return self.mem().get("on") is not False

    # ---- co EMS chce teraz zrobić
    def intent(self, now: datetime) -> tuple[str, float, float | None]:
        """(rodzaj, moc dla zestawu sterowanego w W, cel SOC). Gdy zapis do falownika jest wyłączony, liczą się same okna z harmonogramu."""
        rt, hass = self.rt, self.rt.hass
        cfg = rt.optimizer.config if isinstance(getattr(rt.optimizer, "config", None), dict) else {}
        if rt.failsafe_active():
            return "normal", 0.0, None
        window = any(switch_on(hass, sw, False) and rt._sched_window_open(key, now)  # noqa: SLF001
                     for key, sw in (("bateria_sprzedaz_start", "bateria_sprzedaz_1"), ("bateria_sprzedaz_start_2", "bateria_sprzedaz_2")))
        grid = rt.in_grid_charge_window(now) or (rt.grid_charging_on() and rt.grid_charge_owner(now) is not None)
        sell = (rt.is_selling() or window) and rt.sell_block_reason(strict_grid=True) is None
        if grid:                                                                    # ładowanie z sieci wyklucza sprzedaż w każdym zestawie
            return "grid", brands.charge_power_w(hass, cfg), rt.grid_target(now)
        if sell:
            w, fit = brands.powers(hass, cfg)[0], rt.planned_sale_power_w(now)
            return "sell", min(w, fit) if fit else w, None
        if (rt.state.get("battery_hold") or {}).get("active"):
            return "hold", 0.0, None
        return ("block", 0.0, None) if rt.pv_charge_blocked() else ("normal", 0.0, None)

    def _max_w(self, inv: dict[str, Any]) -> float | None:
        """Moc znamionowa falownika [W], jeśli ją podaje."""
        m = _TAIL.match(inv.get("mode_eid") or "")
        if m is None:
            return None
        head, get = f"{m.group('p')}_" if m.group("p") else "", self.rt.hass.states.get
        for eid, attr in ((f"sensor.{head}device", "Rated Power"), (f"number.{head}ems_power_limit", "max")):      # Deye i falowniki z map
            st = get(eid)
            try:
                v = float((st.attributes or {}).get(attr)) if st is not None else 0.0
            except (TypeError, ValueError):
                continue
            if 500 <= v <= 500000:
                return v
        return None

    def _sets(self) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any], str, dict[str, Any]]:
        rt = self.rt
        cfg, main, res = rt._fleet_eval()  # noqa: SLF001
        conf = rt.optimizer.config if isinstance(getattr(rt.optimizer, "config", None), dict) else {}
        invs = {i["id"]: i for i in cfg["inverters"]}
        bat_power = {}
        for b in cfg["batteries"]:
            bat_power[b["cluster"]] = bat_power.get(b["cluster"], 0.0) + (b.get("power_kw") or 0.0) * 1000.0
        groups: dict[str, dict[str, Any]] = {}
        sets, grid_mem = [], self.mem()["grid"]
        for c in res["clusters"]:
            rows = c["inverters"]
            if not rows:
                continue
            lead = next((r for r in rows if r["role"] == "master"), rows[0])
            gid = lead["meter"] or lead["id"]
            is_main = any(r["id"] == main for r in rows)
            for r in rows:
                if (r["meter"] or r["id"]) == r["id"]:
                    groups.setdefault(r["id"], {})["grid_w"] = None if r["grid_kw"] is None else r["grid_kw"] * 1000.0
            rated = [self._max_w(invs[r["id"]]) for r in rows]
            auto = bat_power.get(c["id"]) or (sum(rated) if all(rated) else None)
            s = {"id": c["id"], "name": c["name"], "group": gid, "battery": bool(c["batteries"]), "soc": c["soc"], "cap": c["capacity_kwh"], "main": is_main,
                 "charge_w": (c["charge_kw"] or 0.0) * 1000.0, "offline": any(r["online"] is False or r["power_kw"] is None and r["charge_kw"] is None for r in rows),
                 "floor": max(rt.sell_soc_threshold(), 0.0), "grid_kwh": rt.grid_batt_kwh() if is_main else float(grid_mem.get(c["id"]) or 0.0),
                 "max_charge_w": auto, "max_discharge_w": auto, "lead": lead["id"], "rows": rows}
            if is_main:
                s["max_charge_w"] = float(conf.get(CONF_MAX_CHARGE_POWER_W) or DEFAULT_MAX_CHARGE_POWER_W)
                s["max_discharge_w"] = float(conf.get(CONF_MAX_DISCHARGE_POWER_W) or DEFAULT_MAX_DISCHARGE_POWER_W)
            sets.append(s)
        imp, exp = number_value(rt.hass, "grid_import_limit_kw", 0.0) * 1000.0, float(self.mem().get("export_kw") or 0.0) * 1000.0
        mine = next((s["group"] for s in sets if s["main"]), "")
        for gid, g in groups.items():
            g["import_limit_w"], g["export_limit_w"] = (imp or None, exp or None) if gid == mine else (None, None)
        return sets, groups, invs, main, cfg

    def _track(self, sets: list[dict[str, Any]], groups: dict[str, dict[str, Any]], ts: float) -> None:
        """Ile energii z sieci jest w bateriach pozostałych zestawów (jak runtime._track_grid_batt dla zestawu sterowanego)."""
        prev, self._ts = self._ts, ts
        if prev is None or not 0 < ts - prev <= TRACK_GAP_S:
            return
        h, mem = (ts - prev) / 3600.0, self.mem()["grid"]
        for s in sets:
            g = (groups.get(s["group"]) or {}).get("grid_w")
            if s["main"] or not s["battery"] or s["soc"] is None or not s["cap"]:
                continue
            v, c = float(mem.get(s["id"]) or 0.0), s["charge_w"]
            if c > 0:
                v += min(c, max(0.0, (c if g is None else g) - 100.0)) / 1000.0 * h
            else:
                v -= max(0.0, -c - max(0.0, -(g or 0.0))) / 1000.0 * h
            mem[s["id"]] = round(min(max(0.0, v), s["soc"] / 100.0 * s["cap"]), 3)
        for k in set(mem) - {s["id"] for s in sets}:
            mem.pop(k)

    def view(self, now: datetime | None = None, track: bool = False) -> dict[str, Any] | None:
        """Obraz do panelu; None przy jednym falowniku."""
        rt = self.rt
        if len((rt.state.get("fleet") or {}).get("inverters") or []) < 2:
            return None
        m, now = self.mem(), now or dt_util.now()
        out: dict[str, Any] = {"on": self.on, "export_kw": float(m.get("export_kw") or 0.0), "log": list(m["log"])[-30:][::-1]}
        if not self.on:
            return out
        sets, groups, invs, main, _cfg = self._sets()
        if track:
            self._track(sets, groups, now.timestamp())
            for s in sets:
                if not s["main"]:
                    s["grid_kwh"] = float(m["grid"].get(s["id"]) or 0.0)
        kind, w, target = self.intent(now)
        res = plan(kind, sets, groups, w, target, max(0.0, number_value(rt.hass, "grid_arbitrage_block_kwh", 0.5)))
        notes, rows = [], []
        for s in sets:
            o = res["sets"][s["id"]]
            items = []
            for r in sorted(s["rows"], key=lambda r: r["id"] != s["lead"]):
                it = {"id": r["id"], "name": r["name"], "real": r["id"] == main, "steps": [], "note": ""}
                if o["action"] == "none":
                    pass
                elif r["id"] == s["lead"]:
                    it["steps"], it["note"] = steps_for(rt.hass, invs[r["id"]]["mode_eid"], o["action"], o["w"], s["soc"])
                else:
                    it["note"] = f"Bez osobnego polecenia: ustawienia ma przejąć od głównego „{invs[s['lead']]['name']}”. Trzeba to sprawdzić na tym modelu."
                items.append(it)
            if main in {r["id"] for r in s["rows"]} and main != s["lead"]:
                notes.append(f"EMS jest podłączony do podrzędnego falownika w: {s['name']}. Do sterowania zestawem powinien być podłączony do głównego.")
            rows.append({"id": s["id"], "name": s["name"], "action": o["action"], "label": ACTIONS[o["action"]], "w": round(o["w"]), "why": o["why"], "soc": s["soc"], "real": s["main"], "inverters": items})
        if len({s["group"] for s in sets}) > 1:
            notes.append("Zestawy stoją za różnymi licznikami. EMS zna limit przyłącza tylko dla licznika sterowanego falownika.")
        out.update(kind=res["kind"], title=KINDS.get(res["kind"], KINDS["normal"]), wanted=KINDS.get(res["wanted"], ""), stop=res["stop"], sets=rows, notes=notes, import_kw=number_value(rt.hass, "grid_import_limit_kw", 0.0),
                   total_w=sum(r["w"] for r in rows))
        return out

    async def tick(self, now: datetime) -> None:
        """Co minutę: zapis w dzienniku, gdy polecenia byłyby inne niż poprzednio. Do falowników nic nie idzie."""
        if len((self.rt.state.get("fleet") or {}).get("inverters") or []) < 2 or not self.on:
            return
        v = self.view(now, track=True)
        m, ts = self.mem(), now.timestamp()
        shape = [[r["id"], r["action"]] for r in v["sets"]] + [[v["stop"][:40], ""]]
        power = [round(r["w"] / 1000.0) for r in v["sets"]]
        old = m.get("sig") if isinstance(m.get("sig"), dict) else {}
        if old.get("shape") == shape and (old.get("power") == power or ts - float(old.get("ts") or 0) < LOG_GAP_S):
            return
        m["sig"] = {"shape": shape, "power": power, "ts": ts}
        first = not old and all(r["action"] in ("normal", "none") for r in v["sets"]) and not v["stop"]
        if not first:
            parts = [f"{r['name']}: {r['label']}" + (f" {r['w'] / 1000:.1f} kW".replace(".", ",") if r["w"] else "") for r in v["sets"] if r["action"] != "none"]
            text = (v["stop"] + " " if v["stop"] else "") + "; ".join(parts)
            m["log"] = (m["log"] + [{"ts": round(ts), "title": v["title"], "text": text[:300]}])[-LOG_MAX:]
            self.rt.log.add("fleet", f"TRYB TESTÓW, {v['title'].lower()}: {text}. Nic nie wysłano.", "info")
        self.rt._save_state()  # noqa: SLF001
