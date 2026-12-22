"""Własne reguły tygodniowe: te same akcje co ręczne nadpisania (ładuj / nie sprzedawaj / nie ładuj), powtarzane w wybrane dni i godziny.

Z reguł powstają „okna” w tym samym formacie co nadpisania (overrides.py), więc wykonuje je ten sam kod. Ręczne nadpisanie
zawsze wygrywa z regułą, która mu przeczy. Godzina końca wcześniejsza od początku = okno przez północ (dni dotyczą początku).
Czysta logika, bez HA."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .overrides import CONFLICT, KINDS, OverrideError

MAX_RULES = 10
HORIZON_H = 48.0
DAY_NAMES = ("pn", "wt", "śr", "cz", "pt", "so", "nd")
_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(?::00)?$")
_ID = re.compile(r"^w\d{1,12}$")


def _min(v: Any) -> int | None:
    m = _HHMM.match(str(v or "").strip())
    return int(m[1]) * 60 + int(m[2]) if m else None


def clean_rule(raw: Any) -> dict[str, Any] | None:
    r = raw if isinstance(raw, dict) else {}
    kind, a, b = r.get("kind"), _min(r.get("start")), _min(r.get("end"))
    days = r.get("days")
    if not isinstance(kind, str) or kind not in KINDS or a is None or b is None or a == b or not isinstance(days, (list, tuple)):
        return None
    ds = sorted({int(d) for d in days if str(d) in ("0", "1", "2", "3", "4", "5", "6")})
    if not ds:
        return None
    out = {"id": r.get("id") if isinstance(r.get("id"), str) and _ID.match(r["id"]) else "", "kind": kind, "days": ds,
           "start": f"{a // 60:02d}:{a % 60:02d}", "end": f"{b // 60:02d}:{b % 60:02d}", "on": r.get("on", True) is not False}
    tgt = r.get("target")
    if kind == "charge" and tgt not in (None, ""):
        try:
            t = float(tgt)
        except (TypeError, ValueError):
            return None
        if not 5 <= t <= 100:
            return None
        out["target"] = t
    return out


def clean_rules(items: Any) -> list[dict[str, Any]]:
    out = [c for c in (clean_rule(x) for x in (items if isinstance(items, list) else [])) if c and c["id"]]
    return out[:MAX_RULES]


def _week_spans(rule: dict[str, Any]) -> list[tuple[int, int]]:
    """Okna reguły jako minuty tygodnia (przez koniec tygodnia dzielone na dwa)."""
    a, b = _min(rule["start"]), _min(rule["end"])
    length = (b - a) % 1440
    out = []
    for d in rule["days"]:
        s = d * 1440 + a
        e = s + length
        out += [(s, e)] if e <= 10080 else [(s, 10080), (0, e - 10080)]
    return out


def conflicts(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Czy dwie reguły każą w tym samym czasie robić rzeczy sprzeczne albo dwa razy to samo."""
    if b["kind"] not in CONFLICT[a["kind"]]:
        return False
    return any(s1 < e2 and s2 < e1 for s1, e1 in _week_spans(a) for s2, e2 in _week_spans(b))


def save(rules: list[dict], raw: Any, now_ts: float) -> list[dict]:
    """Dodaje regułę (bez id) albo zmienia istniejącą; zgłasza OverrideError przy błędnych danych lub kolizji."""
    rule = clean_rule(raw)
    if rule is None:
        raise OverrideError("reguła: wybierz akcję, dni i różne godziny od–do (cel SOC 5–100%)")
    rules = clean_rules(rules)
    if rule["id"] and not any(r["id"] == rule["id"] for r in rules):
        raise OverrideError("nie ma takiej reguły")
    others = [r for r in rules if r["id"] != rule["id"]]
    if rule["on"]:
        for r in others:
            if r["on"] and conflicts(rule, r):
                raise OverrideError(f"koliduje z regułą „{describe(r)}”")
    if not rule["id"]:
        if len(rules) >= MAX_RULES:
            raise OverrideError(f"najwyżej {MAX_RULES} reguł — usuń którąś")
        n = int(now_ts)
        while any(r["id"] == f"w{n}" for r in rules):
            n += 1
        rule["id"] = f"w{n}"
        return others + [rule]
    return [rule if r["id"] == rule["id"] else r for r in rules]


def describe(rule: dict[str, Any]) -> str:
    ds = rule["days"]
    if ds == list(range(7)):
        days = "codziennie"
    elif len(ds) > 2 and ds == list(range(ds[0], ds[-1] + 1)):
        days = f"{DAY_NAMES[ds[0]]}–{DAY_NAMES[ds[-1]]}"
    else:
        days = ", ".join(DAY_NAMES[d] for d in ds)
    tgt = f" do {rule['target']:.0f}%" if rule.get("target") else ""
    return f"{KINDS[rule['kind']]}{tgt}, {days} {rule['start']}–{rule['end']}"


def windows(rules: list[dict], now: datetime) -> list[dict[str, Any]]:
    """Okna trwające albo zaczynające się w najbliższych 48 h, w formacie nadpisań (z `rule` = id reguły)."""
    now_ts = now.timestamp()
    out = []
    for r in clean_rules(rules):
        if not r["on"]:
            continue
        a, b = _min(r["start"]), _min(r["end"])
        for off in range(-1, 3):
            d = now.date() + timedelta(days=off)
            if d.weekday() not in r["days"]:
                continue
            start = datetime(d.year, d.month, d.day, a // 60, a % 60, tzinfo=now.tzinfo)
            d1 = d + timedelta(days=1 if b <= a else 0)
            end = datetime(d1.year, d1.month, d1.day, b // 60, b % 60, tzinfo=now.tzinfo)
            if end.timestamp() <= now_ts or start.timestamp() > now_ts + HORIZON_H * 3600:
                continue
            item = {"id": f"{r['id']}-{d.isoformat()}", "rule": r["id"], "kind": r["kind"],
                    "start": start.timestamp(), "end": end.timestamp()}
            if r.get("target"):
                item["target"] = r["target"]
            out.append(item)
    return sorted(out, key=lambda o: o["start"])


def merge(manual: list[dict], rule_windows: list[dict]) -> list[dict]:
    """Ręczne nadpisania + okna reguł; okno reguły sprzeczne z ręcznym (i nakładające się) jest pomijane."""
    keep = [w for w in rule_windows if not any(
        m.get("kind") in CONFLICT[w["kind"]] and float(m["start"]) < w["end"] and w["start"] < float(m["end"]) for m in manual)]
    return sorted(manual + keep, key=lambda o: float(o["start"]))
