"""Ile mocy bateria naprawdę przyjmuje przy ładowaniu z sieci (np. BMS ogranicza prąd zimą albo falownik ma niższy limit).

Uczymy się z całych sesji ładowania z sieci: mediana przyjętej mocy względem mocy, o którą falownik był proszony (ustawienia i bieżący
prąd ładowania). Sesje, w których bateria przyjęła prawie tyle, ile dostała polecenia, nie mówią nic o ograniczeniu — zapisujemy je
tylko wtedy, gdy pokazują, że bateria przyjmuje wyraźnie więcej niż wyuczona wartość. Planer liczy okna ładowania z niższej
z dwóch: ustawionej i wyuczonej. Prądu w falowniku ta nauka nie zmienia."""
from __future__ import annotations

import statistics
from datetime import datetime
from typing import Any

MAX_SOC = 90.0          # wyżej bateria i tak zwalnia — to nie jest ograniczenie mocy
WARMUP_S = 300          # rozbieg na początku sesji pomijamy
MIN_SESSION_S = 900
MAX_GAP_S = 300
MIN_REQ_KW = 1.0
MIN_CHARGE_KW = 0.2
MIN_IMPORT_W = 200.0    # bez poboru z sieci ładuje samo PV — ogranicza je słońce, nie bateria
LIMITED = 0.85
ACCEPT = 1.15
KEEP = 5
NEED = 3
FLOOR_KW = 0.8
EFF = 0.95
SOC_CHECK_KWH = 1.0     # przy takim przyroście SOC da się sprawdzić, czy czujnik mocy mówi prawdę
SOC_RATIO = (0.6, 1.6)


def _sessions(state: Any) -> list[dict[str, Any]]:
    raw = state.get("sessions") if isinstance(state, dict) else None
    if not isinstance(raw, list):
        return []
    return [s for s in raw[-KEEP:] if isinstance(s, dict) and isinstance(s.get("p"), (int, float)) and not isinstance(s.get("p"), bool)]


def limit_kw(state: Any) -> float | None:
    """Wyuczona moc (kW) albo None, gdy nic nie wskazuje na ograniczenie."""
    recs = _sessions(state)
    limited = [float(s["p"]) for s in recs if s.get("limited")]
    if len(limited) < NEED:
        return None
    value = statistics.median(limited)
    if not recs[-1].get("limited"):                     # ostatnia sesja: przyjęła wyraźnie więcej (np. cieplejsza bateria)
        value = max(value, float(recs[-1]["p"]))
    asked = max((float(s["req"]) for s in recs if isinstance(s.get("req"), (int, float))), default=0.0)
    if asked and value >= LIMITED * asked:              # przyjmuje prawie tyle, o ile proszono: nie ma ograniczenia
        return None
    return round(max(FLOOR_KW, value), 1)


def seen_kw(state: Any) -> float | None:
    """Moc zmierzona przy ostatnim ładowaniu z sieci (kW)."""
    v = state.get("seen_kw") if isinstance(state, dict) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and FLOOR_KW <= v <= 200 else None


def note_seen(state: dict[str, Any], charge_kw: float | None) -> None:
    """Średnia krocząca mocy ładowania z sieci: z niej liczymy, o której bateria dojdzie do celu."""
    if charge_kw is None or not FLOOR_KW <= charge_kw <= 200:
        return
    old = seen_kw(state)
    state["seen_kw"] = round(charge_kw if old is None else old * 0.9 + charge_kw * 0.1, 2)


def minutes_to(soc: float | None, target: float | None, cap_kwh: float, kw: float | None) -> float | None:
    """Ile minut do celu przy mocy kW mierzonej na baterii; ostatnie 5% ładuje się wolniej (liczymy połowę mocy)."""
    if soc is None or target is None or not kw or kw <= 0 or cap_kwh <= 0:
        return None
    need = max(0.0, min(target, 95.0) - soc) + 2 * max(0.0, target - max(soc, 95.0))
    return need / 100.0 * cap_kwh / kw * 60.0


def view(state: Any, configured_kw: float) -> dict[str, Any]:
    lim = limit_kw(state)
    return {"limit_kw": lim, "configured_kw": round(configured_kw, 1),
            "used_kw": round(min(configured_kw, lim) if lim else configured_kw, 1),
            "sessions": sum(1 for s in _sessions(state) if s.get("limited"))}


class ChargeLearner:
    """Bieżąca sesja żyje w pamięci; do pliku stanu trafiają tylko zakończone."""

    def __init__(self) -> None:
        self._s: dict[str, Any] | None = None

    def add(self, state: dict[str, Any], now: datetime, *, active: bool, soc: float | None, charge_kw: float | None,
            import_w: float | None, requested_kw: float | None, cap_kwh: float) -> bool:
        """Jeden odczyt. True = dopisano zakończoną sesję (stan do zapisania)."""
        ts = now.timestamp()
        over = not active or soc is None or soc >= MAX_SOC
        saved = False
        if self._s is not None and (over or ts - self._s["last"] > MAX_GAP_S):
            saved = self._finish(state, cap_kwh)
        if over or charge_kw is None or import_w is None or requested_kw is None:
            return saved
        if charge_kw <= MIN_CHARGE_KW or import_w <= MIN_IMPORT_W or requested_kw < MIN_REQ_KW:
            return saved
        s = self._s
        if s is None:
            s = self._s = {"day": now.date().isoformat(), "start": ts, "last": ts, "soc0": soc, "soc1": soc, "kwh": 0.0, "samples": []}
        else:
            s["kwh"] += charge_kw * (ts - s["last"]) / 3600.0
        s["last"], s["soc1"] = ts, soc
        if ts - s["start"] >= WARMUP_S:
            s["samples"].append((charge_kw, requested_kw))
        return saved

    def _finish(self, state: dict[str, Any], cap_kwh: float) -> bool:
        s, self._s = self._s, None
        if not s["samples"] or s["last"] - s["start"] - WARMUP_S < MIN_SESSION_S:
            return False
        stored = (s["soc1"] - s["soc0"]) * cap_kwh / 100.0
        if stored >= SOC_CHECK_KWH and not SOC_RATIO[0] <= s["kwh"] * EFF / stored <= SOC_RATIO[1]:
            return False                                                # moc nie zgadza się ze wzrostem SOC: zły odczyt
        p = statistics.median(x[0] for x in s["samples"])
        req = statistics.median(x[1] for x in s["samples"])
        lim = limit_kw(state)
        limited = p < LIMITED * req
        if not limited and not (lim and p > lim * ACCEPT):
            return False
        rec = {"day": s["day"], "p": round(p, 2), "req": round(req, 2), "limited": limited}
        state["sessions"] = (_sessions(state) + [rec])[-KEEP:]
        return True
