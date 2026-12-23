"""„Dlaczego nie naładowało”: po każdym oknie ładowania z sieci jedno zdanie z przyczyną.

W trakcie okna zapamiętujemy, co się działo (co 30 s), a po jego końcu składamy raport: ile miało być, ile wyszło i co przeszkodziło.
Raport trafia do dziennika, na kartę „Dlaczego?” (przez dobę) i do alarmu „ładowanie z sieci poniżej celu”. Niczego nie steruje."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .const import CONF_BATTERY_CAPACITY_KWH, CONF_TARGET_SOC_CHARGE, DEFAULT_BATTERY_CAPACITY_KWH, DEFAULT_TARGET_SOC_CHARGE
from .helpers import find_eid, number_value

TOL = 3.0                # % SOC: tyle poniżej celu to jeszcze „naładowane”
EARLY_S = 180            # wyłączenie co najmniej tyle przed końcem okna = przerwane przed czasem
LATE_S = 600             # start tyle po początku okna = spóźniony
SLOW_SHARE = 0.7         # średnia moc poniżej tej części ustawionej = bateria przyjmuje wolniej
PLAN_BEFORE_S = 6 * 3600
SHOW_S = 24 * 3600       # tak długo raport widać na karcie „Dlaczego?”
TARGET_SRC = "cel ładowania osiągnięty"
LAG_S = 180              # tyle może się spóźnić odczyt falownika po komendzie wyłączenia
SOURCES = {"nadpisanie (koniec okna)": "koniec nadpisania", "nadpisanie (cel osiągnięty)": "cel nadpisania osiągnięty",
           "nadpisanie (nie ładuj z sieci)": "nadpisanie „nie ładuj z sieci”", "harmonogram STOP": "STOP innego okna"}


def _kw(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def explain(d: dict[str, Any]) -> tuple[bool, str]:
    """(czy w porządku, jedno zdanie) z tego, co zaobserwowano w oknie."""
    peak = d.get("peak")
    if peak is None:
        return False, "Nie wiem, jak poszło ładowanie: brak danych o poziomie baterii w tym oknie."
    cfg = float(d["cfg"])
    if d.get("goal") is None:                        # plan nie miał celu dla tego okna — nie zmyślamy niedoładowania
        if d["charged"]:
            soc0 = d.get("soc0")
            text = f"Naładowałem z sieci z {soc0 if soc0 is not None else peak:.0f}% do {peak:.0f}%."
        elif d.get("block"):
            text = f"Nie ładowałem z sieci: {d['block']}."
        else:
            text = "Nie ładowałem z sieci w tym oknie."
        text += " Plan nie miał dla tego okna celu."
        if d.get("plan_from"):
            return False, f"{text} Plan chciał ładować od {d['plan_from']}, czyli przed tym oknem."
        return True, text
    goal = float(d["goal"])
    reached = peak >= goal - TOL
    if not d["charged"]:
        if reached:
            return True, f"Ładowanie nie było potrzebne: bateria miała {peak:.0f}% przy celu {goal:.0f}%."
        if d.get("block"):
            return False, f"Nie ładowałem z sieci: {d['block']}."
        return False, (f"Falownik w ogóle nie włączył ładowania z sieci, bateria ma {peak:.0f}% przy celu {goal:.0f}%. "
                       "Sprawdź dziennik komend i Time of Use.")
    if reached:
        if goal < cfg - 0.5:
            return True, (f"Naładowałem do {peak:.0f}%, bo taki był cel planu na to okno. "
                          f"Więcej nie dobierałem, choć maksimum to {cfg:.0f}%.")
        return True, f"Naładowałem do {peak:.0f}%."

    soc0, set_kw = d.get("soc0"), float(d["set_kw"])
    room = None if soc0 is None else min(100.0, soc0 + float(d["hours"]) * set_kw * float(d["eff"]) / float(d["cap"]) * 100.0)
    if d.get("off_src") and d["off_src"] != TARGET_SRC and d.get("off_early_s", 0.0) > EARLY_S:
        why = f"ładowanie wyłączono o {d['off_hm']} ({SOURCES.get(d['off_src'], d['off_src'])})"
    elif d.get("moved_hm"):
        why = f"godziny tego okna zmieniono w trakcie (o {d['moved_hm']})"
    elif d.get("stall"):
        why = "falownik miał włączone ładowanie, ale bateria nie przyjmowała prądu"
    elif d.get("late_s", 0.0) > LATE_S:
        why = f"ładowanie zaczęło się dopiero o {d['first_hm']}"
    elif room is not None and room < goal - TOL:
        why = f"okno było za krótkie (przy {_kw(set_kw)} kW mieści się w nim najwyżej ok. {room:.0f}%)"
    elif d.get("limit"):
        why = "ochrona przyłącza obniżyła prąd ładowania, bo dom pobierał dużo mocy"
    elif d.get("avg_kw") is not None and d["avg_kw"] < SLOW_SHARE * set_kw:
        why = f"bateria ładowała się średnio {_kw(d['avg_kw'])} kW zamiast {_kw(set_kw)} kW"
    elif d.get("gap"):
        why = "Home Assistant nie działał pod koniec okna"
    else:
        why = "przyczyny nie udało się ustalić, sprawdź prąd ładowania z sieci w falowniku"
    text = f"Stanęło na {peak:.0f}% zamiast {goal:.0f}%: {why}."
    if d.get("plan_from"):
        text += f" Plan chciał ładować już od {d['plan_from']}."
    return False, text


def _hm(ts: float, ref: datetime) -> str:
    return dt_util.as_local(datetime.fromtimestamp(ts, tz=ref.tzinfo)).strftime("%H:%M")


def _facts(rt: Any, e: dict[str, Any], now: datetime) -> dict[str, Any]:
    try:
        cap = float(rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
        cfg = float(rt.optimizer.config.get(CONF_TARGET_SOC_CHARGE, DEFAULT_TARGET_SOC_CHARGE))
        set_kw = float(rt.optimizer._grid_chg_kw())  # noqa: SLF001 — ta sama moc, z której liczy plan
    except Exception:  # noqa: BLE001
        cap, cfg, set_kw = DEFAULT_BATTERY_CAPACITY_KWH, float(DEFAULT_TARGET_SOC_CHARGE), 5.0
    off = e.get("off") or {}
    first = e.get("first")
    return {
        "goal": e.get("goal"), "moved_hm": _hm(e["moved"], now) if e.get("moved") else None, "cfg": cfg, "soc0": e.get("soc0"), "peak": e.get("peak"), "charged": first is not None,
        "block": e.get("block"), "stall": bool(e.get("stall")), "limit": bool(e.get("limit")),
        "gap": not e.get("moved") and e["b"] - float(e.get("t") or e["b"]) > 900,
        "avg_kw": e["kws"] / e["kw_s"] if e.get("kw_s", 0.0) >= 600 else None,
        "set_kw": set_kw, "cap": max(0.1, cap), "eff": min(1.0, max(0.5, number_value(rt.hass, "cycle_efficiency", 90.0) / 100.0)),
        "hours": (e["b"] - e["a"]) / 3600.0,
        # spóźniony start stwierdzamy tylko wtedy, gdy patrzyliśmy od początku okna (nie po restarcie w połowie)
        "late_s": (first - e["a"]) if first is not None and float(e.get("born") or e["a"]) - e["a"] <= LATE_S else 0.0,
        "first_hm": _hm(first, now) if first is not None else None,
        "off_hm": _hm(off["ts"], now) if off.get("ts") else None, "off_src": off.get("src"),
        "off_early_s": e["b"] - off["ts"] if off.get("ts") else 0.0, "plan_from": e.get("plan_from"),
    }


def _plan_from(rt: Any, a: float, now: datetime, others: list[tuple[float, float]]) -> str | None:
    """Godzina, od której plan chciał ładować, jeśli była przed startem okna ustawionego w falowniku."""
    hours = (rt.state.get("grid_target_plan") or {}).get("hours")
    if not isinstance(hours, dict):
        return None
    start = int(a) // 3600 * 3600
    first = None
    while (start - 3600 >= a - PLAN_BEFORE_S and str(start - 3600) in hours      # tylko godziny przylegające do okna…
           and not any(x < start and y > start - 3600 for x, y in others)):         # …i nieobsłużone przez drugi zestaw
        start -= 3600
        first = start
    return None if first is None else _hm(first, now)


def _observe(rt: Any, e: dict[str, Any], span: tuple[float, float], now: datetime, charging: bool) -> None:
    ts = now.timestamp()
    soc = rt.soc()
    if soc is not None:
        if e.get("soc0") is None:
            e["soc0"] = soc
        e["peak"] = soc if e.get("peak") is None else max(e["peak"], soc)
    if e.get("goal") is None or charging:            # po wyłączeniu cel zostaje taki, jaki był w chwili wyłączenia
        goal = rt.grid_target(now, [span])
        if goal is not None:
            e["goal"] = goal
    if charging:
        if e.get("first") is None:
            e["first"] = ts
        elif e.get("on"):
            dt = max(0.0, min(ts - float(e["t"]), 120.0))
            try:
                kw = float((rt.coordinator.data or {}).get("battery_power")) * int(rt.battery_sign()["sign"]) / 1000.0
            except (TypeError, ValueError):
                kw = None
            if kw is not None and kw >= 0:
                e["kws"] += kw * dt
                e["kw_s"] += dt
        if not e.get("on"):
            e["dirty"] = True
        e["on"], e["off"] = True, None
        if (rt.state.get("gc_stall") or {}).get("sent"):
            e["stall"] = True
        gl = rt.state.get("grid_limit") or {}
        if not gl.get("fit") and gl.get("auto") is not None and gl.get("base") and float(gl["auto"]) < float(gl["base"]) - 1.0:
            e["limit"] = True
    else:
        if e.get("on"):
            last = rt.state.get("gc_last_off") or {}
            mine = float(last.get("ts") or 0.0) >= float(e["t"]) - LAG_S
            e["off"] = {"ts": last["ts"] if mine else ts, "src": last.get("src") if mine else "poza EMS"}
            e["on"], e["dirty"] = False, True
        if e.get("first") is None:
            block = rt.blocked_kinds().get("grid")
            if not block and not rt.day_info(now)[0]:
                block = "harmonogram jest wyłączony na ten dzień"
            if block:
                e["block"] = block
    e["t"] = ts


def _valid(e: Any) -> bool:
    return isinstance(e, dict) and all(isinstance(e.get(k), (int, float)) for k in ("a", "b", "t", "kws", "kw_s"))


def _enabled_span(rt: Any, start_key: str, stop_key: str, sw_key: str, now: datetime) -> tuple[float, float] | None:
    sw = rt.hass.states.get(find_eid(rt.hass, "switch", sw_key))
    if sw is None or sw.state != "on":
        return None
    return rt._window_span(start_key, stop_key, now)  # noqa: SLF001


def tick(rt: Any, now: datetime) -> None:
    """Obserwuje trwające okna zestawów ładowania z sieci, a po końcu okna zapisuje raport."""
    watch = rt.state.setdefault("gc_watch", {})
    for key in [k for k, v in watch.items() if not _valid(v)]:
        watch.pop(key)
    ts = now.timestamp()
    charging = bool(rt.grid_charging_on())
    for start_key, stop_key, sw_key in rt.GC_WINDOWS:
        e = watch.get(start_key)
        if e and ts >= e["b"]:
            _finish(rt, watch.pop(start_key), now)
            e = None
        span = rt._window_span(start_key, stop_key, now)  # noqa: SLF001
        inside = bool(span) and span[0] <= ts < span[1]
        if e and span and not inside:                # godziny okna zmieniono w trakcie — kończymy ocenę teraz
            e["moved"], e["b"] = ts, ts
            _finish(rt, watch.pop(start_key), now)
            continue
        if not inside:
            continue
        if not e:
            if not _enabled_span(rt, start_key, stop_key, sw_key, now):
                continue
            others = [x for w in rt.GC_WINDOWS if w[0] != start_key
                      for x in [_enabled_span(rt, *w, datetime.fromtimestamp(span[0] - 1, tz=now.tzinfo))] if x]
            e = watch[start_key] = {"a": span[0], "b": span[1], "born": ts, "t": ts, "soc0": None, "peak": None, "goal": None,
                                    "first": None, "on": False, "off": None, "kws": 0.0, "kw_s": 0.0, "dirty": True,
                                    "plan_from": _plan_from(rt, span[0], now, others)}
        e["b"] = span[1]                              # koniec okna mógł się przesunąć
        peak = e["peak"]
        _observe(rt, e, span, now, charging)
        if e.pop("dirty", False) or (e["peak"] is not None and (peak is None or e["peak"] >= peak + 1)):
            rt._save_state()  # noqa: SLF001 — żeby restart HA w trakcie okna nie zgubił przebiegu


def _finish(rt: Any, e: dict[str, Any], now: datetime) -> None:
    ok, text = explain(_facts(rt, e, now))
    rt.state["gc_report"] = {"a": e["a"], "b": e["b"], "ok": ok, "text": text}
    rt.log.add("plan", f"Ładowanie z sieci {_hm(e['a'], now)}–{_hm(e['b'], now)}: {text}", "info" if ok else "warn")
    rt._save_state()  # noqa: SLF001


def verdict(rt: Any, start_key: str, now: datetime, soc: float | None) -> tuple[bool, str] | None:
    """Ocena okna w chwili jego STOP (dla alarmu): z trwającej obserwacji albo z raportu sprzed chwili."""
    e = (rt.state.get("gc_watch") or {}).get(start_key)
    if isinstance(e, dict):
        e = dict(e)
        if soc is not None:
            e["peak"] = soc if e.get("peak") is None else max(e["peak"], soc)
        return explain(_facts(rt, e, now))
    rep = rt.state.get("gc_report") or {}
    if rep.get("text") and now.timestamp() - float(rep.get("b") or 0.0) < 300:
        return bool(rep.get("ok")), str(rep["text"])
    return None


def last_line(rt: Any, now: datetime) -> str | None:
    """Linijka na kartę „Dlaczego?” — przez dobę po oknie."""
    rep = rt.state.get("gc_report") or {}
    if not rep.get("text") or not 0 <= now.timestamp() - float(rep.get("b") or 0.0) < SHOW_S:
        return None
    return f"Ostatnie ładowanie {_hm(rep['a'], now)}–{_hm(rep['b'], now)}: {rep['text']}"
