"""Wspólny kształt odczytu baterii, sprawdzanie wartości, suma wielu baterii i opisy alarmów po polsku."""
from __future__ import annotations

import math
from typing import Any

# prąd i moc: plus = ładowanie, minus = rozładowanie (tak samo dla każdej marki)
PROBLEMS = {
    "cell_ov": "Za wysokie napięcie ogniwa", "cell_uv": "Za niskie napięcie ogniwa",
    "pack_ov": "Za wysokie napięcie baterii", "pack_uv": "Za niskie napięcie baterii",
    "cell_imbalance": "Duża różnica napięć ogniw",
    "charge_oc": "Za duży prąd ładowania", "discharge_oc": "Za duży prąd rozładowania",
    "short_circuit": "Zwarcie",
    "charge_ot": "Za wysoka temperatura przy ładowaniu", "charge_ut": "Za niska temperatura przy ładowaniu",
    "discharge_ot": "Za wysoka temperatura przy rozładowaniu", "discharge_ut": "Za niska temperatura przy rozładowaniu",
    "fet_ot": "Przegrzany tranzystor BMS", "fet_ut": "Za niska temperatura tranzystora BMS",
    "system_ot": "Za wysoka temperatura otoczenia lub płytki", "system_ut": "Za niska temperatura otoczenia lub płytki",
    "low_soc": "Niski stan naładowania", "fet_locked": "Wyjście BMS zablokowane",
    "fet_failure": "Uszkodzony tranzystor BMS", "afe_failure": "Błąd układu pomiaru ogniw",
    "cell_failure": "Uszkodzone ogniwo", "sensor_failure": "Uszkodzony czujnik temperatury",
    "comm_failure": "Błąd komunikacji wewnątrz BMS", "fuse_blown": "Przepalony bezpiecznik",
    "other": "Inny alarm BMS", "unknown": "Nieznany alarm BMS",
}
LEVELS = ("ok", "info", "warn", "protect", "fault")
BAD = ("warn", "protect", "fault")
KINDS = {"cell": "ogniwa", "mosfet": "tranzystory BMS", "ambient": "otoczenie", "pcb": "płytka", "balancer": "balanser",
         "heater": "grzałka", "generic": ""}

_RANGE = {"voltage": (0.5, 1500), "current": (-3000, 3000), "power": (-1e6, 1e6), "soc": (0, 100), "soh": (0, 110),
          "cycles": (0, 100000), "remain_ah": (0, 1e5), "cap_ah": (0, 1e5), "bal_a": (-50, 50)}
_DIG = {"voltage": 2, "current": 2, "power": 0, "soc": 1, "soh": 1, "cycles": 0, "remain_ah": 2, "cap_ah": 1, "bal_a": 3}


def num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def problem(kind: str, level: str = "protect", text: str = "") -> dict[str, str]:
    kind = kind if kind in PROBLEMS else "unknown"
    return {"k": kind, "level": level if level in LEVELS else "warn", "text": text or PROBLEMS[kind]}


def clean(raw: dict[str, Any]) -> dict[str, Any]:
    """Sprawdza odczyt: wartości poza rozsądnym zakresem odrzuca (nie „poprawia”), dolicza moc i skrajne ogniwa."""
    out: dict[str, Any] = {}
    for k, (lo, hi) in _RANGE.items():
        f = num(raw.get(k))
        out[k] = round(f, _DIG[k]) if f is not None and lo <= f <= hi else None
    if out["power"] is None and out["voltage"] is not None and out["current"] is not None:
        out["power"] = round(out["voltage"] * out["current"], 0)
    for k in ("cycles", "power"):
        if out[k] is not None:
            out[k] = int(out[k])
    cells = []
    for c in list(raw.get("cells") or [])[:64]:
        f = num(c)
        cells.append(round(f, 3) if f is not None and 0.2 <= f <= 6 else None)
    while cells and cells[-1] is None:                      # puste miejsca na końcu tablicy: baterii bez tylu ogniw
        cells.pop()
    out["cells"] = cells
    good = [(v, i) for i, v in enumerate(cells) if v is not None]
    out["cell_min"] = min(good)[0] if good else None
    out["cell_max"] = max(good)[0] if good else None
    out["cell_min_no"] = min(good)[1] + 1 if good else None
    out["cell_max_no"] = max(good, key=lambda x: (x[0], -x[1]))[1] + 1 if good else None
    out["delta_mv"] = int(round((out["cell_max"] - out["cell_min"]) * 1000)) if len(good) > 1 else None
    if out["voltage"] is None and good and len(good) == len(cells) and len(cells) > 1:
        out["voltage"] = round(sum(v for v, _ in good), 2)
    temps = []
    for t in list(raw.get("temps") or [])[:24]:
        v, kind = (t.get("v"), t.get("k")) if isinstance(t, dict) else (t, "generic")
        f = num(v)
        if f is not None and -50 <= f <= 150:
            temps.append({"v": round(f, 1), "k": kind if kind in KINDS else "generic"})
    out["temps"] = temps
    batt = [t["v"] for t in temps if t["k"] in ("cell", "generic")] or [t["v"] for t in temps if t["k"] not in ("mosfet", "balancer", "heater")]
    out["temp_min"] = min(batt) if batt else None
    out["temp_max"] = max(batt) if batt else None
    mos = [t["v"] for t in temps if t["k"] == "mosfet"]
    out["temp_mos"] = max(mos) if mos else None
    for k in ("chg", "dsg", "bal", "heat"):
        out[k] = raw[k] if isinstance(raw.get(k), bool) else None
    seen, probs = set(), []
    for p in list(raw.get("problems") or [])[:20]:
        if not isinstance(p, dict):
            continue
        p = problem(str(p.get("k")), str(p.get("level")), str(p.get("text") or "")[:120])
        if p["level"] == "ok" or (p["k"], p["text"]) in seen:
            continue
        seen.add((p["k"], p["text"]))
        probs.append(p)
    out["problems"] = probs
    if out["remain_ah"] is None and out["cap_ah"] and out["soc"] is not None:
        out["remain_ah"] = round(out["cap_ah"] * out["soc"] / 100, 1)
    if out["soc"] is None and out["cap_ah"] and out["remain_ah"] is not None:
        out["soc"] = round(min(100.0, out["remain_ah"] / out["cap_ah"] * 100), 1)
    packs = []
    for p in list(raw.get("packs") or [])[:16]:
        if isinstance(p, dict):
            q = clean({k: v for k, v in p.items() if k != "packs"})
            packs.append({k: q[k] for k in ("voltage", "current", "power", "soc", "delta_mv", "temp_max", "cells")})
    out["packs"] = packs
    return out


def usable(s: dict[str, Any]) -> bool:
    """Czy odczyt w ogóle opisuje baterię (sama cisza albo same zera to nie bateria)."""
    return s.get("voltage") is not None and (s.get("current") is not None or s.get("soc") is not None or bool(s.get("cells")))


def capacity_kwh(s: dict[str, Any], cfg_kwh: float | None = None) -> float | None:
    """Pojemność: podana ręcznie albo z BMS (Ah × napięcie znamionowe z liczby ogniw; LiFePO4 3,2 V, Li-ion 3,65 V)."""
    if cfg_kwh:
        return round(cfg_kwh, 2)
    ah = s.get("cap_ah")
    if not ah:
        return None
    cells = [c for c in s.get("cells") or [] if c is not None]
    if cells:
        nom = len(cells) * (3.65 if max(cells) > 3.8 else 3.2)
    elif s.get("voltage"):
        nom = s["voltage"]
    else:
        return None
    return round(ah * nom / 1000, 2)


def combine(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Suma baterii połączonych równolegle (każda z własnym BMS). SOC ważony pojemnością; gdy choć jednej pojemności brak: średnia."""
    live = [r for r in rows if r.get("ok") and r.get("total", True)]
    out: dict[str, Any] = {"n": len([r for r in rows if r.get("total", True)]), "live": len(live), "soc": None, "power": None, "current": None, "voltage": None,
                           "cap_kwh": None, "energy_kwh": None, "cell_min": None, "cell_max": None, "delta_mv": None,
                           "temp_min": None, "temp_max": None, "soc_kind": None, "alarms": 0}
    if not live:
        return out
    socs = [(r["s"].get("soc"), r.get("cap_kwh")) for r in live if r["s"].get("soc") is not None]
    if socs:
        if all(c for _, c in socs):
            out["soc"] = round(sum(s * c for s, c in socs) / sum(c for _, c in socs), 1)
            out["soc_kind"] = "weighted" if len(socs) > 1 else "one"
        else:
            out["soc"] = round(sum(s for s, _ in socs) / len(socs), 1)
            out["soc_kind"] = "mean" if len(socs) > 1 else "one"
    for k, dig in (("power", 0), ("current", 2)):
        v = [r["s"][k] for r in live if r["s"].get(k) is not None]
        if v:
            out[k] = round(sum(v), dig)
    v = [r["s"]["voltage"] for r in live if r["s"].get("voltage") is not None]
    if v:
        out["voltage"] = round(sum(v) / len(v), 2)
    caps = [r.get("cap_kwh") for r in live]
    if caps and all(caps):
        out["cap_kwh"] = round(sum(caps), 2)
        if all(r["s"].get("soc") is not None for r in live):
            out["energy_kwh"] = round(sum(r["cap_kwh"] * r["s"]["soc"] / 100 for r in live), 2)
    for k, fn in (("cell_min", min), ("cell_max", max), ("temp_min", min), ("temp_max", max), ("delta_mv", max)):
        v = [r["s"][k] for r in live if r["s"].get(k) is not None]
        if v:
            out[k] = fn(v)
    out["alarms"] = sum(1 for r in live for p in r["s"].get("problems") or [] if p["level"] in BAD)
    return out
