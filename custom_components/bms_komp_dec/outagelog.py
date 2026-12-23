"""Dziennik zaników prądu: kiedy, jak długo, które fazy i ile w tym czasie ubyło z baterii (np. do reklamacji u operatora).

Wpisy powstają dla zaników trwających co najmniej minutę i tylko wtedy, gdy Home Assistant w tym czasie działa."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.util import dt as dt_util

MAX = 100
_PHASES = ("L1", "L2", "L3")


def _log(state: dict) -> list:
    log = state.get("outage_log")
    if not isinstance(log, list):
        log = state["outage_log"] = []
    return log


def _find(state: dict, start: float) -> dict | None:
    return next((e for e in reversed(_log(state)) if isinstance(e, dict) and e.get("start") == start and e.get("end") is None), None)


def open_entry(state: dict, start: float, phases: list[str], full: bool, soc0: float | None) -> None:
    log = _log(state)
    log.append({"start": start, "end": None, "phases": ", ".join(phases), "full": bool(full), "soc0": soc0, "soc1": None, "kwh": None})
    del log[:-MAX]


def add_phases(state: dict, start: float, phases: list[str], full: bool) -> None:
    """Zanik się rozszerzył (np. najpierw jedna faza, potem kolejne)."""
    e = _find(state, start)
    if e is None:
        return
    have = set(str(e.get("phases") or "").split(", ")) | set(phases)
    e["phases"] = ", ".join(p for p in _PHASES if p in have)
    e["full"] = bool(e.get("full")) or bool(full)


def close_entry(state: dict, start: float, end: float, soc1: float | None, cap_kwh: float) -> None:
    e = _find(state, start)
    if e is None:
        return
    e["end"] = end
    e["soc1"] = soc1
    soc0 = e.get("soc0")
    # przy zaniku części faz dom nadal bierze prąd z sieci, więc spadek SOC nic nie mówi o zaniku
    if e.get("full") and isinstance(soc0, (int, float)) and isinstance(soc1, (int, float)):
        e["kwh"] = round(max(0.0, soc0 - soc1) * cap_kwh / 100.0, 2)


def view(state: dict, active: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Dla panelu: najnowsze na górze, czas lokalny. `active` to początki zaników, które właśnie trwają."""
    out = []
    iso = lambda t: dt_util.as_local(datetime.fromtimestamp(float(t), timezone.utc)).isoformat(timespec="seconds")  # noqa: E731
    for e in reversed(_log(state)):
        try:
            end = e.get("end")
            out.append({"start": iso(e["start"]), "end": None if end is None else iso(end),
                        "minutes": None if end is None else int((float(end) - float(e["start"])) // 60),
                        "ongoing": end is None and e["start"] in active,
                        "phases": str(e.get("phases") or ""), "full": bool(e.get("full")),
                        "soc0": e.get("soc0"), "soc1": e.get("soc1"), "kwh": e.get("kwh")})
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
    return out
