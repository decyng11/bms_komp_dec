"""Wstrzymanie baterii (tryb „standby”) w godzinach, w których szkoda ją zużywać.

Falownik sam rozładowuje baterię, gdy dom bierze prąd. Gdy energia z baterii jest wtedy warta mniej niż za chwilę
(np. noc po 0,68 zł/kWh, a od 6:00 szczyt po 1,29 zł/kWh), plan zostawia ją na później, a dom jedzie z sieci.

Część 1 (czysta, bez HA): `plan_hold` wybiera godziny wstrzymania symulacją kosztu całego horyzontu — działa przy każdej taryfie
(stałej, strefowej, dynamicznej), bo patrzy tylko na ceny zakupu godzina po godzinie.

Część 2: `BatteryHold` — sterownik przez programy Time of Use (jedyna metoda). Gdy dom bierze prąd, a SOC programu jest równy
bieżącemu SOC baterii, falownik nie ma czego rozładować i dom jedzie z sieci (sieć zasila też obciążenie, bateria stoi).
Zmieniamy WYŁĄCZNIE „SOC” aktywnego programu (i programów, które zaczną się w trakcie wstrzymania) na bieżący SOC; godzin,
trybu ładowania i mocy nie ruszamy. Bezpieczniki:
- oryginalne SOC programów zapisujemy w stanie (i na dysku) PRZED pierwszym zapisem; przywracamy je tylko, gdy wartość
  w falowniku to wciąż ta, którą wpisaliśmy (ręczna zmiana użytkownika wygrywa);
- bez odczytu napięcia sieci albo przy jego spadku (zanik sieci) → natychmiastowe przywrócenie;
- nie działa, gdy TOU jest wyłączone, brakuje któregoś programu lub aktywny program ma włączone ładowanie z sieci/generatora;
- koniec godzin wstrzymania, wyłączenie przełącznika, stary plan, SOC przy progu, limit czasu, restart → przywrócenie;
- po VERIFY_AFTER_S sprawdzamy, czy bateria faktycznie stoi; jeśli nie — przywracamy i blokujemy tryb na 7 dni.

Falowniki innych marek (direct/maps.py) nie mają programów Time of Use: tam wstrzymanie to osobny tryb „No Discharge” (`_tick_map`)
z tymi samymi bezpiecznikami. Włączamy go tylko z pracy normalnej (Auto) i do niej wracamy; każde inne polecenie EMS ma pierwszeństwo."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Callable

from homeassistant.util import dt as dt_util

from . import brands
from .const import CONF_GRID_VOLTAGE_L1
from .inverter_floor import HOLD_KEY, read_programs
from .helpers import state_float, switch_on

_LOGGER = logging.getLogger(__name__)

MIN_GAIN_PLN = 0.04          # tyle co najmniej musi zyskać plan na jednej godzinie wstrzymania, by się opłacało (histereza)
MIN_SOC_ABOVE_FLOOR = 3.0    # przy SOC tuż nad progiem falownika nie ma czego wstrzymywać
MIN_WRITE_GAP_S = 20.0
MAX_HOLD_S = 14 * 3600       # awaryjnie: wstrzymanie nigdy nie trwa dłużej (zabezpieczenie przed zawieszonym stanem)
OUTAGE_V = 100.0             # domyślny próg zaniku sieci (jak w powiadomieniu „zanik sieci”)
MAX_RUN_H = 12               # tak daleko w przód uzbrajamy kolejne programy
NO_CHARGE = ("disabled",)    # tryb ładowania programu, przy którym wolno nam podnieść jego SOC


def programs_available(hass) -> bool:
    """Czy falownik ma komplet encji programów Time of Use potrzebnych do wstrzymania."""
    try:
        return read_programs(hass) is not None
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ część 1: plan
def _simulate(hours: list[dict], soc0: float, cap: float, eff: float, wear: float, max_chg: float,
              hold: set[int], term_price: float) -> float:
    """Koszt (zł) całego horyzontu przy zbiorze godzin wstrzymania `hold` (indeksy w `hours`); niższy = lepiej.

    hours[i]: buy, sell (None = 0), pv, load [kWh], floor [%], grid (bool), target [%], sale (bool).
    SOC końcowy wyceniamy po najtańszej cenie zakupu w horyzoncie (tyle kosztuje jego odtworzenie)."""
    soc, cost = soc0, 0.0
    for i, h in enumerate(hours):
        delta = h["pv"] - h["load"]
        buy = h["buy"]
        if h.get("sale"):
            continue                                   # okno sprzedaży z baterii jest takie samo w obu wariantach
        if h.get("grid"):
            new = min(soc + (delta + max_chg * eff) / cap * 100.0, max(h.get("target") or 100.0, soc))
            eb = (new - soc) / 100.0 * cap
            imp = max(0.0, (eb - delta) / eff) if eff > 0 else 0.0
            cost += imp * buy
            soc = min(100.0, new)
            continue
        if delta >= 0:
            room = (100.0 - soc) / 100.0 * cap
            to_batt = min(delta, room)
            soc += to_batt / cap * 100.0
            cost -= (delta - to_batt) * (h.get("sell") or 0.0)      # nadwyżka poza pełną baterią idzie do sieci
            continue
        need = -delta
        if i in hold:
            cost += need * buy
            continue
        fl = min(max(h.get("floor") or 0.0, 0.0), soc)
        avail = max(0.0, (soc - fl) / 100.0 * cap)
        use = min(need, avail)
        soc -= use / cap * 100.0
        cost += (need - use) * buy + use * wear
    cost -= (soc - soc0) / 100.0 * cap * term_price   # wartość energii, która została (lub ubyła) w baterii
    return cost


def plan_hold(hours: list[dict], soc0: float, cap: float, eff: float = 1.0, wear: float = 0.0, max_chg: float = 3.0) -> list[int]:
    """Indeksy godzin (w `hours`), w których bateria ma stać. Zachłannie od najtańszych godzin: dodajemy godzinę,
    jeśli symulacja kosztu horyzontu poprawia się o co najmniej MIN_GAIN_PLN."""
    if not hours or cap <= 0 or soc0 is None:
        return []
    prices = [h["buy"] for h in hours if isinstance(h.get("buy"), (int, float))]
    if len(prices) < len(hours) or len(set(round(p, 3) for p in prices)) < 2:
        return []                                       # brak cen albo cena stała w całym horyzoncie — nie ma co przesuwać
    eff = max(0.5, min(1.0, eff or 1.0))
    term = min(prices) / eff if eff else min(prices)
    cand = []
    for i, h in enumerate(hours):
        if h.get("sale") or h.get("grid") or h["pv"] - h["load"] >= 0:
            continue
        if (h.get("floor") or 0.0) >= 100.0:
            continue
        cand.append(i)
    cand.sort(key=lambda i: hours[i]["buy"])
    chosen: set[int] = set()
    base = _simulate(hours, soc0, cap, eff, wear, max_chg, chosen, term)
    for i in cand:
        trial = chosen | {i}
        c = _simulate(hours, soc0, cap, eff, wear, max_chg, trial, term)
        if base - c >= MIN_GAIN_PLN:
            chosen, base = trial, c
    # Greedy jest ślepy, gdy pojedyncza godzina nic nie daje (bateria i tak wystarczyłaby na nią), a dopiero seria godzin
    # oszczędza energię na szczyt (np. 48 h tanich cen w weekend). Sprawdzamy więc też przedrostki godzin w kolejności czasu.
    in_time = sorted(cand)
    best_set, best_cost = set(chosen), base
    for k in range(1, len(in_time) + 1):
        trial = set(in_time[:k])
        c = _simulate(hours, soc0, cap, eff, wear, max_chg, trial, term)
        if c < best_cost - 1e-9:
            best_set, best_cost = trial, c
    if best_cost < base - 1e-9:
        chosen = best_set
    if _simulate(hours, soc0, cap, eff, wear, max_chg, set(), term) - best_cost < MIN_GAIN_PLN and not chosen:
        return []
    return sorted(chosen)


# ------------------------------------------------------------------ oszczędności
STATS_DAYS = 62              # tyle dni licznika oszczędności trzymamy w stanie
MAX_ACC_GAP_S = 60.0         # dłuższa przerwa między tickami (restart, zawieszenie) nie jest doliczana
VERIFY_AFTER_S = 60.0        # tyle po podniesieniu SOC programu sprawdzamy, czy bateria faktycznie przestała oddawać energię
VERIFY_MIN_LOAD_W = 400.0    # przy mniejszym poborze domu nie da się ocenić (bateria i tak oddaje mało)
VERIFY_MAX_DISCHARGE_W = 150.0   # bateria oddaje więcej niż tyle mimo podniesionego SOC programu → falownik ignoruje program
MAP_VERIFY_AFTER_S = 120.0   # inne marki: moduły Wi-Fi odświeżają odczyty wolniej niż logger Deye
MAP_RETRY_S = 600.0          # po odrzuconym zapisie nie próbujemy co kilka sekund
MAP_PV_W = 300.0             # przy takiej nadwyżce PV falownik, którego „wstrzymanie” zatrzymuje też ładowanie, wraca do pracy normalnej
BLOCK_S = 7 * 86400.0        # po wykryciu ignorowania limitu nie próbujemy wstrzymywać przez tydzień


def hold_ref(plan: dict | None, now: datetime) -> tuple[float, float] | None:
    """(cena zakupu teraz, cena energii, którą ta godzina oszczędza — z uwzględnieniem sprawności) dla bieżącej godziny wstrzymania."""
    if not isinstance(plan, dict):
        return None
    info = plan.get("hold_info") or {}
    key = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()
    v = info.get(key)
    try:
        return float(v[0]), float(v[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def add_stats(stats: dict, day: str, kwh: float, pln: float, sec: float) -> None:
    """Dolicza do dziennego licznika oszczędności; trzyma ostatnie STATS_DAYS dni."""
    d = stats.setdefault(day, {"kwh": 0.0, "pln": 0.0, "sec": 0.0})
    d["kwh"] = round(float(d.get("kwh", 0.0)) + kwh, 4)
    d["pln"] = round(float(d.get("pln", 0.0)) + pln, 4)
    d["sec"] = round(float(d.get("sec", 0.0)) + sec, 1)
    for old in sorted(stats)[:-STATS_DAYS]:
        stats.pop(old, None)


def savings_summary(stats: dict | None, today) -> dict:
    """Podsumowanie licznika: dziś, bieżący miesiąc i cały zapisany okres (godziny, kWh trzymane w baterii, zł)."""
    out = {"today": None, "month": None, "all": None}
    if not isinstance(stats, dict) or not stats:
        return out
    ym, td = f"{today:%Y-%m}", today.isoformat()

    def agg(keys):
        k = [x for x in keys if isinstance(stats.get(x), dict)]
        return {"hours": round(sum(float(stats[x].get("sec", 0.0)) for x in k) / 3600.0, 1),
                "kwh": round(sum(float(stats[x].get("kwh", 0.0)) for x in k), 2),
                "pln": round(sum(float(stats[x].get("pln", 0.0)) for x in k), 2),
                "days": sum(1 for x in k if float(stats[x].get("sec", 0.0)) > 0)}
    out["today"] = agg([td])
    out["month"] = agg([x for x in stats if str(x).startswith(ym)])
    out["all"] = agg(list(stats))
    return out


# ------------------------------------------------------------------ część 2: sterownik
PLAN_MAX_AGE_S = 3 * 3600    # plan starszy niż to nie uzasadnia trzymania baterii


def hold_now(plan: dict | None, now: datetime) -> bool:
    """Czy bieżąca godzina jest na liście godzin wstrzymania w (świeżym) planie. plan["hold_hours"]: ISO początków godzin."""
    if not isinstance(plan, dict):
        return False
    hrs = plan.get("hold_hours") or []
    try:
        gen = datetime.fromisoformat(str(plan.get("generated_at")))
        n = now if now.tzinfo else now.replace(tzinfo=gen.tzinfo)
        if (n - gen).total_seconds() > PLAN_MAX_AGE_S:
            return False
    except (TypeError, ValueError):
        return False
    key = now.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()
    return key in {str(h)[:19] for h in hrs}


def arm_plan(progs: list[dict], now: datetime, plan: dict | None) -> tuple[dict, list[dict], int] | None:
    """Który program jest teraz aktywny i które programy trzeba uzbroić, by wstrzymanie trwało do końca ciągu godzin planu.

    Zwraca (aktywny, [programy do uzbrojenia — aktywny pierwszy], minuty do końca ciągu) albo None (teraz nie wstrzymujemy).
    Program, który zacząłby się w trakcie wstrzymania, a ma włączone ładowanie, skraca ciąg do swojego startu."""
    if not progs or not isinstance(plan, dict):
        return None
    keys = {str(h)[:19] for h in (plan.get("hold_hours") or [])}
    base = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    k = 0
    while k < MAX_RUN_H and (base + timedelta(hours=k)).isoformat() in keys:
        k += 1
    if k == 0:
        return None
    run = k * 60 - now.minute
    m = now.hour * 60 + now.minute
    cur = [p for p in progs if p["start"] <= m]
    act = cur[-1] if cur else progs[-1]
    arm = [act]
    others = sorted((p for p in progs if p is not act and p["start"] != act["start"]),
                    key=lambda p: (p["start"] - m) % 1440)
    for p in others:
        delta = (p["start"] - m) % 1440
        if delta <= 0 or delta >= run:
            continue
        if str(p["charging"]).strip().lower() not in NO_CHARGE:
            run = delta
            break
        arm.append(p)
    return act, arm, run


class BatteryHold:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._last_write = 0.0
        self._pv_pause = False
        self._dark = 0

    # --- odczyty
    def _grid_ok(self) -> tuple[bool, str]:
        rt = self.rt
        v = rt.coordinator.get_float_opt(CONF_GRID_VOLTAGE_L1)
        if v is None:
            return False, "brak odczytu napięcia sieci"
        try:
            thr = rt.monitor._thr("grid_outage") or OUTAGE_V  # noqa: SLF001
        except Exception:  # noqa: BLE001
            thr = OUTAGE_V
        if v < thr + 20.0:
            return False, f"napięcie sieci {v:.0f} V"
        return True, ""

    def _orig_map(self, st: dict) -> None:
        """Udostępnia planerowi oryginalne SOC programów (zamiast tych podniesionych przez wstrzymanie)."""
        m = {eid: float(d["orig"]) for eid, d in (st.get("progs") or {}).items() if isinstance(d, dict) and "orig" in d}
        if m:
            self.rt.hass.data[HOLD_KEY] = m
        else:
            self.rt.hass.data.pop(HOLD_KEY, None)

    async def _persist(self) -> None:
        """Natychmiastowy zapis stanu (oryginalne SOC programów!) — zwykły zapis z opóźnieniem mógłby zginąć przy awarii zasilania
        i po restarcie nikt by nie wiedział, że SOC programów trzeba przywrócić."""
        rt = self.rt
        try:
            await rt._state_store.async_save_now(dict(rt.state))  # noqa: SLF001
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: zapis stanu wstrzymania baterii: %s", err)

    def _account(self, st: dict, ts: float, now) -> None:
        """Podczas wstrzymania liczy energię, którą dom wziął z sieci zamiast z baterii, i oszczędność względem ceny, po której
        ta energia byłaby zużyta później."""
        rt = self.rt
        last = st.get("acc_ts")
        st["acc_ts"] = ts
        if last is None:
            return
        dt = ts - float(last)
        if dt <= 0 or dt > MAX_ACC_GAP_S:
            return
        data = rt.coordinator.data or {}
        load, pv = data.get("load_power"), data.get("pv_power")
        if not isinstance(load, (int, float)):
            return
        kwh = max(0.0, float(load) - max(0.0, float(pv) if isinstance(pv, (int, float)) else 0.0)) * dt / 3_600_000.0
        loc = dt_util.as_local(now) if hasattr(now, "replace") else dt_util.now()
        pr = hold_ref(rt._plan, loc)  # noqa: SLF001
        pln = kwh * (pr[1] - pr[0]) if pr else 0.0
        add_stats(rt.state.setdefault("hold_stats", {}), loc.date().isoformat(), kwh, pln, dt)
        if ts - float(st.get("saved_ts") or 0.0) > 300:
            st["saved_ts"] = ts
            rt._save_state()  # noqa: SLF001

    def _verify(self, st: dict, ts: float) -> str | None:
        """Po VERIFY_AFTER_S od podniesienia SOC programu sprawdza moc baterii. Zwraca powód zwolnienia, gdy falownik nie
        respektuje programu (bateria dalej oddaje energię do domu)."""
        if st.get("verified") or ts - float(st.get("since") or ts) < (MAP_VERIFY_AFTER_S if st.get("map") else VERIFY_AFTER_S):
            return None
        rt = self.rt
        data = rt.coordinator.data or {}
        bp, load = data.get("battery_power"), data.get("load_power")
        if not isinstance(bp, (int, float)) or not isinstance(load, (int, float)) or float(load) < VERIFY_MIN_LOAD_W:
            return None                                      # brak odczytu albo za mały pobór — spróbujemy za chwilę
        try:
            sign = 1 if int(rt.battery_sign()["sign"]) >= 0 else -1
        except Exception:  # noqa: BLE001
            return None
        discharge_w = -float(bp) * sign                      # dodatnia = bateria oddaje energię
        if discharge_w > VERIFY_MAX_DISCHARGE_W:
            rt.state["battery_hold_blocked"] = {"ts": ts, "w": round(discharge_w)}
            rt._save_state()  # noqa: SLF001
            what, back = ("włączeniu trybu „No Discharge”", "Wracam do pracy normalnej") if st.get("map") else ("podniesieniu SOC programu Time of Use", "Przywracam programy")
            rt.log.add("guard", f"Wstrzymanie baterii nie działa na tym falowniku: po {what} bateria "
                                f"dalej oddaje {discharge_w:.0f} W (dom {float(load):.0f} W). {back} i wyłączam tryb na 7 dni.", "warn")
            return "falownik nie wstrzymuje baterii" if st.get("map") else "falownik nie respektuje SOC programu"
        st["verified"] = True
        rt.log.add("guard", f"Wstrzymanie baterii potwierdzone: bateria oddaje {max(0.0, discharge_w):.0f} W przy domu {float(load):.0f} W.", "info")
        return None

    async def _write(self, eid: str, value: float, why: str) -> bool:
        rt = self.rt
        try:
            async with rt._lock:  # noqa: SLF001
                await rt._call("number", eid, float(value))  # noqa: SLF001
            return True
        except Exception as err:  # noqa: BLE001
            rt.log.add("guard", f"Wstrzymanie baterii: zapis {eid}={value} nieudany ({why}): {err}", "error")
            return False

    async def _release(self, st: dict, why: str) -> None:
        """Przywraca SOC programów sprzed wstrzymania — tylko tym, które nadal mają wartość wpisaną przez nas."""
        rt = self.rt
        progs = st.get("progs") or {}
        pending = False
        for eid, d in list(progs.items()):
            try:
                orig, setv = float(d["orig"]), float(d["set"])
            except (KeyError, TypeError, ValueError):
                progs.pop(eid, None)
                continue
            cur = state_float(rt.hass, eid)
            if cur is None:
                pending = True                               # encja chwilowo niedostępna (np. start HA) — spróbujemy ponownie
                continue
            if abs(cur - setv) <= 0.5 and abs(cur - orig) > 0.5:
                if not await self._write(eid, orig, why):
                    pending = True
                    continue
            progs.pop(eid, None)                             # przywrócone, albo ktoś zmienił ręcznie — nie dotykamy
        if pending:
            st["failed"] = int(st.get("failed", 0)) + 1
            st["stale"] = True
            self._orig_map(st)
            await self._persist()
            return
        rt.log.add("guard", f"Wstrzymanie baterii zakończone ({why}): programy Time of Use przywrócone", "info")
        st.clear()
        self._orig_map(st)
        await self._persist()

    def _effective_plan(self, loc) -> tuple[dict | None, bool]:
        """Plan do wstrzymania: godziny z planu (gdy tryb włączony i plan świeży) plus godziny przed zatwierdzonym wyłączeniem
        prądu. Drugi element: True, gdy wstrzymania wymaga wyłączenie."""
        rt = self.rt
        plan = rt._plan  # noqa: SLF001
        watch = getattr(rt, "outage_watch", None)
        extra = watch.hold_hours(loc) if watch is not None else []
        if not extra:
            return plan, False
        base = dict(plan) if isinstance(plan, dict) else {}
        own = [str(h)[:19] for h in base.get("hold_hours") or []] \
            if switch_on(rt.hass, "battery_hold", False) and hold_now(plan, loc) else []
        base.update({"hold_hours": sorted(set(own) | set(extra)), "generated_at": loc.isoformat()})
        return base, True

    # --- falowniki innych marek (mapy)
    def _map_grid_ok(self, active: bool) -> tuple[bool, str]:
        """Jak _grid_ok, ale marka bez odczytu napięcia sieci jest pilnowana po mocy: dom bierze prąd, a z sieci nic nie płynie = zanik."""
        ok, why = self._grid_ok()
        if ok or "brak odczytu" not in why:
            self._dark = 0
            return ok, why
        data = self.rt.coordinator.data or {}
        grid, load, pv = data.get("grid_power"), data.get("load_power"), data.get("pv_power") or 0.0
        if not isinstance(grid, (int, float)) or not isinstance(load, (int, float)):
            return False, "brak odczytu mocy sieci"
        self._dark = self._dark + 1 if active and float(load) - float(pv) > 300.0 and abs(float(grid)) < 50.0 else 0
        return (False, "z sieci nic nie płynie") if self._dark >= 6 else (True, "")      # 6 × 5 s: odczyt mógł być jeszcze sprzed wstrzymania

    async def _map_set(self, eid: str, option: str | None, why: str) -> bool:
        rt = self.rt
        if option is None:
            return False
        try:
            async with rt._lock:  # noqa: SLF001
                await rt._call("select", eid, option)  # noqa: SLF001
            return True
        except Exception as err:  # noqa: BLE001
            rt.log.add("guard", f"Wstrzymanie baterii: falownik nie przyjął trybu „{option}” ({why}): {err}", "error")
            return False

    async def _map_end(self, st: dict, why: str) -> None:
        self.rt.log.add("guard", f"Wstrzymanie baterii zakończone ({why})", "info")
        st.clear()
        await self._persist()

    async def _tick_map(self, now, st: dict, eid: str, mode: str | None) -> None:
        rt, hass = self.rt, self.rt.hass
        ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
        loc = dt_util.as_local(now) if hasattr(now, "replace") else dt_util.now()
        hold, auto = brands.pick(hass, eid, "hold"), brands.pick(hass, eid, "auto")
        active = bool(st.get("active"))
        if mode is None or getattr(rt, "map_test", False):
            return                                           # falownik milczy albo trwa test sterowania
        test = rt.state.get("control_test")
        if isinstance(test, dict) and test.get("running"):   # restart EMS przerwał test: falownik mógł zostać z jego poleceniem
            if mode == auto or await self._map_set(eid, auto, "przerwany test"):
                rt.state["control_test"] = {**test, "running": False, "ok": False, "detail": "przerwany przez ponowne uruchomienie EMS; falownik wrócił do pracy normalnej"}
                await self._persist()
            return
        if hold is None:
            return
        if active and mode not in (hold, auto):
            await self._map_end(st, f"ważniejsze polecenie: {mode}")
            return
        plan, forced = self._effective_plan(loc)
        enabled = switch_on(hass, "battery_hold", False) or forced
        if not enabled and not active:
            return
        ok_grid, grid_why = self._map_grid_ok(active)
        soc, floor = rt.soc(), float((plan or {}).get("inverter_floor") or 0.0)
        blk = rt.state.get("battery_hold_blocked")
        data = rt.coordinator.data or {}
        surplus = float(data.get("pv_power") or 0.0) - float(data.get("load_power") or 0.0)
        idle = bool(brands.map_attr(hass, eid, "hold_idle"))
        self._pv_pause = idle and surplus > (MAP_PV_W / 3 if self._pv_pause else MAP_PV_W)
        why = None
        if not ok_grid:
            why = f"zabezpieczenie: {grid_why}"
        elif not enabled:
            why = "wyłączono tryb"
        elif rt.brand_test_mode():
            why = "tryb próbny falownika"
        elif not hold_now(plan, loc):
            why = "koniec godzin wstrzymania"
        elif soc is None or soc <= floor + (1.0 if active else MIN_SOC_ABOVE_FLOOR):
            why = "SOC przy progu falownika"
        elif self._pv_pause:
            why = "nadwyżka PV ładuje baterię"
        elif active and ts - float(st.get("since") or ts) > MAX_HOLD_S:
            why = "limit czasu"
        elif isinstance(blk, dict) and ts - float(blk.get("ts") or 0.0) < BLOCK_S:
            why = "falownik nie wstrzymuje baterii"
        if active and mode == hold and not why:
            if not forced or (switch_on(hass, "battery_hold", False) and hold_now(rt._plan, loc)):  # noqa: SLF001
                self._account(st, ts, now)
            else:
                st["acc_ts"] = ts
            why = self._verify(st, ts)
        if why:
            if not active:
                return
            if mode == hold:
                if "zabezpieczenie" not in why and ts - self._last_write < MIN_WRITE_GAP_S:
                    return
                self._last_write = ts
                if not await self._map_set(eid, auto, why):
                    return                                   # spróbujemy ponownie; stan zostaje zapamiętany
            await self._map_end(st, why)
            return
        if mode != auto or ts - self._last_write < MIN_WRITE_GAP_S:      # już wstrzymane albo falownik wykonuje ważniejsze polecenie
            return
        if active and int(st.get("rewrites", 0)) >= 3:       # coś wciąż przywraca pracę normalną: nie walczymy
            rt.state["battery_hold_blocked"] = {"ts": ts, "w": 0}
            await self._map_end(st, "falownik sam wraca do pracy normalnej")
            return
        if active:
            st["rewrites"] = int(st.get("rewrites", 0)) + 1
        else:
            st.clear()
            st.update({"active": True, "map": True, "since": ts, "verified": False, "rewrites": 0})
        st["acc_ts"] = ts
        self._last_write = ts
        await self._persist()
        if not await self._map_set(eid, hold, "wstrzymanie"):
            self._last_write = ts + MAP_RETRY_S
            st.clear()
            await self._persist()
            return
        rt.log.add("guard", f"Wstrzymanie baterii: dom z sieci, bateria czeka (SOC {float(soc):.0f}%)", "info")

    async def tick(self, now) -> None:
        rt = self.rt
        hass = rt.hass
        st = rt.state.setdefault("battery_hold", {})
        m = brands.map_mode(hass, rt.cfg)
        if m is not None:
            await self._tick_map(now, st, *m)
            return
        if st.get("map"):
            return                                           # po starcie encja falownika z mapy jeszcze się nie pojawiła
        ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
        loc = dt_util.as_local(now) if hasattr(now, "replace") else dt_util.now()
        active = bool(st.get("active"))
        plan, forced = self._effective_plan(loc)
        enabled = switch_on(hass, "battery_hold", False) or forced
        ok_grid, grid_why = self._grid_ok() if (enabled or active) else (True, "")
        info = read_programs(hass) if (enabled or active) else None
        progs = (info or {}).get("progs") or []
        if active:
            self._orig_map(st)
            why = None
            act = None
            if progs:
                m = loc.hour * 60 + loc.minute
                cur = [p for p in progs if p["start"] <= m]
                act = cur[-1] if cur else progs[-1]
            if st.get("stale"):
                why = "restart integracji"
            elif not ok_grid:
                why = f"zabezpieczenie: {grid_why}"
            elif not enabled:
                why = "wyłączono tryb"
            elif ts - float(st.get("since") or ts) > MAX_HOLD_S:
                why = "limit czasu"
            elif info is None or not info["tou_on"] or act is None:
                why = "Time of Use wyłączone lub niedostępne"
            elif str(act["charging"]).strip().lower() not in NO_CHARGE:
                why = "aktywny program ładuje z sieci"
            elif not hold_now(plan, loc):
                why = "koniec godzin wstrzymania"
            else:
                d = (st.get("progs") or {}).get(act["soc_eid"])
                soc = rt.soc()
                orig = float(d["orig"]) if isinstance(d, dict) and "orig" in d else float(act["soc"])
                fl = max(orig, float((plan or {}).get("inverter_floor") or 0.0))
                if soc is None or soc <= fl + 1.0:
                    why = "SOC przy progu falownika"
                elif isinstance(d, dict):
                    setv = float(d.get("set", 0.0))
                    if abs(float(act["soc"]) - setv) > 0.5:
                        if abs(float(act["soc"]) - float(d["orig"])) <= 0.5 and int(st.get("rewrites", 0)) < 3:
                            st["rewrites"] = int(st.get("rewrites", 0)) + 1      # wartość „wróciła” (np. odświeżenie) — wpisujemy ponownie
                            await self._write(act["soc_eid"], setv, "ponowny zapis")
                        else:
                            why = "SOC programu zmieniony poza integracją"
            if not why:
                if not forced or (switch_on(hass, "battery_hold", False) and hold_now(rt._plan, loc)):  # noqa: SLF001
                    self._account(st, ts, now)
                else:
                    st["acc_ts"] = ts                        # czekanie na wyłączenie to nie oszczędność — nie liczymy
                why = self._verify(st, ts)
            if not why and ts - self._last_write >= MIN_WRITE_GAP_S:
                arm = arm_plan(progs, loc, plan)
                if arm:
                    missing = [p for p in arm[1] if p["soc_eid"] not in (st.get("progs") or {})]
                    if missing:
                        self._last_write = ts
                        await self._arm(st, missing, int(st.get("level") or 0), ts)
            if why:
                if "zabezpieczenie" in why:
                    self._last_write = 0.0
                await self._release(st, why)
            return
        if not enabled or not info or rt.brand() != brands.DEYE or not info["tou_on"]:
            return
        if not ok_grid:
            return
        blk = rt.state.get("battery_hold_blocked")
        if isinstance(blk, dict) and ts - float(blk.get("ts") or 0.0) < BLOCK_S:
            return                                           # falownik nie respektował programu — nie próbujemy ponownie
        if ts - self._last_write < MIN_WRITE_GAP_S:
            return
        arm = arm_plan(progs, loc, plan)
        if not arm:
            return
        act, to_arm, _run = arm
        if str(act["charging"]).strip().lower() not in NO_CHARGE:
            return
        soc = rt.soc()
        fl = max(float(act["soc"]), float((plan or {}).get("inverter_floor") or 0.0))
        if soc is None or soc <= fl + MIN_SOC_ABOVE_FLOOR:
            return
        level = int(float(soc))                              # SOC programu = bieżący SOC (zaokrąglony w dół): nic do rozładowania
        if level > float(act["max"]) or level < float(act["min"]) or level <= float(act["soc"]):
            return
        self._last_write = ts
        st.update({"active": True, "level": level, "since": ts, "acc_ts": ts, "progs": {}, "verified": False, "rewrites": 0})
        if not await self._arm(st, to_arm, level, ts, first=True):
            return
        rt.log.add("guard", f"Wstrzymanie baterii: SOC programu {int(act['n'])} {act['soc']:.0f}% → {level}% (dom z sieci; SOC {soc:.0f}%)", "info")

    async def _arm(self, st: dict, targets: list[dict], level: int, ts: float, first: bool = False) -> bool:
        """Zapisuje oryginały (na dysk!) i dopiero potem podnosi SOC programów do `level`. Gdy się nie uda — cofa."""
        progs = st.setdefault("progs", {})
        for p in targets:
            if level > float(p["max"]) or level < float(p["min"]) or level <= float(p["soc"]):
                continue
            progs[p["soc_eid"]] = {"orig": float(p["soc"]), "set": float(level)}
        if not progs:
            st.clear()
            return False
        self._orig_map(st)
        await self._persist()                                # najpierw snapshot na dysk, potem zapis do falownika
        for idx, p in enumerate(targets):
            if p["soc_eid"] not in progs:
                continue
            cur = state_float(self.rt.hass, p["soc_eid"])
            if cur is not None and abs(cur - level) < 0.01:
                continue
            if not await self._write(p["soc_eid"], float(level), "wstrzymanie"):
                if first and idx == 0:
                    await self._release(st, "błąd zapisu")   # aktywny program się nie podniósł — cofamy wszystko
                    return False
                progs.pop(p["soc_eid"], None)                # nieuzbrojony program dalszej godziny — wstrzymanie skróci się samo
        self._orig_map(st)
        await self._persist()
        return True

    async def restore_on_start(self) -> None:
        """Po restarcie HA / ładowaniu integracji: jeśli stan mówi, że wstrzymywaliśmy — przywracamy programy."""
        st = self.rt.state.get("battery_hold") or {}
        if st.get("map"):
            m = brands.map_mode(self.rt.hass, self.rt.cfg)
            if m and m[1] is not None and m[1] == brands.pick(self.rt.hass, m[0], "hold"):
                if await self._map_set(m[0], brands.pick(self.rt.hass, m[0], "auto"), "restart integracji"):
                    await self._map_end(st, "restart integracji")
            return                                           # bez odczytu zostaje w stanie: dokończy tick
        if st.get("active") or st.get("progs"):
            st["stale"] = True
            self._orig_map(st)
            await self._release(st, "restart integracji")


def hold_report(rt) -> dict:
    """Stan wstrzymania baterii do raportu diagnostycznego: co po kolei sprawdza sterownik i na czym się zatrzymuje (powód)."""
    hass = rt.hass
    now = dt_util.now()
    out: dict[str, Any] = {"przełącznik": "włączony" if switch_on(hass, "battery_hold", False) else "wyłączony"}
    st = rt.state.get("battery_hold") or {}
    out["aktywne_teraz"] = bool(st.get("active"))
    m = brands.map_mode(hass, rt.cfg)
    if m is not None:
        blk, plan = rt.state.get("battery_hold_blocked"), getattr(rt, "_plan", None) or {}
        hrs = plan.get("hold_hours") or []
        can = brands.can_hold(hass, rt.cfg)
        out.update({"sposób": "tryb „No Discharge” falownika", "tryb_falownika": m[1], "dostępne": can,
                    "plan_godziny_wstrzymania": {"liczba": len(hrs), "pierwsze": [str(h)[5:16] for h in hrs[:6]], "teraz": hold_now(plan, now)}})
        if isinstance(blk, dict) and now.timestamp() - float(blk.get("ts") or 0.0) < BLOCK_S:
            out["zablokowane_po_nieudanej_weryfikacji"] = blk
        out["powód"] = ("falownik nie ma trybu wstrzymania" if not can else "tryb próbny falownika jest włączony" if rt.brand_test_mode()
                        else "teraz plan nie wstrzymuje baterii" if not hold_now(plan, now) else None)
        return out
    why = None
    try:
        info = read_programs(hass)
    except Exception:  # noqa: BLE001
        info = None
    if info is None:
        miss = []
        try:
            from .inverter_floor import _eid, _prefix  # noqa: PLC0415
            pre = _prefix(hass)
            if hass.states.get(_eid("select", pre, "time_of_use")) is None:
                miss.append(_eid("select", pre, "time_of_use"))
            for n in range(1, 7):
                for dom, tail in (("time", f"program_{n}_time"), ("number", f"program_{n}_soc"), ("select", f"program_{n}_charging")):
                    e = _eid(dom, pre, tail)
                    stt = hass.states.get(e)
                    if stt is None or str(stt.state) in ("unknown", "unavailable", ""):
                        miss.append(e)
        except Exception:  # noqa: BLE001
            pass
        out["programy_Time_of_Use"] = {"dostępne": False, "brakuje_lub_niedostępne": miss[:12]}
        why = "brak kompletu encji programów Time of Use (patrz lista)"
    else:
        m = now.hour * 60 + now.minute
        progs = info["progs"]
        cur = [p for p in progs if p["start"] <= m]
        act = cur[-1] if cur else progs[-1]
        out["programy_Time_of_Use"] = {"dostępne": True, "tou_włączone": info["tou_on"],
                                       "programy": [{"n": p["n"], "start_min": p["start"], "soc": p["soc"], "ładowanie": p["charging"]} for p in progs],
                                       "aktywny_program": act["n"], "aktywny_ładowanie": act["charging"]}
        if not info["tou_on"]:
            why = "Time of Use w falowniku jest wyłączone"
        elif str(act["charging"]).strip().lower() not in NO_CHARGE:
            why = f"aktywny program {act['n']} ma ładowanie „{act['charging']}” (wstrzymanie działa tylko przy „Disabled”)"
    try:
        ok, gw = BatteryHold(rt)._grid_ok()
    except Exception:  # noqa: BLE001
        ok, gw = False, "błąd odczytu"
    out["napięcie_sieci_ok"] = ok if ok else gw
    if not ok and not why:
        why = f"zabezpieczenie sieci: {gw}"
    blk = rt.state.get("battery_hold_blocked")
    if isinstance(blk, dict) and (now.timestamp() - float(blk.get("ts") or 0.0)) < BLOCK_S:
        out["zablokowane_po_nieudanej_weryfikacji"] = blk
        why = why or "tryb zablokowany na 7 dni (falownik nie respektował SOC programu)"
    plan = getattr(rt, "_plan", None) or {}
    hrs = plan.get("hold_hours") or []
    out["plan_godziny_wstrzymania"] = {"liczba": len(hrs), "pierwsze": [str(h)[5:16] for h in hrs[:6]], "teraz": hold_now(plan, now)}
    out["soc"] = rt.soc()
    out["próg_falownika"] = plan.get("inverter_floor")
    if not why and not hrs:
        why = "plan nie wyznaczył godzin wstrzymania (zysk poniżej progu, SOC przy progu albo ceny płaskie w całym horyzoncie)"
    elif not why and not out["aktywne_teraz"] and not hold_now(plan, now):
        why = "teraz nie jest godzina wstrzymania"
    out["powód_braku_wstrzymania"] = why or "—"
    return out
