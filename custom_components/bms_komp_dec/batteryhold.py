"""Wstrzymanie baterii (tryb „standby”) w godzinach, w których szkoda ją zużywać.

Falownik sam rozładowuje baterię, gdy dom bierze prąd. Gdy energia z baterii jest wtedy warta mniej niż za chwilę
(np. noc po 0,68 zł/kWh, a od 6:00 szczyt po 1,29 zł/kWh), plan zostawia ją na później, a dom jedzie z sieci.

Część 1 (czysta, bez HA): `plan_hold` wybiera godziny wstrzymania symulacją kosztu całego horyzontu — działa przy każdej taryfie
(stałej, strefowej, dynamicznej), bo patrzy tylko na ceny zakupu godzina po godzinie.

Część 2: `BatteryHold` — sterownik. Zapisuje do falownika „Battery Max Discharging Current” = 0 A na czas wstrzymania
i przywraca poprzednią wartość po nim. Bezpieczniki (zanik sieci!):
- bez odczytu napięcia sieci tryb się nie włącza;
- napięcie sieci poniżej progu (albo brak odczytu) → natychmiastowe przywrócenie prądu, sprawdzane co kilka sekund;
- poprzednia wartość jest zapamiętana w stanie (przetrwa restart HA); po restarcie i przy wyłączeniu integracji przywracamy ją;
- wyłączenie przełącznika, brak planu, SOC przy progu falownika, okno sprzedaży z baterii → przywrócenie."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable

from homeassistant.util import dt as dt_util

from . import brands
from .const import CONF_GRID_VOLTAGE_L1
from .gridlimit import inverter_number_eid
from .helpers import state_float, switch_on

_LOGGER = logging.getLogger(__name__)

MIN_GAIN_PLN = 0.04          # tyle co najmniej musi zyskać plan na jednej godzinie wstrzymania, by się opłacało (histereza)
MIN_SOC_ABOVE_FLOOR = 3.0    # przy SOC tuż nad progiem falownika nie ma czego wstrzymywać
MIN_WRITE_GAP_S = 20.0
MAX_HOLD_S = 14 * 3600       # awaryjnie: wstrzymanie nigdy nie trwa dłużej (zabezpieczenie przed zawieszonym stanem)
OUTAGE_V = 100.0             # domyślny próg zaniku sieci (jak w powiadomieniu „zanik sieci”)
TAILS = ("battery_max_discharging_current", "max_discharging_current", "battery_max_discharge_current", "max_discharge_current")


def discharge_current_eid(hass, cfg: dict[str, Any]) -> str | None:
    return inverter_number_eid(hass, cfg, TAILS)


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
    return sorted(chosen)


# ------------------------------------------------------------------ oszczędności
STATS_DAYS = 62              # tyle dni licznika oszczędności trzymamy w stanie
MAX_ACC_GAP_S = 60.0         # dłuższa przerwa między tickami (restart, zawieszenie) nie jest doliczana
VERIFY_AFTER_S = 60.0        # tyle po wpisaniu 0 A sprawdzamy, czy bateria faktycznie przestała oddawać energię
VERIFY_MIN_LOAD_W = 400.0    # przy mniejszym poborze domu nie da się ocenić (bateria i tak oddaje mało)
VERIFY_MAX_DISCHARGE_W = 150.0   # bateria oddaje więcej niż tyle mimo 0 A → falownik ignoruje limit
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


class BatteryHold:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._last_write = 0.0

    # --- odczyty
    def _eid(self) -> str | None:
        return discharge_current_eid(self.rt.hass, self.rt.cfg)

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

    async def _persist(self) -> None:
        """Natychmiastowy zapis stanu (poprzednia wartość prądu!) — zwykły zapis z opóźnieniem mógłby zginąć przy awarii zasilania
        i po restarcie nikt by nie wiedział, że prąd rozładowania trzeba przywrócić."""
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
        """Po VERIFY_AFTER_S od wpisania 0 A sprawdza moc baterii. Zwraca powód zwolnienia, gdy falownik ignoruje limit
        (część firmware'ów w niektórych trybach pracy nie respektuje „Max discharging current”)."""
        if st.get("verified") or ts - float(st.get("since") or ts) < VERIFY_AFTER_S:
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
            rt.log.add("guard", f"Wstrzymanie baterii nie działa na tym falowniku: po wpisaniu 0 A bateria dalej oddaje {discharge_w:.0f} W "
                                f"(dom {float(load):.0f} W). Przywracam prąd i wyłączam tryb na 7 dni.", "warn")
            return "falownik ignoruje limit prądu"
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

    async def _release(self, st: dict, why: str, *, force: bool = False) -> None:
        """Przywraca prąd rozładowania sprzed wstrzymania (jeśli to my go zerowaliśmy)."""
        rt = self.rt
        eid = st.get("eid") or self._eid()
        if not eid:
            st.clear()
            await self._persist()
            return
        cur = state_float(rt.hass, eid)
        prev = st.get("prev")
        if prev is None:
            prev = (rt.hass.states.get(eid).attributes or {}).get("max") if rt.hass.states.get(eid) else None
        if cur is not None and cur > 0.5 and not force:
            st.clear()                                   # ktoś już zmienił wartość ręcznie — nie dotykamy
            await self._persist()
            return
        if prev is None:
            st.clear()
            await self._persist()
            return
        if await self._write(eid, float(prev), why):
            rt.log.add("guard", f"Wstrzymanie baterii zakończone ({why}): prąd rozładowania przywrócony do {float(prev):.0f} A", "info")
            st.clear()
            await self._persist()
        else:
            st["failed"] = int(st.get("failed", 0)) + 1

    async def tick(self, now) -> None:
        rt = self.rt
        hass = rt.hass
        st = rt.state.setdefault("battery_hold", {})
        ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
        active = bool(st.get("active"))
        enabled = switch_on(hass, "battery_hold", False)
        eid = self._eid()
        ok_grid, grid_why = self._grid_ok() if (enabled or active) else (True, "")
        # --- warunki, przy których trzeba natychmiast puścić baterię
        if active:
            why = None
            if not ok_grid:
                why = f"zabezpieczenie: {grid_why}"
            elif not enabled:
                why = "wyłączono tryb"
            elif ts - float(st.get("since") or ts) > MAX_HOLD_S:
                why = "limit czasu"
            elif not hold_now(rt._plan, dt_util.as_local(now) if hasattr(now, "replace") else dt_util.now()):  # noqa: SLF001
                why = "koniec godzin wstrzymania"
            else:
                soc = rt.soc()
                fl = float((rt._plan or {}).get("inverter_floor") or 0.0)  # noqa: SLF001
                if soc is None or soc <= fl + 1.0:
                    why = "SOC przy progu falownika"
            if not why:
                self._account(st, ts, now)
                why = self._verify(st, ts)
            if why:
                if "zabezpieczenie" in why:
                    self._last_write = 0.0                   # bez opóźnienia przy zaniku sieci
                await self._release(st, why, force=True)
            return
        if not enabled or eid is None or rt.brand() != brands.DEYE:
            return
        if not ok_grid:
            return
        blk = rt.state.get("battery_hold_blocked")
        if isinstance(blk, dict) and ts - float(blk.get("ts") or 0.0) < BLOCK_S:
            return                                           # falownik ignorował limit — nie próbujemy ponownie
        if ts - self._last_write < MIN_WRITE_GAP_S:
            return
        if not hold_now(rt._plan, dt_util.as_local(now) if hasattr(now, "replace") else dt_util.now()):  # noqa: SLF001
            return
        soc = rt.soc()
        fl = float((rt._plan or {}).get("inverter_floor") or 0.0)  # noqa: SLF001
        if soc is None or soc <= fl + MIN_SOC_ABOVE_FLOOR:
            return
        stt = hass.states.get(eid)
        cur = state_float(hass, eid)
        mn = (stt.attributes or {}).get("min") if stt is not None else None
        try:
            if cur is None or (mn is not None and float(mn) > 0.0):
                return                                       # encja nie przyjmie 0 A — nie zgadujemy
        except (TypeError, ValueError):
            return
        if cur < 0.5:
            return                                           # już 0 (np. ręcznie) — nie zapamiętujemy zera jako „poprzedniej”
        self._last_write = ts
        if await self._write(eid, 0.0, "wstrzymanie"):
            st.update({"active": True, "prev": float(cur), "eid": eid, "since": ts, "acc_ts": ts})
            await self._persist()
            rt.log.add("guard", f"Wstrzymanie baterii: prąd rozładowania {cur:.0f} → 0 A (dom z sieci; SOC {soc:.0f}%)", "info")

    async def restore_on_start(self) -> None:
        """Po restarcie HA / ładowaniu integracji: jeśli stan mówi, że wstrzymywaliśmy, a warunki już nie są spełnione — puszczamy."""
        st = self.rt.state.get("battery_hold") or {}
        if st.get("active"):
            await self._release(st, "restart integracji", force=True)
