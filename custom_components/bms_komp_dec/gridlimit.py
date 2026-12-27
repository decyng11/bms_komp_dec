"""Ochrona przyłącza: ograniczanie mocy ładowania baterii z sieci.

Dwa ustawienia (liczby w zakładce EMS, 0 = wyłączone, każdy ustawia własne wartości — limity przyłączy są różne):
- „Moc ładowania z sieci” (kW): stały sufit; EMS wpisuje do falownika odpowiedni prąd (A = kW / napięcie baterii),
  a plan liczy okna ładowania z tą mocą (niższa moc = dłuższe okno);
- „Limit poboru z sieci” (kW): gdy pobór (dom + ładowanie) przekracza limit, EMS na bieżąco zmniejsza prąd ładowania
  z sieci, a gdy jest zapas — przywraca go do sufitu (albo do wartości, którą użytkownik miał przed redukcją).

Reaguje co ok. 10 s (falownik i licznik odświeżają się wolniej), więc krótki szczyt może się jeszcze zdarzyć.
Na Deye zmienia prąd (encja „Battery Grid Charging Current”), na falownikach z map moc polecenia („EMS Power Limit”) w trakcie ładowania z sieci."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import brands
from . import inverter_ctl as ictl
from .const import CONF_BATTERY_CAPACITY_KWH, CONF_BATTERY_VOLTAGE, DEFAULT_BATTERY_CAPACITY_KWH
from .helpers import number_value, own_entity_ids, state_float

_LOGGER = logging.getLogger(__name__)

MIN_A = 5.0               # nie schodzimy poniżej — ładowanie nie ma być „zamrożone” przez chwilowy szczyt
MIN_WRITE_GAP_S = 20.0    # najczęściej co tyle sekund jedna zmiana
HEADROOM_KW = 0.5         # zapas pod limitem przy przywracaniu prądu
OVER_MARGIN_KW = 0.3      # redukcja z naddatkiem, by nie trzeba było poprawiać co chwilę
CHARGING_W = 200.0        # poniżej tej mocy ładowania redukcja prądu nic nie da
NOTE_GAP_S = 3600.0
CEIL_BAND_A = 2.0         # martwa strefa wokół sufitu: sufit w A = kW / napięcie baterii, a napięcie „pływa” o ułamki wolta,
CEIL_BAND_FRAC = 0.025    # więc bez niej prąd skakał 153 ↔ 154 A co kilkanaście minut (większa z wartości: 2 A albo 2,5% sufitu)


def grid_charge_current_eid(hass, cfg: dict[str, Any]) -> str | None:
    """Encja „Battery Grid Charging Current” (number) falownika Deye — po prefiksie encji trybu pracy albo po końcówce."""
    return inverter_number_eid(hass, cfg, ("battery_grid_charging_current", "grid_charging_current", "grid_charge_current"))


def grid_charge_start_soc_eid(hass, cfg: dict[str, Any]) -> str | None:
    """Encja „Battery Grid Charging Start” (SOC, poniżej którego falownik zaczyna ładować z sieci)."""
    return inverter_number_eid(hass, cfg, ("battery_grid_charging_start", "grid_charging_start", "grid_charge_start_soc"))


def inverter_number_eid(hass, cfg: dict[str, Any], tails: tuple[str, ...]) -> str | None:
    prefix = ictl.prefix_of(ictl.resolve(hass, cfg, "work_mode"))
    for t in tails:
        eid = f"number.{prefix}_{t}"
        if hass.states.get(eid) is not None:
            return eid
    try:
        for eid in own_entity_ids(hass, "number"):
            obj = eid.split(".", 1)[1]
            if any(obj == t or obj.endswith("_" + t) for t in tails):
                return eid
    except Exception:  # noqa: BLE001
        pass
    return None


FIT_MARGIN = 1.10          # zapas na straty i chwilowe odchylenia: lepiej skończyć odrobinę przed końcem okna niż po nim
FIT_LAST_MIN = 10.0        # w ostatnich minutach okna nie zwalniamy — pełny sufit
FIT_STEP_A = 5.0           # prąd dopasowania zaokrąglamy do pełnych 5 A (≈0,25 kW), by drobne zmiany nie powodowały zapisów
FIT_HOLD_S = 900.0         # dopasowany prąd zmieniamy najwyżej co 15 min (poza końcem okna i osiągnięciem celu)


def fit_amps(curve: dict | None, now: datetime, soc: float | None, cap_kwh: float, v: float,
             ceil_a: float, min_a: float = MIN_A) -> tuple[float, dict] | None:
    """Prąd ładowania z sieci dopasowany do celu i czasu do końca bieżącego okna planu.

    Zwraca (A, szczegóły) albo None, gdy teraz nie trwa okno ładowania z sieci w planie. Prąd = energia do celu / pozostały czas
    (po stronie baterii, więc bez sprawności) × zapas, w granicach [min_a, ceil_a] — ceil_a to maksimum ustawione przez użytkownika."""
    if not isinstance(curve, dict) or soc is None or not v or v < 10.0 or ceil_a <= 0:
        return None
    grid = curve.get("grid") or []
    try:
        t0 = datetime.fromisoformat(str(curve.get("start")))
    except (TypeError, ValueError):
        return None
    n0, t = t0.replace(tzinfo=None, minute=0, second=0, microsecond=0), now.replace(tzinfo=None)
    idx = int((t.replace(minute=0, second=0, microsecond=0) - n0).total_seconds() // 3600)
    if idx < 0 or idx >= len(grid) or not grid[idx]:
        return None
    e = idx + 1
    while e < len(grid) and grid[e]:
        e += 1
    tg = (curve.get("target") or [None] * len(grid))
    target = tg[e - 1] if e - 1 < len(tg) else None
    if not isinstance(target, (int, float)) or target <= 0:
        socs = curve.get("soc") or []
        target = socs[e - 1] if e - 1 < len(socs) and isinstance(socs[e - 1], (int, float)) else None
    if target is None:
        return None
    end = n0 + timedelta(hours=e)
    rem_h = (end - t).total_seconds() / 3600.0
    info = {"target": float(target), "end_h": end.hour, "rem_min": max(0.0, rem_h * 60.0)}
    if rem_h * 60.0 <= FIT_LAST_MIN:
        return ceil_a, {**info, "why": "koniec okna"}
    need_kwh = max(0.0, float(target) - float(soc)) / 100.0 * cap_kwh
    if need_kwh <= 0.02:
        return min_a, {**info, "why": "cel osiągnięty"}
    amps = need_kwh / rem_h * 1000.0 / v * FIT_MARGIN
    return max(min_a, min(ceil_a, amps)), {**info, "why": "do celu", "need_kwh": need_kwh}


def plan_decision(cur: float, ceiling: float | None, base: float, p_w: float | None, charging_w: float,
                  limit_kw: float, v: float) -> tuple[float, str]:
    """Czysta decyzja: (docelowy prąd w A, powód: 'ceiling'|'reduce'|'restore'|'hold'|'cannot')."""
    ceil_a = ceiling if ceiling else base
    band = max(CEIL_BAND_A, CEIL_BAND_FRAC * ceil_a)
    if limit_kw <= 0 or p_w is None:
        return (ceil_a, "ceiling") if abs(cur - ceil_a) >= band else (cur, "hold")
    over_w = p_w - limit_kw * 1000.0
    if over_w > 0:
        if charging_w < CHARGING_W:
            return cur, "cannot"                      # to dom przekracza limit — ładowanie nie jest przyczyną
        want = max(MIN_A, cur - (over_w + OVER_MARGIN_KW * 1000.0) / v)
        want = min(want, ceil_a)
        return (want, "reduce") if cur - want >= 1.0 else (cur, "cannot" if cur <= MIN_A + 0.5 else "hold")
    if -over_w > (HEADROOM_KW + 0.5) * 1000.0 and cur < ceil_a - band:
        want = min(ceil_a, cur + (-over_w - HEADROOM_KW * 1000.0) / v)
        return (want, "restore") if want - cur >= 1.0 else (cur, "hold")
    if cur > ceil_a + band:
        return ceil_a, "ceiling"
    return cur, "hold"


class GridLimiter:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._last_write = 0.0
        self._last_note = 0.0

    async def _restore_base(self, gl: dict, ts: float) -> bool:
        """True, gdy nie ma już czego pilnować. False: falownik milczy albo zapis się nie udał — spróbujemy ponownie."""
        rt = self.rt
        eid = grid_charge_current_eid(rt.hass, rt.cfg)
        if not eid:
            return True
        cur = state_float(rt.hass, eid)
        if cur is None:
            return False                             # falownik milczy — pamiętamy prąd sprzed redukcji
        base = float(gl["base"])
        if abs(cur - float(gl["auto"])) > 1.0 or abs(cur - base) < 1.0:
            return True                              # już przywrócone albo ktoś zmienił ręcznie — nie nadpisujemy
        if ts - self._last_write < MIN_WRITE_GAP_S:
            return False
        self._last_write = ts
        try:
            async with rt._lock:  # noqa: SLF001
                await rt._call("number", eid, base)  # noqa: SLF001
            rt.log.add("guard", f"Ochrona przyłącza wyłączona: przywrócono prąd ładowania z sieci {base:.0f} A", "info")
            return True
        except Exception as err:  # noqa: BLE001
            rt.log.add("guard", f"Ochrona przyłącza: nie udało się przywrócić {eid}: {err}", "error")
        return False

    async def _tick_map(self, now, limit_kw: float, gl: dict[str, Any]) -> None:
        """Falownik z mapy: ta sama decyzja co dla Deye, tylko w jednostkach po 100 W zamiast w amperach (umowne 100 V)."""
        rt, hass = self.rt, self.rt.hass
        m = brands.map_mode(hass, rt.cfg)
        eid = brands.role_eid(hass, rt.cfg, brands.MAPPED, "power")
        cur = state_float(hass, eid) if eid else None
        if not m or m[1] != brands.pick(hass, m[0], "import_ac") or cur is None or getattr(rt, "map_test", False):
            gl.pop("map_w", None)
            return
        cap_w = brands.charge_power_w(hass, rt.optimizer.config)
        data = rt.coordinator.data or {}
        bp, p = data.get("battery_power"), rt.grid_power()
        charging_w = float(bp) * int(rt.battery_sign()["sign"]) if isinstance(bp, (int, float)) else 0.0
        want, why = plan_decision(cur / 100.0, cap_w / 100.0, cap_w / 100.0, p, charging_w, limit_kw, 100.0)
        want_w = round(want) * 100.0
        ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
        if why == "cannot":
            if ts - self._last_note >= NOTE_GAP_S:
                self._last_note = ts
                await rt.monitor.notifier.send(
                    "grid_limit", "⚡ EMS: pobór z sieci przekracza limit przyłącza",
                    f"Pobór {(p or 0.0) / 1000.0:.1f} kW przy limicie {limit_kw:.1f} kW. Ładowanie jest już ograniczone do minimum, nadwyżkę powoduje zużycie domu.",
                    key="grid_limit", level="warn")
            return
        if why == "hold" or abs(want_w - cur) < 100.0 or ts - self._last_write < MIN_WRITE_GAP_S:
            return
        self._last_write = ts
        gl["map_w"] = want_w
        try:
            async with rt._lock:  # noqa: SLF001
                await rt._call("number", eid, want_w)  # noqa: SLF001
        except Exception as err:  # noqa: BLE001
            gl.pop("map_w", None)
            rt.log.add("guard", f"Ochrona przyłącza: nie udało się ustawić mocy ładowania {want_w:.0f} W: {err}", "error")
            return
        txt = {"reduce": f"pobór {(p or 0.0) / 1000.0:.1f} kW przekracza limit {limit_kw:.1f} kW", "restore": "jest zapas pod limitem"}.get(why, "ustawiona moc ładowania")
        rt.log.add("guard", f"Ochrona przyłącza: moc ładowania z sieci {cur / 1000.0:.1f} → {want_w / 1000.0:.1f} kW ({txt})", "warn" if why == "reduce" else "info")

    async def tick(self, now) -> None:
        rt = self.rt
        hass = rt.hass
        limit_kw = number_value(hass, "grid_import_limit_kw", 0.0)
        cap_kw = number_value(hass, "grid_charge_power_kw", 0.0)
        gl = rt.state.setdefault("grid_limit", {})
        if limit_kw <= 0 and cap_kw <= 0:
            if gl.get("auto") is not None and gl.get("base") and rt.brand() == brands.DEYE:
                # wyłączono ochronę po redukcji — oddajemy prąd sprzed redukcji (bez łączności pamiętamy go dalej)
                ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
                if not await self._restore_base(gl, ts):
                    return
            if gl:
                gl.clear()
            return
        if rt.brand() == brands.MAPPED:
            await self._tick_map(now, limit_kw, gl)
            return
        if rt.brand() != brands.DEYE:
            return
        eid = grid_charge_current_eid(hass, rt.cfg)
        cur = state_float(hass, eid) if eid else None
        v = rt.coordinator.get_float_opt(CONF_BATTERY_VOLTAGE)
        if cur is None or not v or v < 10.0:
            if not gl.get("missing_logged"):
                gl["missing_logged"] = True
                rt.log.add("guard", "Ochrona przyłącza: brak encji „Battery Grid Charging Current” albo napięcia baterii — "
                                    "nie mogę ograniczyć mocy ładowania z sieci.", "warn")
            return
        gl.pop("missing_logged", None)
        # wartość użytkownika (ręcznie ustawiona) pamiętamy jako punkt odniesienia do przywracania
        auto = gl.get("auto")
        if auto is None or abs(cur - float(auto)) > 1.0:
            gl["base"] = cur
            gl["auto"] = None
        base = float(gl.get("base") or cur)
        amax = (hass.states.get(eid).attributes or {}).get("max")
        ceiling = cap_kw * 1000.0 / v if cap_kw > 0 else None
        try:
            if amax is not None:
                ceiling = min(ceiling, float(amax)) if ceiling else None
        except (TypeError, ValueError):
            pass
        fit = None
        if ceiling:
            try:
                capk = float(rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
                fit = fit_amps((rt._plan or {}).get("curve"), now if hasattr(now, "replace") else dt_util.now(), rt.soc(), capk, v, ceiling)  # noqa: SLF001
            except Exception:  # noqa: BLE001
                fit = None
        ts = now.timestamp() if hasattr(now, "timestamp") else dt_util.now().timestamp()
        if fit:
            top = float(ceiling)
            new_fit = float(min(top, max(MIN_A, round(fit[0] / FIT_STEP_A) * FIT_STEP_A)))
            prev_fit = gl.get("fit_a")
            urgent_fit = fit[1].get("why") in ("koniec okna", "cel osiągnięty")
            if prev_fit is not None and not urgent_fit and new_fit != prev_fit and ts - float(gl.get("fit_ts") or 0.0) < FIT_HOLD_S:
                new_fit = min(top, float(prev_fit))          # trzymamy poprzednią wartość — zmiana dopiero po FIT_HOLD_S
            elif new_fit != prev_fit:
                gl["fit_a"], gl["fit_ts"] = new_fit, ts
            ceiling = new_fit
            gl["fit"] = {k: (round(x, 1) if isinstance(x, float) else x) for k, x in fit[1].items()}
        else:
            gl.pop("fit", None); gl.pop("fit_a", None); gl.pop("fit_ts", None)
        p = rt.grid_power()
        data = rt.coordinator.data or {}
        bp = data.get("battery_power")
        try:
            charging_w = float(bp) * int(rt.battery_sign()["sign"]) if bp is not None else 0.0
        except (TypeError, ValueError):
            charging_w = 0.0
        want, why = plan_decision(cur, ceiling, base, p, charging_w, limit_kw, v)
        want = float(int(round(want)))
        if why == "cannot":
            if p is not None and ts - self._last_note >= NOTE_GAP_S:
                self._last_note = ts
                await rt.monitor.notifier.send(
                    "grid_limit", "⚡ EMS: pobór z sieci przekracza limit przyłącza",
                    f"Pobór {p / 1000.0:.1f} kW przy limicie {limit_kw:.1f} kW. Ładowanie z sieci jest już "
                    f"{'ograniczone do minimum' if cur <= MIN_A + 0.5 else 'wyłączone z przyczyny po stronie domu'} "
                    f"— nadwyżkę powoduje zużycie domu.", key="grid_limit", level="warn")
            return
        if abs(want - cur) < 1.0 or ts - self._last_write < MIN_WRITE_GAP_S:
            return
        self._last_write = ts
        try:
            async with rt._lock:  # noqa: SLF001
                await rt._call("number", eid, want)  # noqa: SLF001
        except Exception as err:  # noqa: BLE001
            rt.log.add("guard", f"Ochrona przyłącza: nie udało się ustawić {eid}={want:.0f} A: {err}", "error")
            return
        gl["auto"] = want
        rt._save_state()  # noqa: SLF001
        txt = {"reduce": f"pobór {0 if p is None else p / 1000.0:.1f} kW przekracza limit {limit_kw:.1f} kW",
               "restore": "jest zapas pod limitem", "ceiling": (f"dopasowanie do celu {fit[1]['target']:.0f}% o {fit[1]['end_h']:02d}:00 ({fit[1]['why']}), maks. {cap_kw:.1f} kW" if fit
                               else f"sufit mocy ładowania {cap_kw:.1f} kW")}.get(why, why)
        rt.log.add("guard", f"Ochrona przyłącza: prąd ładowania z sieci {cur:.0f} → {want:.0f} A ({txt})",
                   "warn" if why == "reduce" else "info")
