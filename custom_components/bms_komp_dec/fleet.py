"""Kilka falowników: do 10 falowników i 30 baterii w zestawach — konfiguracja, sumy i alarmy (dodatkowe falowniki: wyłącznie odczyt).

Zestaw („cluster” w zapisie) to grupa falowników (master + slave'y) i baterii, które pracują razem. Falowniki i baterie są niezależnymi listami,
każdy element wskazuje swój klaster, więc „jedna bateria na kilka falowników” i „kilka baterii na jeden falownik” są zwykłym
przypadkiem. SOC zestawu to średnia ważona pojemnością baterii
(albo zwykła, gdy choć jednej pojemności nie znamy). Falownik z polem „meter” wskazującym inny falownik widzi ten sam licznik sieci — sieć
liczymy wtedy raz. Moc baterii zestawu to suma mocy baterii jego falowników (każdy ma swój przewód), a nie odczyt jednego z nich. Moduł jest czysty (bez Home Assistanta): odczyty dostaje jako
słownik {encja: {"v": liczba|None, "s": stan jako tekst|None}}; niczego nie zapisuje do urządzeń."""
from __future__ import annotations

import math
import re
from datetime import date, timedelta
from typing import Any

MAX_INVERTERS = 10
MAX_BATTERIES = 30
MAX_CLUSTERS = 10
ROLES = ("master", "slave", "single")
BATT_TYPES = ("LV", "HV")
METERS = ("sum", "master")    # sieć i dom klastra: suma falowników albo tylko odczyt mastera
SOC_OUTLIER_PTS = 15.0        # bateria odstaje od reszty klastra o tyle punktów SOC
TEMP_WARN_INV_C = 65.0
TEMP_WARN_BATT_C = 45.0
_ID_RE = re.compile(r"^[a-z0-9_]{1,24}$")
_EID_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
_BAD = ("unavailable", "unknown", "none", "")
_INV_EIDS = ("pv_eid", "power_eid", "temp_eid", "mode_eid", "grid_eid", "load_eid", "day_eid", "fault_eid", "batt_eid")
_BAT_EIDS = ("soc_eid", "power_eid", "temp_eid")
_NO_FAULT = _BAD + ("0", "0.0", "off", "ok", "normal", "no_fault", "no fault", "no error", "standby", "false")
LOG_MAX = 200                 # wpisów historii alarmów
LOG_REOPEN_S = 600            # alarm, który wraca w tym czasie, to wciąż ten sam wpis
WEAK_RATIO = 0.85             # falownik poniżej 85% mediany pozostałych = słabszy
MIN_COMMON_DAYS = 3
BATTERY = ("shared", "own", "none")
METER_MIN_KW = 0.15           # poniżej tej mocy zgodność liczników to przypadek
METER_TOL_KW, METER_TOL = 0.08, 0.05
_AUTO_NAME = re.compile(r"^(klaster|zestaw)( [a-z0-9]{1,2})?$", re.I)


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _name(v: Any, default: str) -> str:
    s = re.sub(r"\s+", " ", str(v or "")).strip()[:40]
    return s or default


def _eid(v: Any) -> str:
    s = str(v or "").strip().lower()
    return s if _EID_RE.match(s) else ""


def _sign(v: Any) -> int:
    """Znak mocy baterii przy ładowaniu (−1 = konwencja Deye i wszystkich naszych map)."""
    return 1 if v in (1, "1", 1.0) else -1


def _ids(items: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
    """Unikalne, poprawne id (brakujące i zduplikowane dostają kolejne numery)."""
    seen: set[str] = set()
    n = 1
    for it in items:
        i = str(it.get("id") or "").strip().lower()
        if not _ID_RE.match(i) or i in seen:
            while f"{prefix}{n}" in seen:
                n += 1
            i = f"{prefix}{n}"
        seen.add(i)
        it["id"] = i
    return items


def sanitize(raw: Any) -> dict[str, Any]:
    """Konfiguracja floty z karty → bezpieczna: limity liczby elementów, poprawne id i encje, jeden z ról, klastry istniejące."""
    raw = raw if isinstance(raw, dict) else {}
    clusters = [{"id": str(c.get("id") or "").strip().lower(), "name": _name(c.get("name"), "Zestaw"),
                 "meter": c.get("meter") if c.get("meter") in METERS else "sum"}
                for c in (raw.get("clusters") if isinstance(raw.get("clusters"), list) else []) if isinstance(c, dict)][:MAX_CLUSTERS]
    clusters = _ids(clusters, "k")
    for i, c in enumerate(clusters):                                           # nazwy nadane z automatu idą po kolei: Zestaw A, B, C…
        if _AUTO_NAME.match(c["name"]):
            c["name"] = f"Zestaw {chr(65 + i)}"
    cids = {c["id"] for c in clusters}
    invs = []
    for x in (raw.get("inverters") if isinstance(raw.get("inverters"), list) else []):
        if not isinstance(x, dict) or len(invs) >= MAX_INVERTERS:
            continue
        role = str(x.get("role") or "single")
        d = {"id": str(x.get("id") or ""), "name": _name(x.get("name"), "Falownik"), "cluster": str(x.get("cluster") or "").strip().lower(),
             "role": role if role in ROLES else "single"}
        for k in _INV_EIDS:
            d[k] = _eid(x.get(k))
        kwp = _num(str(x.get("kwp") or "").replace(",", "."))
        d["kwp"] = round(min(max(kwp, 0.0), 1000.0), 2) if kwp is not None else 0.0
        d["label"] = re.sub(r"\s+", " ", str(x.get("label") or "")).strip()[:40]   # marka i moc do pokazania na liście
        d["entry"] = str(x.get("entry") or "")[:64]                              # wpis falownika dodanego przez EMS (pusty = encje innej integracji)
        d["meter"] = str(x.get("meter") or "").strip().lower()                  # id falownika z tym samym licznikiem sieci; puste = własny
        d["sign"] = _sign(x.get("sign"))
        invs.append(d)
    bats = []
    for x in (raw.get("batteries") if isinstance(raw.get("batteries"), list) else []):
        if not isinstance(x, dict) or len(bats) >= MAX_BATTERIES:
            continue
        cap = _num(x.get("capacity_kwh"))
        typ = str(x.get("type") or "").upper()
        d = {"id": str(x.get("id") or ""), "name": _name(x.get("name"), "Bateria"), "cluster": str(x.get("cluster") or "").strip().lower(),
             "capacity_kwh": round(min(max(cap, 0.0), 1000.0), 2) if cap is not None else 0.0, "type": typ if typ in BATT_TYPES else "LV"}
        for k in _BAT_EIDS:
            d[k] = _eid(x.get(k))
        d["sign"] = _sign(x.get("sign"))
        pw = _num(x.get("power_kw"))
        d["power_kw"] = round(min(max(pw, 0.0), 1000.0), 2) if pw is not None else 0.0        # największa moc ładowania i rozładowania; 0 = z mocy falownika
        bats.append(d)
    invs, bats = _ids(invs, "f"), _ids(bats, "b")
    owners = {i["id"] for i in invs if not i["meter"] or i["meter"] == i["id"]}
    for i in invs:                                                             # licznik wspólny tylko z falownikiem, który sam go mierzy (bez łańcuszków)
        if i["meter"] not in owners or i["meter"] == i["id"]:
            i["meter"] = ""
    for it in invs + bats:                                                     # element bez istniejącego klastra → pierwszy klaster
        if it["cluster"] not in cids:
            it["cluster"] = clusters[0]["id"] if clusters else ""
    if not clusters and (invs or bats):
        clusters = [{"id": "k1", "name": "Zestaw A", "meter": "sum"}]
        for it in invs + bats:
            it["cluster"] = "k1"
    return {"clusters": clusters, "inverters": invs, "batteries": bats}


def _val(vals: dict[str, Any], eid: str) -> tuple[float | None, str | None]:
    r = vals.get(eid) if eid else None
    if not isinstance(r, dict):
        return None, None
    s = r.get("s")
    s = None if s is None or str(s).strip().lower() in _BAD else str(s).strip()
    return _num(r.get("v")), s


def _issue(level: str, cluster: str, kind: str, text: str) -> dict[str, str]:
    return {"level": level, "cluster": cluster, "id": f"{cluster}:{kind}", "text": text}


def _sum(values: list[float | None], nd: int = 2) -> float | None:
    have = [v for v in values if v is not None]
    return round(sum(have), nd) if have else None


def _r(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)


def evaluate(cfg: dict[str, Any], vals: dict[str, Any], describe=None) -> dict[str, Any]:
    """Sumy i alarmy floty. vals: {encja: {"v": liczba|None, "s": tekst|None}} (moc w kW, energia w kWh, SOC w %, temperatura w °C).
    describe(stan, hv) → opis kodu błędu (np. „F64: …”) albo pusty tekst."""
    cfg = sanitize(cfg)
    out_clusters = []
    issues: list[dict[str, str]] = []
    tot_pv = tot_cap = 0.0
    soc_w = soc_cap = 0.0
    socs: list[float] = []
    all_socs: list[float] = []
    no_cap = False
    for c in cfg["clusters"]:
        invs = [i for i in cfg["inverters"] if i["cluster"] == c["id"]]
        bats = [b for b in cfg["batteries"] if b["cluster"] == c["id"]]
        pv = 0.0
        pv_have = False
        inv_rows = []
        for i in invs:
            p, _ = _val(vals, i["pv_eid"])
            if p is None:
                p, _ = _val(vals, i["power_eid"])
            t, _ = _val(vals, i["temp_eid"])
            _, mode = _val(vals, i["mode_eid"])
            cfgd = [k for k in _INV_EIDS if i[k]]
            online = None if not cfgd else any(_val(vals, i[k]) != (None, None) for k in cfgd)       # None = brak encji do oceny
            if p is not None:
                pv += p
                pv_have = True
            _, fault = _val(vals, i["fault_eid"])
            if fault is not None and fault.lower() in _NO_FAULT:
                fault = None
            bp, _ = _val(vals, i["batt_eid"])
            row = {"id": i["id"], "name": i["name"], "role": i["role"], "entry": i["entry"], "meter": i["meter"],
                   "charge_kw": _r(None if bp is None else bp * i["sign"]), "power_kw": _r(p), "temp_c": _r(t, 1), "mode": mode, "online": online,
                   "grid_kw": _r(_val(vals, i["grid_eid"])[0]), "load_kw": _r(_val(vals, i["load_eid"])[0]),
                   "today_kwh": _r(_val(vals, i["day_eid"])[0]), "kwp": i["kwp"], "fault": None}
            inv_rows.append(row)
            if fault is not None:
                hv = any(b["type"] == "HV" for b in bats)
                text = str((describe(fault, hv) if describe else "") or fault)[:160]
                row["fault"] = text
                codes = "".join(re.findall(r"F\d{2}", fault.upper())) or "x"
                issues.append(_issue("warn", c["id"], f"fault_{i['id']}:{codes}", f"{c['name']}: falownik „{i['name']}” zgłasza błąd — {text}."))
            if online is False:
                issues.append(_issue("warn", c["id"], f"off_{i['id']}", f"{c['name']}: falownik „{i['name']}” nie odpowiada (encje niedostępne)."))
            if t is not None and t >= TEMP_WARN_INV_C:
                issues.append(_issue("warn", c["id"], f"hot_{i['id']}", f"{c['name']}: falownik „{i['name']}” ma {t:.0f} °C."))
        masters = [r for r in inv_rows if r["role"] == "master"]
        if invs and len(invs) > 1 and len(masters) != 1:
            issues.append(_issue("warn", c["id"], "master", f"{c['name']}: powinien być dokładnie jeden falownik główny (jest {len(masters)})."))
        if len(masters) == 1 and masters[0]["mode"]:
            for r in inv_rows:
                if r["role"] == "slave" and r["mode"] and r["mode"].lower() != masters[0]["mode"].lower():
                    r["mismatch"] = True
                    issues.append(_issue("warn", c["id"], f"mode_{r['id']}",
                                         f"{c['name']}: „{r['name']}” ma tryb „{r['mode']}”, a główny „{masters[0]['mode']}”."))
        bat_rows = []
        wsum = csum = 0.0
        for b in bats:
            s, _ = _val(vals, b["soc_eid"])
            s = s if s is not None and 0.0 <= s <= 100.0 else None
            p, _ = _val(vals, b["power_eid"])
            t, _ = _val(vals, b["temp_eid"])
            bat_rows.append({"id": b["id"], "name": b["name"], "type": b["type"], "capacity_kwh": b["capacity_kwh"],
                             "charge_kw": _r(None if p is None else p * b["sign"]), "soc": None if s is None else round(s, 1), "power_kw": None if p is None else round(p, 2),
                             "temp_c": None if t is None else round(t, 1)})
            tot_cap += b["capacity_kwh"]
            if s is not None and b["capacity_kwh"] > 0:
                wsum += s * b["capacity_kwh"]
                csum += b["capacity_kwh"]
            if b["soc_eid"] and s is None:
                issues.append(_issue("warn", c["id"], f"soc_{b['id']}", f"{c['name']}: brak odczytu SOC baterii „{b['name']}”."))
            if t is not None and t >= TEMP_WARN_BATT_C:
                issues.append(_issue("warn", c["id"], f"bhot_{b['id']}", f"{c['name']}: bateria „{b['name']}” ma {t:.0f} °C."))
        known = [r for r in bat_rows if r["soc"] is not None]
        if known and any(r["capacity_kwh"] <= 0 for r in known):                # nie znamy którejś pojemności: zwykła średnia
            c_soc = round(sum(r["soc"] for r in known) / len(known), 1)
            no_cap = True
        else:
            c_soc = round(wsum / csum, 1) if csum > 0 else None
        all_socs += [r["soc"] for r in known]
        have = [r for r in bat_rows if r["soc"] is not None and r["capacity_kwh"] > 0]
        if len(have) == 2:                                   # dwie baterie: nie wiadomo, która „odstaje” — wskazujemy niższą, jeden alarm
            lo, hi = sorted(have, key=lambda r: r["soc"])
            gap = hi["soc"] - lo["soc"]
            if gap >= SOC_OUTLIER_PTS:
                lo["outlier"] = round(-gap, 1)
                issues.append(_issue("warn", c["id"], f"out_{lo['id']}",
                                     f"{c['name']}: bateria „{lo['name']}” ma o {gap:.0f} pkt niższy SOC niż „{hi['name']}”."))
        elif len(have) > 2:
            for r in have:
                others = [o for o in have if o is not r]
                oc = sum(o["capacity_kwh"] for o in others)
                mean = sum(o["soc"] * o["capacity_kwh"] for o in others) / oc
                diff = r["soc"] - mean
                if abs(diff) >= SOC_OUTLIER_PTS:
                    r["outlier"] = round(diff, 1)
                    issues.append(_issue("warn", c["id"], f"out_{r['id']}",
                                         f"{c['name']}: bateria „{r['name']}” odstaje o {abs(diff):.0f} pkt SOC od reszty zestawu."))
        soc_w += wsum
        soc_cap += csum
        if c_soc is not None:
            socs.append(c_soc)
        if pv_have:
            tot_pv += pv
        metered = [r for r in (masters if c["meter"] == "master" and len(masters) == 1 else inv_rows) if not r["meter"]]
        flows = [r["charge_kw"] for r in (inv_rows if any(i["batt_eid"] for i in invs) else bat_rows)]   # nie dodajemy drugi raz odczytu z BMS
        out_clusters.append({"id": c["id"], "name": c["name"], "meter": c["meter"], "pv_kw": round(pv, 2) if pv_have else None,
                             "grid_kw": _sum([r["grid_kw"] for r in metered]), "load_kw": _sum([r["load_kw"] for r in metered]),
                             "battery_kw": _sum([r["power_kw"] for r in bat_rows]), "charge_kw": _sum(flows), "today_kwh": _sum([r["today_kwh"] for r in inv_rows]),
                             "capacity_kwh": round(sum(b["capacity_kwh"] for b in bats), 2), "soc": c_soc,
                             "inverters": inv_rows, "batteries": bat_rows,
                             "status": "warn" if any(x["cluster"] == c["id"] for x in issues) else "ok"})
    grid, load, charge = (_sum([c[k] for c in out_clusters]) for k in ("grid_kw", "load_kw", "charge_kw"))
    # wspólny licznik: falownik nie zna zużycia domu, bo nie widzi pracy pozostałych — liczymy je z bilansu
    if any(i["meter"] for i in cfg["inverters"]) and grid is not None:
        rows = [r for c in out_clusters for r in c["inverters"]]
        full = all(r["power_kw"] is not None for r in rows) and not any(i["batt_eid"] and _val(vals, i["batt_eid"])[0] is None for i in cfg["inverters"])
        load = round(max(0.0, tot_pv + grid - (charge or 0.0)), 2) if full else None
    return {"clusters": out_clusters, "issues": issues,
            "totals": {"clusters": len(cfg["clusters"]), "inverters": len(cfg["inverters"]), "batteries": len(cfg["batteries"]),
                       "pv_kw": round(tot_pv, 2), "capacity_kwh": round(tot_cap, 2),
                       "grid_kw": grid, "load_kw": load, "charge_kw": charge, **{k: _sum([c[k] for c in out_clusters]) for k in ("battery_kw", "today_kwh")},
                       "soc": round(sum(all_socs) / len(all_socs), 1) if no_cap and all_socs else (round(soc_w / soc_cap, 1) if soc_cap > 0 else None),
                       "soc_spread": round(max(socs) - min(socs), 1) if len(socs) >= 2 else None}}


def update_log(log: list, issues: list[dict[str, str]], now_ts: float) -> bool:
    """Historia alarmów (początek i koniec) aktualizowana w miejscu; True, gdy coś się zmieniło i trzeba zapisać."""
    keep = [e for e in log if isinstance(e, dict) and isinstance(e.get("key"), str)]
    changed = len(keep) != len(log)
    log[:] = keep
    active = {i["id"]: i for i in issues}
    last = {e["key"]: e for e in log}
    for key, it in active.items():
        e = last.get(key)
        if e is not None and e.get("end") is None:
            continue
        if e is not None and now_ts - float(e.get("end") or 0) <= LOG_REOPEN_S:
            e["end"] = None
        else:
            log.append({"key": key, "text": str(it.get("text") or "")[:240], "level": str(it.get("level") or "warn"), "start": now_ts, "end": None})
        changed = True
    for e in log:
        if e.get("end") is None and e["key"] not in active:
            e["end"] = now_ts
            changed = True
    if len(log) > LOG_MAX:
        del log[: len(log) - LOG_MAX]
    return changed


def _median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def compare(inverters: list[dict[str, Any]], daily: dict[str, dict[str, float]], today: date) -> dict[str, Any]:
    """Produkcja falowników z pełnych dób przed `today`. Słabszego wskazujemy tylko na dniach, z których dane mają wszyscy."""
    d30 = [(today - timedelta(days=i)).isoformat() for i in range(1, 31)]
    rows, have = [], []
    for inv in inverters:
        d = daily.get(inv["id"]) or {}
        days = [k for k in d30 if _num(d.get(k)) is not None]
        row = {"id": inv["id"], "name": inv["name"], "cluster": inv.get("cluster", ""), "kwp": inv.get("kwp") or 0.0,
               "d7": _sum([_num(d.get(k)) for k in d30[:7]], 1), "d30": _sum([_num(d.get(k)) for k in d30], 1),
               "days30": len(days), "weak": False, "gap_pct": None}
        rows.append(row)
        if days:
            have.append((row, d, set(days)))
    common = set.intersection(*(h[2] for h in have)) if have else set()
    per_kwp = bool(have) and all(r["kwp"] > 0 for r, _, _ in have)
    if len(have) >= 2 and len(common) >= MIN_COMMON_DAYS:
        score = {r["id"]: sum(float(d[k]) for k in common) / (r["kwp"] if per_kwp else 1.0) for r, d, _ in have}
        for r, _, _ in have:
            ref = _median([v for k, v in score.items() if k != r["id"]])
            if ref > 0 and score[r["id"]] < WEAK_RATIO * ref:
                r["weak"] = True
                r["gap_pct"] = int(round((1 - score[r["id"]] / ref) * 100))
    return {"rows": rows, "per_kwp": per_kwp, "common_days": len(common)}


# ---------------------------------------------------------------- lista falowników: główny, dodawanie, zmiana, usuwanie
def main_id(cfg: dict[str, Any], eids: set[str]) -> str:
    """Falownik, którym steruje EMS: ten, którego encje są w ustawieniach planera."""
    for i in cfg["inverters"]:
        if any(i[k] in eids for k in _INV_EIDS if i[k]):
            return i["id"]
    return ""


def with_main(raw: Any, main: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    """(konfiguracja z falownikiem sterowanym przez EMS, jego id). Falownika z planera nie trzeba dodawać ręcznie: jest zawsze pierwszy."""
    cfg = sanitize(raw)
    if not main or not any(main["inverter"].get(k) for k in _INV_EIDS):
        return cfg, ""
    known = {e for e in main["eids"] if e}
    entry = main["inverter"].get("entry")
    if found := main_id(cfg, known) or next((i["id"] for i in cfg["inverters"] if entry and i["entry"] == entry), ""):
        inv = next(i for i in cfg["inverters"] if i["id"] == found)
        for k in (*_INV_EIDS, "entry", "label"):                                          # uzupełniamy tylko puste pola starszych zapisów
            inv[k] = inv[k] or main["inverter"].get(k) or ""
        if main["inverter"].get("batt_eid") == inv["batt_eid"]:
            inv["sign"] = _sign(main["inverter"].get("sign"))
        return cfg, found
    if cfg["inverters"]:                                                        # lista ułożona ręcznie, a planer liczy np. z sumy: niczego nie dopisujemy
        return cfg, ""
    ids, cids = {i["id"] for i in cfg["inverters"]}, {c["id"] for c in cfg["clusters"]}
    iid, cid = _free(ids, "f"), _free(cids, "k")
    cfg["clusters"].insert(0, {"id": cid, "name": "Zestaw", "meter": "sum"})
    cfg["inverters"].insert(0, {**main["inverter"], "id": iid, "cluster": cid, "role": "single"})
    bat = main.get("battery")
    if bat and bat.get("soc_eid") and bat["soc_eid"] not in {b["soc_eid"] for b in cfg["batteries"]}:
        cfg["batteries"].insert(0, {**bat, "id": _free({b["id"] for b in cfg["batteries"]}, "b"), "cluster": cid})
    return sanitize(cfg), iid


def _free(used: set[str], prefix: str) -> str:
    n = 1
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


def _roles(cfg: dict[str, Any], cid: str, main: str = "") -> None:
    """W zestawie z kilkoma falownikami jest dokładnie jeden główny; falownik sam w zestawie nie ma roli."""
    invs = [i for i in cfg["inverters"] if i["cluster"] == cid]
    if len(invs) < 2:
        for i in invs:
            i["role"] = "single"
        return
    ids = {i["id"] for i in invs}
    lead = main if main in ids else next((i["id"] for i in invs if i["role"] == "master"), invs[0]["id"])
    for i in invs:
        i["role"] = "master" if i["id"] == lead else "slave"


def _tidy(cfg: dict[str, Any]) -> dict[str, Any]:
    """Usuwa puste zestawy i pilnuje jednego głównego w każdym."""
    used = {i["cluster"] for i in cfg["inverters"]}
    cfg["batteries"] = [b for b in cfg["batteries"] if b["cluster"] in used or not cfg["inverters"]]
    cfg["clusters"] = [c for c in cfg["clusters"] if c["id"] in used]
    for c in cfg["clusters"]:
        _roles(cfg, c["id"])
    return sanitize(cfg)


def place(cfg: dict[str, Any], iid: str, battery: str, mate: str = "", lead: str = "", meter: str = "", bat: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ustawia falownik w zestawie na podstawie odpowiedzi o baterii. battery: shared (z falownikiem `mate`) / own / none."""
    if battery not in BATTERY:
        raise ValueError("Wybierz, jaką baterię ma falownik")
    inv = next((i for i in cfg["inverters"] if i["id"] == iid), None)
    if inv is None:
        raise ValueError("Nie ma takiego falownika")
    old = inv["cluster"]
    alone = sum(1 for i in cfg["inverters"] if i["cluster"] == old) == 1
    if battery == "shared":
        other = next((i for i in cfg["inverters"] if i["id"] == mate and i["id"] != iid), None)
        if other is None:
            raise ValueError("Wskaż falownik, z którym dzieli baterię")
        inv["cluster"] = other["cluster"]
        has_lead = any(i["role"] == "master" and i["id"] != iid for i in cfg["inverters"] if i["cluster"] == other["cluster"])
        _roles(cfg, other["cluster"], lead if lead in (iid, mate) and not has_lead else "")
        if bat and not any(b["cluster"] == other["cluster"] for b in cfg["batteries"]):
            cfg["batteries"].append({**bat, "id": _free({b["id"] for b in cfg["batteries"]}, "b"), "cluster": other["cluster"]})
    else:
        if not alone or old not in {c["id"] for c in cfg["clusters"]}:
            cid = _free({c["id"] for c in cfg["clusters"]}, "k")
            cfg["clusters"].append({"id": cid, "name": "Zestaw", "meter": "sum"})
            inv["cluster"] = cid
        inv["role"] = "single"
        if battery == "none":
            inv["batt_eid"] = ""
            cfg["batteries"] = [b for b in cfg["batteries"] if b["cluster"] != inv["cluster"]]
        elif bat and not any(b["cluster"] == inv["cluster"] for b in cfg["batteries"]):
            cfg["batteries"].append({**bat, "id": _free({b["id"] for b in cfg["batteries"]}, "b"), "cluster": inv["cluster"]})
    inv["meter"] = meter if meter != iid else ""
    if inv["meter"]:                                                            # kto mierzył razem z nim, mierzy teraz z jego wspólnikiem
        for i in cfg["inverters"]:
            if i["meter"] == iid:
                i["meter"] = inv["meter"] if i["id"] != inv["meter"] else ""
    return _tidy(cfg)


def drop(cfg: dict[str, Any], iid: str) -> dict[str, Any]:
    """Konfiguracja bez falownika. Wspólny licznik przejmuje pierwszy z pozostałych."""
    cfg["inverters"] = [i for i in cfg["inverters"] if i["id"] != iid]
    heirs = [i for i in cfg["inverters"] if i["meter"] == iid]
    for i in heirs:
        i["meter"] = "" if i is heirs[0] else heirs[0]["id"]
    return _tidy(cfg)


def same_meter(grid_kw: float | None, others: dict[str, float | None]) -> str:
    """Id falownika, który pokazuje tę samą moc sieci (ten sam licznik), albo pusty tekst."""
    if grid_kw is None or abs(grid_kw) < METER_MIN_KW:
        return ""
    near = [(abs(v - grid_kw), k) for k, v in others.items() if v is not None and abs(v - grid_kw) <= max(METER_TOL_KW, METER_TOL * abs(grid_kw))]
    return min(near)[1] if near else ""


def group_load_kw(res: dict[str, Any], main: str) -> float | None:
    """Pobór domu za licznikiem falownika, którym steruje EMS, z bilansu wszystkich falowników przy tym liczniku. None: jeden falownik albo brak odczytu."""
    invs = [i for c in res["clusters"] for i in c["inverters"]]
    me = next((i for i in invs if i["id"] == main), None)
    if me is None:
        return None
    root = me["meter"] or me["id"]
    group = [i for i in invs if (i["meter"] or i["id"]) == root]
    grid = next((i["grid_kw"] for i in group if i["id"] == root), None)
    if len(group) < 2 or grid is None or any(i["power_kw"] is None for i in group):
        return None
    return round(max(0.0, grid + sum(i["power_kw"] - (i["charge_kw"] or 0.0) for i in group)), 3)


def guess_sign(pv: float | None, grid: float | None, load: float | None, batt: float | None) -> int:
    """Znak mocy baterii przy ładowaniu z bilansu PV + sieć − dom = ładowanie; gdy nie da się rozstrzygnąć: −1."""
    if None in (pv, grid, load, batt) or abs(batt) < 0.2:
        return -1
    charge = pv + grid - load
    if abs(charge) < 0.2 or abs(abs(charge) - abs(batt)) > max(0.3, 0.35 * abs(batt)):
        return -1
    return 1 if charge * batt > 0 else -1


# ---------------------------------------------------------------- wyszukiwanie encji
_PV_S = ("_total_pv_power", "_pv_total_power", "_pv_power_total", "_pv_power", "_total_dc_input_power")
_GRID_S = ("_total_grid_power", "_grid_power", "_grid_active_power", "_external_ct_power", "_meter_active_power")
_LOAD_S = ("_total_load_power", "_load_power", "_house_consumption", "_house_load_power", "_house_load")
_TEMP_S = ("_radiator_temperature", "_inverter_temperature", "_ac_temperature", "_dc_temperature", "_temperature")
_MODE_S = ("_work_mode", "_ems_mode", "_storage_control_mode")
_DAY_S = ("_today_production", "_daily_production", "_today_pv_generation", "_today_s_pv_generation", "_pv_generation_today",
          "_solar_generation_today", "_today_pv_energy", "_daily_pv_energy", "_today_energy_generation")
_FAULT_S = ("_device_fault", "_fault_code", "_error_code", "_fault", "_device_alarm")
_SOC_S = ("_battery", "_battery_soc", "_battery_state_of_charge", "_battery_capacity", "_battery_1_soc", "_soc")
_BPOW_S = ("_battery_power", "_battery_1_power", "_bms_power")
_BTEMP_S = ("_battery_temperature", "_battery_1_temperature", "_bms_temperature")
_PW, _EN, _TC = ("w", "kw", "mw"), ("wh", "kwh", "mwh"), ("°c",)


def _pick(ents: list[dict[str, Any]], suffixes: tuple[str, ...], units: tuple[str, ...] | None = None,
          domains: tuple[str, ...] = ("sensor",), skip: str = "") -> str:
    for suf in suffixes:                                        # kolejność przyrostków = pierwszeństwo
        hits = []
        for e in ents:
            dom, _, obj = str(e.get("eid") or "").partition(".")
            obj = e.get("obj") or obj
            if dom not in domains or not obj.endswith(suf) or (skip and skip in obj):
                continue
            if units is not None and str(e.get("unit") or "").strip().lower() not in units:
                continue
            hits.append(e["eid"])
        if hits:
            return min(hits, key=len)
    return ""


def discover(entities: list[dict[str, Any]], cfg: dict[str, Any], own: bool = False) -> dict[str, Any]:
    """Propozycje falowników i baterii z encji HA pogrupowanych po urządzeniu. Nic nie zapisuje.
    entities: [{"eid","device_id","device","unit"}]; cfg: obecna konfiguracja floty (tego, co już jest, nie proponujemy). own: encje falownika dodanego przez EMS (nazwa dowolna)."""
    used_inv = {i.get(k) for i in (cfg or {}).get("inverters") or [] for k in ("pv_eid", "power_eid") if i.get(k)}
    used_bat = {b.get("soc_eid") for b in (cfg or {}).get("batteries") or [] if b.get("soc_eid")}
    devices: dict[str, list[dict[str, Any]]] = {}
    for e in entities:
        obj = str(e.get("eid") or "").partition(".")[2]
        if e.get("device_id") and (own or not obj.startswith("bms_")):
            if own:                                             # HA dopisuje _2, gdy nazwa encji była już zajęta
                e = {**e, "obj": re.sub(r"_\d{1,2}$", "", obj)}
            devices.setdefault(e["device_id"], []).append(e)
    invs, bats = [], []
    for ents in devices.values():
        name = _name(ents[0].get("device"), "Urządzenie")
        pv = _pick(ents, _PV_S, _PW)
        soc = _pick(ents, _SOC_S, ("%",))
        bpow = _pick(ents, _BPOW_S, _PW)
        if pv and pv not in used_inv:
            invs.append({"name": name, "pv_eid": pv, "grid_eid": _pick(ents, _GRID_S, _PW), "load_eid": _pick(ents, _LOAD_S, _PW),
                         "temp_eid": _pick(ents, _TEMP_S, _TC, skip="batt"), "mode_eid": _pick(ents, _MODE_S, domains=("select",)),
                         "day_eid": _pick(ents, _DAY_S, _EN), "fault_eid": _pick(ents, _FAULT_S, skip="batt"), "batt_eid": bpow})
        # bateria: SOC i albo falownik na tym samym urządzeniu, albo czujnik mocy baterii (telefon i czujnik drzwi go nie mają)
        if soc and soc not in used_bat and bpow:
            bats.append({"name": f"Bateria — {name}"[:40], "soc_eid": soc, "power_eid": bpow, "temp_eid": _pick(ents, _BTEMP_S, _TC)})
    invs.sort(key=lambda x: x["name"].lower())
    bats.sort(key=lambda x: x["name"].lower())
    return {"inverters": invs[:MAX_INVERTERS], "batteries": bats[:MAX_BATTERIES]}
