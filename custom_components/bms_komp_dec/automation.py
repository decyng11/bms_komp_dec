"""Codzienna propozycja harmonogramu i tryb automatycznego stosowania (funkcja 6)."""
from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import inbox
from .const import TIMES
from .helpers import find_eid, number_value, state_str, switch_on

_LOGGER = logging.getLogger(__name__)

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
VALID_TIME_KEYS = {k for k, _ in TIMES}

# (start, stop) — dla sprzedaży i blokady PV start < stop; ładowanie z sieci może przechodzić przez północ
CROSS_MIDNIGHT_OK = {"start_grid_charge", "start_grid_charge_2"}
PAIRS = [
    ("bateria_sprzedaz_start", "bateria_sprzedaz_stop"),
    ("bateria_sprzedaz_start_2", "bateria_sprzedaz_stop_2"),
    ("start_grid_charge", "stop_grid_charge"),
    ("start_grid_charge_2", "stop_grid_charge_2"),
    ("pv_export_start", "pv_export_stop"),
]


# przełącznik zestawu, bez którego okno (godziny Start/Stop) nigdy nie zadziała
SET_SWITCH = {
    "start_grid_charge": "ladowanie_z_sieci_1", "stop_grid_charge": "ladowanie_z_sieci_1",
    "start_grid_charge_2": "ladowanie_z_sieci_2", "stop_grid_charge_2": "ladowanie_z_sieci_2",
    "bateria_sprzedaz_start": "bateria_sprzedaz_1", "bateria_sprzedaz_stop": "bateria_sprzedaz_1",
    "bateria_sprzedaz_start_2": "bateria_sprzedaz_2", "bateria_sprzedaz_stop_2": "bateria_sprzedaz_2",
}
SALE_SWITCHES = {"bateria_sprzedaz_1", "bateria_sprzedaz_2"}
SET_TIMES = {
    "ladowanie_z_sieci_1": ("start_grid_charge", "stop_grid_charge"),
    "ladowanie_z_sieci_2": ("start_grid_charge_2", "stop_grid_charge_2"),
    "bateria_sprzedaz_1": ("bateria_sprzedaz_start", "bateria_sprzedaz_stop"),
    "bateria_sprzedaz_2": ("bateria_sprzedaz_start_2", "bateria_sprzedaz_stop_2"),
}


async def async_enable_sets(runtime, hass: HomeAssistant, keys) -> list[str]:
    """Włącza przełączniki zestawów, których godziny właśnie zapisano — bez tego okno nigdy nie wystartuje.

    Sprzedaż z baterii włączamy TYLKO, gdy nie ma zakazu sprzedaży (import z sieci, bilans arbitrażu: bateria
    naładowana więcej niż wyprodukowało PV, tryb burzowy). Samo włączenie niczego nie uruchamia — każdy start sprzedaży
    i tak przechodzi te same blokady w czasie wykonania."""
    out: list[str] = []
    if not switch_on(hass, "auto_enable_sets", True):
        return out                                     # użytkownik woli włączać zestawy ręcznie
    done = runtime.state.setdefault("auto_enabled", [])
    for sw_key in sorted({SET_SWITCH[k] for k in keys if k in SET_SWITCH}):
        eid = find_eid(hass, "switch", sw_key)
        st = hass.states.get(eid)
        if st is None or st.state == "on":
            continue
        k1, k2 = SET_TIMES[sw_key]
        t1, t2 = _current(hass, k1), _current(hass, k2)
        if not t1 or not t2 or "00:00" in (t1, t2) or t1 == t2:
            continue                                   # okno niepełne — nie ma czego włączać
        label = st.attributes.get("friendly_name") or sw_key
        if sw_key in SALE_SWITCHES:
            why = runtime.sell_block_reason(strict_grid=False)
            if why:
                runtime.log.add("auto", f"Nie włączam „{label}”: zakaz sprzedaży — {why}", "warn")
                continue
        try:
            await hass.services.async_call("switch", "turn_on", {"entity_id": eid}, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS: nie udało się włączyć %s: %s", eid, err)
            continue
        was_disabled = list(runtime.state.get("auto_disabled") or [])
        if sw_key in was_disabled:        # wyłączył go wcześniej sam EMS (plan pomijał sprzedaż) — to nie jest „włączone przez auto-stosowanie”
            runtime.state["auto_disabled"] = [x for x in was_disabled if x != sw_key]
        elif sw_key not in done:
            done.append(sw_key)
        out.append(sw_key)
        runtime.log.add("auto", f"Włączono „{label}” ({t1}–{t2}) — bez tego okno by nie wystartowało", "ok")
    if out:
        runtime._save_state()  # noqa: SLF001
    return out


async def async_sync_sale_sets(runtime, hass: HomeAssistant, proposals: dict[str, Any]) -> list[str]:
    """Plan pomija sprzedaż (np. nieopłacalna przy małym PV, zakaz arbitrażu) → wyłącz włączony zestaw sprzedaży,
    żeby stare godziny nie wykonały sprzedaży, której plan nie przewiduje. Zapamiętuje wyłączone zestawy,
    by włączyć je z powrotem, gdy plan znów zaproponuje sprzedaż. Pomija propozycje o niskiej pewności (brak danych)."""
    off: list[str] = []
    done = runtime.state.setdefault("auto_disabled", [])
    for sw_key in sorted(SALE_SWITCHES):
        k1, k2 = SET_TIMES[sw_key]
        p1, p2 = proposals.get(k1), proposals.get(k2)
        if not isinstance(p1, dict) or not isinstance(p2, dict) or not (p1.get("skip") and p2.get("skip")):
            continue
        if p1.get("confidence") == "low":
            continue
        eid = find_eid(hass, "switch", sw_key)
        st = hass.states.get(eid)
        label = (st.attributes.get("friendly_name") if st is not None else None) or sw_key
        why = str(p1.get("reason") or "").replace("Pomiń — ", "")[:220]
        if st is not None and st.state == "on":
            try:
                await hass.services.async_call("switch", "turn_off", {"entity_id": eid}, blocking=True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("EMS: nie udało się wyłączyć %s: %s", eid, err)
                continue
            if sw_key not in done:
                done.append(sw_key)
            off.append(sw_key)
            runtime.log.add("auto", f"Wyłączono „{label}”: plan nie przewiduje sprzedaży — {why}", "warn")
        # wyzeruj okno (stop = start), żeby w falowniku nie wisiały stare godziny sprzedaży
        t1, t2 = _current(hass, k1), _current(hass, k2)
        if t1 and t2 and t1 != t2 and t1 != "00:00":
            n, _err = await apply_times(hass, {k2: t1})
            if n:
                runtime.state.setdefault("zeroed", {})[k2] = t2      # do cofnięcia
                runtime._save_state()  # noqa: SLF001
                runtime.log.add("auto", f"Wyzerowano okno sprzedaży „{label}” ({t1}–{t2} → {t1}–{t1}): brak propozycji", "info")
    if off:
        runtime._save_state()  # noqa: SLF001
    return off


# --- auto-stosowanie z planu na żywo (okna ładowania z sieci) ---------------------------------------------------
LIVE_KEYS = ("start_grid_charge", "stop_grid_charge", "start_grid_charge_2", "stop_grid_charge_2")
LIVE_PAIRS = (("start_grid_charge", "stop_grid_charge"), ("start_grid_charge_2", "stop_grid_charge_2"))
LIVE_STABLE_S = 600        # propozycja musi się utrzymać tyle czasu bez zmiany (plan potrafi „przeskakiwać” 11:00↔12:00)
LIVE_RETRY_S = 6 * 3600   # ta sama propozycja odrzucona przez zabezpieczenie: kolejna próba po 6 h
LIVE_COOLDOWN_S = 1800     # i nie częściej niż co 30 min
LIVE_NEAR_START_MIN = 10   # nie ruszamy okna, które zaczyna się za chwilę
DAY_FIX_HOUR = 8           # jedyna poprawka planu w ciągu dnia
DAY_LOCK_HOUR = 23         # „Plan dnia zamrożony”: okna zmieniamy tylko w tej godzinie (plan na następny dzień)


async def _disarm_skipped_grid_sets(runtime, hass: HomeAssistant, props: dict[str, Any]) -> list[str]:
    """Plan pomija okno ładowania z sieci, a zestaw włączył wcześniej sam EMS → wyłącz go, żeby okno o starych godzinach
    nie ładowało wbrew planowi. Zestawów włączonych ręcznie nie ruszamy; nie ruszamy też niczego w trakcie ładowania."""
    out: list[str] = []
    mine = list(runtime.state.get("auto_enabled") or [])
    if not mine or runtime.grid_charging_on():
        return out
    for k1, k2 in LIVE_PAIRS:
        sw_key = SET_SWITCH[k1]
        p1, p2 = props.get(k1), props.get(k2)
        if sw_key not in mine or not isinstance(p1, dict) or not isinstance(p2, dict):
            continue
        if not (p1.get("skip") and p2.get("skip")) or p1.get("confidence") == "low":
            continue
        eid = find_eid(hass, "switch", sw_key)
        st = hass.states.get(eid)
        if st is None or st.state != "on":
            continue
        try:
            await hass.services.async_call("switch", "turn_off", {"entity_id": eid}, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS: nie udało się wyłączyć %s: %s", eid, err)
            continue
        runtime.state["auto_enabled"] = [x for x in runtime.state.get("auto_enabled") or [] if x != sw_key]
        why = str(p1.get("reason") or "").replace("Pomiń — ", "")[:200]
        runtime.log.add("auto", f"Wyłączono „{st.attributes.get('friendly_name') or sw_key}” (włączony wcześniej przez EMS): "
                                f"plan pomija to okno — {why}", "info")
        out.append(sw_key)
    if out:
        runtime._save_state()  # noqa: SLF001
    return out


async def async_live_apply(runtime, hass: HomeAssistant, plan: dict[str, Any] | None, now=None) -> dict[str, Any] | None:
    """Auto-stosowanie propozycji okien ładowania z sieci z planu na żywo, a nie tylko raz dziennie o 16:00.

    Bez tego propozycja, która pojawia się w ciągu doby (nowa prognoza, nowy dzień), czekała do 16:00.
    Zabezpieczenia: włączone auto-stosowanie (i nie tryb podglądu), propozycja stabilna ≥ 10 min, ≥ 30 min od poprzedniego
    zastosowania, nie ruszamy okna zaczynającego się za < 10 min; dalej standardowe zabezpieczenia async_auto_apply
    (trwa ładowanie/sprzedaż, limit przesunięcia, spójność par, odrzucone propozycje, niska pewność)."""
    if not switch_on(hass, "auto_apply", False) or switch_on(hass, "auto_apply_dry_run", False):
        return None
    props = (plan or {}).get("proposals") or {}
    now = now or dt_util.now()
    ts = now.timestamp()
    force = False
    if switch_on(hass, "day_lock", True):
        loc0 = dt_util.as_local(now)
        dl = runtime.state.setdefault("day_lock", {})
        slot = "done" if loc0.hour == DAY_LOCK_HOUR else ("done_am" if loc0.hour == DAY_FIX_HOUR else None)
        if slot is None:
            return None                                   # w ciągu dnia nic nie przestawiamy
        if dl.get(slot) == loc0.date().isoformat():
            return None                                   # ten termin (23:00 / poprawka 8:00) już wykorzystany
        force = slot
    # okno ładowania zgodne z planem, ale zestaw wyłączony (np. STOP wyłączył go po poprzednim oknie) → włącz.
    # Plan starszy niż ostatni STOP tego okna opisuje okno, które właśnie się skończyło — czekamy na świeży plan.
    gen = dt_util.parse_datetime(str((plan or {}).get("generated_at") or "")) if plan else None
    fresh = []
    for pair in LIVE_PAIRS:
        fired = (getattr(runtime, "fired", None) or {}).get(pair[1])
        if fired is not None and (gen is None or fired >= gen):
            continue
        fresh.append(pair)
    arm = _plan_window_keys(runtime, hass, props, fresh)
    if arm:
        await async_enable_sets(runtime, hass, arm)
    await _disarm_skipped_grid_sets(runtime, hass, props)
    loc = dt_util.as_local(now)
    cur_min = loc.hour * 60 + loc.minute
    wanted: dict[str, Any] = {}
    near: dict[str, Any] = {}
    for start_k, stop_k in LIVE_PAIRS:
        pair = [props.get(start_k), props.get(stop_k)]
        if not all(isinstance(p, dict) for p in pair):
            continue
        if any(p.get("skip") or not p.get("proposed") or p.get("confidence") == "low" for p in pair):
            continue
        if all(p.get("proposed") == _current(hass, k) for p, k in zip(pair, (start_k, stop_k))):
            continue
        if any(inbox.is_rejected(runtime.state, k, p.get("proposed")) for p, k in zip(pair, (start_k, stop_k))):
            continue
        cs = _minutes(_current(hass, start_k))
        if cs is not None and 0 < (cs - cur_min) % 1440 <= LIVE_NEAR_START_MIN:
            near.update({start_k: pair[0], stop_k: pair[1]})
            continue
        wanted[start_k], wanted[stop_k] = pair
    sig = {k: str(p.get("proposed")) for k, p in wanted.items()}
    mem = runtime.state.get("live_apply") or {}
    if near:
        _remember_auto_skip(runtime, {k: ("okno zaczyna się za mniej niż 10 min — nie zmieniam go w ostatniej chwili", p.get("proposed"))
                                      for k, p in near.items()}, kind="wait")
    if force:
        return await _day_lock_apply(runtime, hass, wanted, sig, now, force)
    if not sig:
        if mem.get("sig"):
            runtime.state["live_apply"] = {"last": mem.get("last", 0)}
        return None
    def _wait(txt: str) -> None:
        _remember_auto_skip(runtime, {k: (txt, p.get("proposed")) for k, p in wanted.items()}, kind="wait")

    if mem.get("sig") != sig:
        runtime.state["live_apply"] = {"sig": sig, "since": ts, "last": mem.get("last", 0)}
        _wait("czekam, aż propozycja utrzyma się 30 min bez zmian — wtedy zastosuję ją sama")
        return None
    if ts - float(mem.get("since", ts)) < LIVE_STABLE_S:
        _wait("czekam, aż propozycja utrzyma się 30 min bez zmian — wtedy zastosuję ją sama")
        return None
    if ts - float(mem.get("last", 0)) < LIVE_COOLDOWN_S:
        _wait("poprzednia zmiana była mniej niż godzinę temu — zastosuję po przerwie")
        return None
    runtime.log.add("auto", "Auto-stosowanie z planu na żywo (propozycja stabilna ≥ 10 min): "
                    + ", ".join(f"{k} → {v}" for k, v in sig.items()), "info")
    res = await async_auto_apply(runtime, hass, {"proposals": wanted}, source="live")
    if res.get("applied"):
        runtime.state["live_apply"] = {"last": ts}             # odstęp 1 h liczymy tylko od faktycznej zmiany
    else:
        # nic nie zapisano: gdy system był zajęty (trwa ładowanie/sprzedaż) — ponów za 30 min; gdy propozycję odrzuciło
        # zabezpieczenie (np. limit przesunięcia) — nie powtarzaj tej samej próby i wpisu w dzienniku częściej niż co 6 h
        busy = any(str(x).startswith("Auto-stosowanie wstrzymane") for x in res.get("skipped") or [])
        runtime.state["live_apply"] = {"sig": sig, "since": ts if busy else ts + LIVE_RETRY_S - LIVE_STABLE_S,
                                       "last": mem.get("last", 0)}
    return res


async def _day_lock_apply(runtime, hass: HomeAssistant, wanted: dict[str, Any], sig: dict[str, str], now, slot: str = "done") -> dict[str, Any] | None:
    """Plan dnia zamrożony: zastosowanie planu na następny dzień o 23:00 (bez czekania na stabilność i przerwę).
    Zajęty system (trwa ładowanie/sprzedaż) → ponawiamy w kolejnych tickach do 23:59; potem zostają dotychczasowe okna."""
    loc = dt_util.as_local(now)
    dl = runtime.state.setdefault("day_lock", {})
    iso = loc.date().isoformat()
    what = "plan na jutro o 23:00" if slot == "done" else "poprawka planu o 8:00"
    if not sig:
        dl[slot] = iso
        runtime.log.add("auto", f"Plan dnia zamrożony: {what} — bez zmian okien", "info")
        runtime._save_state()  # noqa: SLF001
        return None
    runtime.log.add("auto", f"Plan dnia zamrożony: {what} — " + ", ".join(f"{k} → {v}" for k, v in sig.items()), "info")
    res = await async_auto_apply(runtime, hass, {"proposals": wanted}, source="nightly")
    busy = any(str(x).startswith("Auto-stosowanie wstrzymane") for x in res.get("skipped") or [])
    if res.get("applied") or not busy or loc.minute >= 55:
        dl[slot] = iso
        if busy and not res.get("applied"):
            runtime.log.add("auto", "Plan dnia zamrożony: system był zajęty do końca godziny — zostają dotychczasowe okna", "warn")
        runtime._save_state()  # noqa: SLF001
    return res


SET_OFF_NOTIFY_MIN = 90


async def async_notify_sets_off(runtime, hass: HomeAssistant, plan: dict[str, Any] | None, now=None) -> list[str]:
    """Plan przewiduje okno w ciągu 90 min, a zestaw jest wyłączony → powiadomienie (raz na okno). Zwraca zgłoszone zestawy."""
    props = (plan or {}).get("proposals") or {}
    loc = dt_util.as_local(now or dt_util.now())
    cur_min = loc.hour * 60 + loc.minute
    out: list[str] = []
    for k1, k2 in [p for p in PAIRS if p[0] in SET_SWITCH]:
        p1, p2 = props.get(k1), props.get(k2)
        if not isinstance(p1, dict) or not isinstance(p2, dict):
            continue
        if any(p.get("skip") or not p.get("proposed") or p.get("confidence") == "low" for p in (p1, p2)):
            continue
        s_m = _minutes(str(p1.get("proposed")))
        if s_m is None or not 0 < (s_m - cur_min) % 1440 <= SET_OFF_NOTIFY_MIN:
            continue
        sw_key = SET_SWITCH[k1]
        st = hass.states.get(find_eid(hass, "switch", sw_key))
        if st is None or st.state == "on":
            continue
        if sw_key in SALE_SWITCHES and runtime.sell_block_reason(strict_grid=False):
            continue                                   # sprzedaż i tak jest zakazana — nie ma o czym przypominać
        label = st.attributes.get("friendly_name") or sw_key
        same = p1.get("proposed") == _current(hass, k1) and p2.get("proposed") == _current(hass, k2)
        nkey = f"set_off:{sw_key}:{loc.date().isoformat()}:{p1.get('proposed')}"
        seen = getattr(runtime, "_set_off_seen", None)
        if seen is None:
            seen = runtime._set_off_seen = set()  # noqa: SLF001
        if nkey in seen:
            continue                                   # raz na okno (także gdy powiadomienie jest wyłączone w konfiguratorze)
        if len(seen) > 40:
            seen.clear()
        seen.add(nkey)
        hint = "Włącz przełącznik zestawu" if same else "Zatwierdź propozycję godzin (dzwonek 🔔) i włącz przełącznik zestawu"
        try:
            await runtime.monitor.notifier.send(
                "set_off", "⚠️ EMS: zestaw potrzebny w planie jest wyłączony",
                f"Plan przewiduje okno {p1.get('proposed')}–{p2.get('proposed')} („{label}”), a zestaw jest wyłączony — "
                f"okno nie wystartuje. {hint}.", key=nkey, level="warn")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: powiadomienie o wyłączonym zestawie nieudane: %s", err)
        out.append(sw_key)
    return out


GUARD_LEAD_MIN = 120      # Straż poranka: tyle minut przed startem wymaganego okna sprawdzamy, czy godziny są ustawione


def morning_guard_issues(runtime, hass: HomeAssistant, plan: dict[str, Any] | None, now=None) -> list[dict[str, Any]]:
    """Wymagane przez plan okna ładowania z sieci, które zaczynają się w ciągu GUARD_LEAD_MIN (albo już trwają według planu),
    a godziny w falowniku NIE są takie jak w planie. Bez odrzuconych w panelu propozycji (to decyzja użytkownika).

    To siatka bezpieczeństwa dla przypadku, gdy auto-stosowanie z jakiegoś powodu nie przeszło (limit, trwająca operacja,
    wyłączone) i nikt nie zatwierdził propozycji ręcznie — bez okna bateria może nie wystarczyć do rana."""
    props = (plan or {}).get("proposals") or {}
    loc = dt_util.as_local(now or dt_util.now())
    cur_min = loc.hour * 60 + loc.minute
    out: list[dict[str, Any]] = []
    for k1, k2 in LIVE_PAIRS:
        p1, p2 = props.get(k1), props.get(k2)
        if not isinstance(p1, dict) or not isinstance(p2, dict):
            continue
        if any(p.get("skip") or not p.get("proposed") or not p.get("required") or p.get("confidence") == "low" for p in (p1, p2)):
            continue
        s_m, e_m = _minutes(str(p1["proposed"])), _minutes(str(p2["proposed"]))
        if s_m is None or e_m is None or s_m == e_m:
            continue
        until = (s_m - cur_min) % 1440
        inside = (cur_min - s_m) % 1440 < (e_m - s_m) % 1440
        if not (0 < until <= GUARD_LEAD_MIN or inside):
            continue
        if p1["proposed"] == _current(hass, k1) and p2["proposed"] == _current(hass, k2):
            continue
        cs_m, ce_m = _minutes(str(_current(hass, k1) or "")), _minutes(str(_current(hass, k2) or ""))
        if cs_m is not None and ce_m is not None and cs_m != ce_m and \
                (s_m - cs_m) % 1440 + (e_m - s_m) % 1440 <= (ce_m - cs_m) % 1440:
            continue                                         # okno w falowniku w całości obejmuje okno z planu — nic nie brakuje
        if any(inbox.is_rejected(runtime.state, k, p["proposed"]) for k, p in ((k1, p1), (k2, p2))):
            continue
        rec = (runtime.state.get("auto_skip") or {}).get(k1) or (runtime.state.get("auto_skip") or {}).get(k2) or {}
        out.append({"start_key": k1, "stop_key": k2, "start": p1["proposed"], "stop": p2["proposed"],
                    "current": (_current(hass, k1), _current(hass, k2)), "in_window": bool(inside and not 0 < until <= GUARD_LEAD_MIN),
                    "minutes_to_start": until if 0 < until <= GUARD_LEAD_MIN else 0, "why": rec.get("why")})
    return out


async def async_morning_guard(runtime, hass: HomeAssistant, plan: dict[str, Any] | None, now=None) -> list[str]:
    """Straż poranka: powiadomienie (raz na okno), gdy wymagane okno ładowania nocnego nie jest ustawione. Zwraca klucze startów."""
    loc = dt_util.as_local(now or dt_util.now())
    sent: list[str] = []
    for it in morning_guard_issues(runtime, hass, plan, now):
        nkey = f"morning_guard:{loc.date().isoformat()}:{it['start_key']}:{it['start']}"
        seen = getattr(runtime, "_guard_seen", None)
        if seen is None:
            seen = runtime._guard_seen = set()  # noqa: SLF001
        if nkey in seen:
            continue
        if len(seen) > 40:
            seen.clear()
        seen.add(nkey)
        cs, ce = it["current"]
        when = "okno już trwa" if it["in_window"] else f"start za {it['minutes_to_start']} min"
        auto = switch_on(hass, "auto_apply", False)
        hint = ("Auto-stosowanie nic nie zmieniło" + (f" ({it['why']})" if it.get("why") else "")
                + ". Zatwierdź w panelu: 🔔 → „Do decyzji”.") if auto else \
            "Zatwierdź w panelu: 🔔 → „Do decyzji” (albo włącz automatyczne stosowanie)."
        msg = (f"Plan chce ładować z sieci {it['start']}–{it['stop']} ({when}), a falownik ma {cs or '—'}–{ce or '—'}. "
               f"Bez tego bateria może nie wystarczyć do rana.\n{hint}")
        runtime.log.add("auto", f"Straż poranka: wymagane okno {it['start']}–{it['stop']} nie jest ustawione (w falowniku {cs}–{ce})", "warn")
        try:
            await runtime.monitor.notifier.send("morning_guard", "⚠️ EMS: ustaw okno ładowania nocnego", msg,
                                                key=nkey, level="warn")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: powiadomienie straży poranka nieudane: %s", err)
        sent.append(it["start_key"])
    return sent


def _plan_window_keys(runtime, hass: HomeAssistant, proposals: dict[str, Any], pairs=None) -> set[str]:
    """Klucze godzin okien, które plan przewiduje i które są już ustawione tak jak w planie (bieżące = proponowane).
    Zestaw takiego okna trzeba włączyć, nawet gdy godzin nie trzeba zmieniać — przy wyłączonym „Harmonogramie cyklicznym”
    STOP wyłącza zestaw po każdym oknie, więc bez tego kolejne okno o tych samych godzinach by nie wystartowało."""
    out: set[str] = set()
    for k1, k2 in (pairs or [p for p in PAIRS if p[0] in SET_SWITCH]):
        p1, p2 = proposals.get(k1), proposals.get(k2)
        if not isinstance(p1, dict) or not isinstance(p2, dict):
            continue
        if any(p.get("skip") or not p.get("proposed") or p.get("confidence") == "low" for p in (p1, p2)):
            continue
        if p1.get("proposed") != _current(hass, k1) or p2.get("proposed") != _current(hass, k2):
            continue
        if inbox.is_rejected(runtime.state, k1, p1.get("proposed")) or inbox.is_rejected(runtime.state, k2, p2.get("proposed")):
            continue
        out.update((k1, k2))
    return out


def _plan_confirmed_keys(runtime, proposals: dict[str, Any]) -> set[str]:
    """Klucze godzin zestawów sprzedaży wyłączonych przez EMS, dla których plan znów proponuje sprzedaż (bez zmiany godzin)."""
    out: set[str] = set()
    for sw_key in runtime.state.get("auto_disabled") or []:
        k1, k2 = SET_TIMES.get(sw_key, (None, None))
        p1, p2 = proposals.get(k1), proposals.get(k2)
        if isinstance(p1, dict) and isinstance(p2, dict) and not p1.get("skip") and not p2.get("skip") and p1.get("proposed") and p2.get("proposed"):
            out.update((k1, k2))
    return out


_PAIR_OF = {k: p for p in PAIRS for k in p}


def _window_empty(hass: HomeAssistant, key: str) -> bool:
    """Okno, do którego należy klucz, jest puste: start = stop albo któraś godzina nieustawiona (00:00)."""
    pair = _PAIR_OF.get(key)
    if not pair:
        return False
    t1, t2 = _current(hass, pair[0]), _current(hass, pair[1])
    return not t1 or not t2 or t1 == t2 or "00:00" in (t1, t2)


def _minutes(hm: str | None) -> int | None:
    if not hm or not TIME_RE.match(hm[:5]):
        return None
    return int(hm[:2]) * 60 + int(hm[3:5])


def _remember_auto_skip(runtime, why: dict[str, tuple[str, Any]], clear: set[str] | frozenset = frozenset(), kind: str = "skip") -> None:
    """Zapamiętuje, DLACZEGO auto-stosowanie nie zmieniło danej godziny (klucz → {kind, why, prop, at}); panel pokazuje to w karcie
    propozycji w „Do decyzji”. Wcześniej powód był tylko w dzienniku i w powiadomieniu o propozycji, więc propozycja, która wisiała
    mimo włączonego auto-stosowania, wyglądała jak „nie działa” bez żadnej wskazówki. `clear` — klucze zastosowane albo już zgodne."""
    store = runtime.state.get("auto_skip")
    if not isinstance(store, dict):
        store = runtime.state["auto_skip"] = {}
    changed = False
    for k in clear:
        if store.pop(k, None) is not None:
            changed = True
    for k, (txt, prop) in why.items():
        old = store.get(k) or {}
        if kind == "wait" and old.get("kind") == "skip" and old.get("prop") == str(prop):
            continue                       # konkretny powód odmowy nie ustępuje ogólnemu „czekam” w czasie przerwy między próbami
        rec = {"kind": kind, "why": str(txt), "prop": str(prop), "at": dt_util.now().isoformat(timespec="seconds")}
        if (old.get("kind"), old.get("why"), old.get("prop")) != (rec["kind"], rec["why"], rec["prop"]):
            changed = True
        store[k] = rec
    if changed and kind == "skip":
        runtime._save_state()  # noqa: SLF001


AUTO_HIST_MAX = 20


def _auto_hist_add(runtime, src: str, *, applied: dict[str, str] | None = None, would: dict[str, str] | None = None,
                   why: dict[str, tuple[str, Any]] | None = None, busy: list[str] | None = None) -> None:
    """Dopisuje próbę auto-stosowania do historii (ostatnie 20) — pokazywana w Ustawienia → Autotest oraz w raporcie
    diagnostycznym. Zapisujemy tylko próby, w których coś było do zrobienia (zastosowano, pominięto albo wstrzymano)."""
    if not (applied or would or why or busy):
        return
    hist = runtime.state.get("auto_hist")
    if not isinstance(hist, list):
        hist = runtime.state["auto_hist"] = []
    rec: dict[str, Any] = {"at": dt_util.now().isoformat(timespec="seconds"), "src": src}
    if applied:
        rec["applied"] = dict(applied)
    if would:
        rec["would"] = dict(would)
    if why:
        rec["why"] = {k: str(v[0])[:160] for k, v in why.items()}
    if busy:
        rec["busy"] = list(busy)
    hist.append(rec)
    del hist[:-AUTO_HIST_MAX]


def _shift_hours(cur_m: int, new_m: int) -> float:
    """Odległość między dwiema porami doby w godzinach, krótszą drogą przez północ (23:00 → 01:00 to 2 h, nie 22 h).
    Godziny okien to pory doby, więc liczenie „na prostej” zawyżało przesunięcie okien nocnych do ~22 h, a suwak limitu
    kończy się na 12 h — takie okno nigdy nie przechodziło zabezpieczenia."""
    d = abs(int(new_m) - int(cur_m)) % 1440
    return min(d, 1440 - d) / 60.0


async def apply_times(hass: HomeAssistant, times: dict[str, Any]) -> tuple[int, list[str]]:
    """Zapisuje godziny do encji time.bms_*. Zwraca (zastosowane, pominięte)."""
    applied = 0
    skipped: list[str] = []
    if not isinstance(times, dict):
        return 0, ["times nie jest słownikiem"]
    for key, val in times.items():
        if key not in VALID_TIME_KEYS:
            skipped.append(f"{key}: nieznany klucz")
            continue
        if not isinstance(val, str) or not TIME_RE.match(val):
            skipped.append(f"{key}: zły format ({val})")
            continue
        eid = find_eid(hass, "time", key)
        if not hass.states.get(eid):
            skipped.append(f"{key}: brak encji")
            continue
        try:
            await hass.services.async_call(
                "time", "set_value", {"entity_id": eid, "time": val + ":00"}, blocking=True)
            applied += 1
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS apply: błąd %s: %s", eid, err)
            skipped.append(f"{key}: {err}")
    return applied, skipped


def _current(hass: HomeAssistant, key: str) -> str | None:
    raw = state_str(hass, find_eid(hass, "time", key))
    return raw[:5] if raw else None


async def async_auto_apply(runtime, hass: HomeAssistant, result: dict[str, Any],
                           dry_run: bool | None = None, source: str = "manual") -> dict[str, Any]:
    """Stosuje propozycje z zabezpieczeniami. Zwraca {'applied': {...}, 'skipped': [...]}.

    dry_run=True (albo włączony przełącznik „Auto-stosowanie: tylko podgląd”): przechodzi przez wszystkie
    zabezpieczenia i pokazuje, co zostałoby zmienione ('would_apply'), ale niczego nie zapisuje."""
    if dry_run is None:
        dry_run = switch_on(hass, "auto_apply_dry_run", False)
    log = runtime.log
    proposals = result.get("proposals") or {}
    skipped: list[str] = []

    # „Ignoruj plan” (4/8/12/24 h): automaty niczego nie zmieniają; ręczne zastosowanie przez użytkownika nadal działa.
    if source != "manual":
        paused = runtime.plan_pause_until() if hasattr(runtime, "plan_pause_until") else None
        if paused:
            return {"applied": {}, "skipped": [f"Plan ignorowany do {runtime._hm(paused)}"], "paused": True}

    # Zabezpieczenie 1: nie zmieniamy harmonogramu, gdy system właśnie coś wykonuje.
    busy = []
    if runtime.is_selling():
        busy.append("trwa sprzedaż")
    if runtime.pv_charge_blocked():
        busy.append("ładowanie PV zablokowane")
    if runtime.grid_charging_on():
        busy.append("trwa ładowanie z sieci")
    if busy:
        msg = "Auto-stosowanie wstrzymane: " + ", ".join(busy)
        log.add("auto", msg, "warn")
        pend = {k: (f"wstrzymane: {', '.join(busy)} — ponowię próbę, gdy się skończy", p.get("proposed"))
                for k, p in proposals.items()
                if k in VALID_TIME_KEYS and isinstance(p, dict) and not p.get("skip") and p.get("proposed")
                and p.get("proposed") != _current(hass, k) and not inbox.is_rejected(runtime.state, k, p.get("proposed"))}
        _remember_auto_skip(runtime, pend)
        _auto_hist_add(runtime, source, busy=busy if pend else None)
        return {"applied": {}, "skipped": [msg]}

    disabled_sets = [] if dry_run else await async_sync_sale_sets(runtime, hass, proposals)
    max_shift = number_value(hass, "auto_apply_max_shift_h", 4.0)
    wanted: dict[str, str] = {}
    why: dict[str, tuple[str, Any]] = {}          # klucz → (powód, proponowana godzina) — do wyświetlenia w panelu
    same: set[str] = set()                        # klucze już zgodne z planem
    for key, p in proposals.items():
        if key not in VALID_TIME_KEYS or not isinstance(p, dict):
            continue
        proposed = p.get("proposed")
        if p.get("skip") or not proposed or not TIME_RE.match(str(proposed)):
            continue
        cur = _current(hass, key)
        if cur == proposed:
            same.add(key)
            continue
        if inbox.is_rejected(runtime.state, key, proposed):
            skipped.append(f"{key}: propozycja odrzucona w panelu")
            continue
        if p.get("confidence") == "low":
            skipped.append(f"{key}: niska pewność propozycji")
            why[key] = ("niska pewność propozycji (za mało danych) — potwierdź ręcznie", proposed)
            continue
        cur_m, new_m = _minutes(cur), _minutes(proposed)
        # Zabezpieczenie 2: limit przesunięcia względem aktualnego ustawienia (puste okno nie ma czego „przesuwać”).
        # Dotyczy propozycji „zarobkowych”. Okno WYMAGANE przez plan (bateria nie wystarczy do rana) to zabezpieczenie,
        # a nie decyzja o zysku — jego start zależy od potrzebnej energii i zmienia się z dnia na dzień nawet o kilka godzin,
        # więc limit nie może go blokować (wtedy auto-stosowanie nigdy nie zadziałałoby dokładnie wtedy, gdy jest potrzebne).
        if (max_shift > 0 and not p.get("required") and cur_m not in (None, 0) and new_m is not None
                and not _window_empty(hass, key)):
            shift_h = _shift_hours(cur_m, new_m)
            if shift_h > max_shift:
                skipped.append(f"{key}: przesunięcie {shift_h:.1f} h > limit {max_shift:.0f} h")
                why[key] = (f"przesunięcie o {shift_h:.1f} h przekracza limit {max_shift:.0f} h — potwierdź ręcznie albo zwiększ "
                            "„Auto-stosowanie — maks. przesunięcie godzin” w Ustawieniach", proposed)
                continue
        wanted[key] = str(proposed)

    # Zabezpieczenie 3: spójność par start/stop (start < stop, obie godziny ustawione).
    final: dict[str, str] = {}
    for start_k, stop_k in PAIRS:
        if start_k not in wanted and stop_k not in wanted:
            continue
        start_v = wanted.get(start_k) or _current(hass, start_k)
        stop_v = wanted.get(stop_k) or _current(hass, stop_k)
        s_m, e_m = _minutes(start_v), _minutes(stop_v)
        crosses = start_k in CROSS_MIDNIGHT_OK
        if s_m is None or e_m is None or s_m == 0 or e_m == 0 or s_m == e_m or (s_m > e_m and not crosses):
            skipped.append(f"{start_k}/{stop_k}: niespójna para ({start_v}→{stop_v})")
            for k in (start_k, stop_k):
                if k in wanted:
                    why[k] = (f"niespójna para START/STOP ({start_v}→{stop_v}) — potwierdź ręcznie", wanted[k])
            continue
        for k in (start_k, stop_k):
            if k in wanted:
                final[k] = wanted[k]

    if not final:
        if not dry_run:
            await async_enable_sets(runtime, hass, _plan_confirmed_keys(runtime, proposals) | _plan_window_keys(runtime, hass, proposals))
        log.add("auto", "Auto-stosowanie: brak zmian do wprowadzenia"
                + (f" ({len(skipped)} pominiętych)" if skipped else ""))
        _remember_auto_skip(runtime, why, same)
        _auto_hist_add(runtime, source, why=why)
        return {"applied": {}, "skipped": skipped, "disabled_sets": disabled_sets}

    previous = {k: (_current(hass, k) or "00:00") for k in final}
    if dry_run:
        changes = ", ".join(f"{k}: {previous[k]}→{v}" for k, v in final.items())
        log.add("auto", f"Auto-stosowanie (PODGLĄD, bez zapisu) zmieniłoby {len(final)}: {changes}", "info",
                skipped=len(skipped))
        why.update({k: ("tryb „tylko podgląd” — nic nie zapisuję (wyłącz „Auto-stosowanie: tylko podgląd”)", v) for k, v in final.items()})
        _remember_auto_skip(runtime, why, same)
        _auto_hist_add(runtime, source, would=final)
        return {"applied": {}, "would_apply": final, "previous": previous, "skipped": skipped, "dry_run": True}
    applied_n, apply_skipped = await apply_times(hass, final)
    skipped.extend(apply_skipped)
    for sk in apply_skipped:
        k_, _sep, r_ = sk.partition(": ")
        if k_ in final:
            why[k_] = (f"zapis godziny nie powiódł się: {r_}", final[k_])
    _remember_auto_skip(runtime, why, same | {k for k in final if k not in why})
    _auto_hist_add(runtime, source, applied={k: v for k, v in final.items() if k not in why}, why=why)
    enabled = await async_enable_sets(runtime, hass, (set(final) if applied_n else set()) | _plan_confirmed_keys(runtime, proposals)
                                      | _plan_window_keys(runtime, hass, proposals))
    runtime.state["last_applied"] = previous
    if runtime.state.get("zeroed"):            # plan ustawił nowe godziny — stare „wyzerowane” wartości nie są już do cofnięcia
        runtime.state["zeroed"] = {k: v for k, v in runtime.state["zeroed"].items() if k not in final}
    runtime._save_state()  # noqa: SLF001
    changes = ", ".join(f"{k}: {previous[k]}→{v}" for k, v in final.items())
    if enabled:
        changes += "; włączono zestawy: " + ", ".join(enabled)
    log.add("auto", f"Auto-zastosowano {applied_n} zmian(y): {changes}", "ok", skipped=len(skipped))
    if applied_n:
        try:
            await runtime.monitor.notifier.send(
                "auto_apply", "🤖 EMS: auto-stosowanie zmieniło harmonogram",
                f"Zmieniono {applied_n}: {changes}.\nCofnięcie: usługa bms_komp_dec.undo_auto_apply lub zakładka EMS.",
                key="auto_apply", level="info")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: powiadomienie o auto-stosowaniu nieudane: %s", err)
    return {"applied": final, "skipped": skipped, "disabled_sets": disabled_sets}


async def async_undo_auto_apply(runtime, hass: HomeAssistant) -> dict[str, Any]:
    prev = {**(runtime.state.get("zeroed") or {}), **(runtime.state.get("last_applied") or {})}
    if not prev and not runtime.state.get("auto_disabled") and not runtime.state.get("auto_enabled"):
        runtime.log.add("auto", "Cofnięcie: brak zapisanych poprzednich ustawień")
        return {"applied": 0, "skipped": ["brak danych do cofnięcia"]}
    applied_n, skipped = await apply_times(hass, dict(prev))
    for sw_key in list(runtime.state.get("auto_enabled") or []):     # zestawy włączone przez auto-stosowanie wracają do wyłączonych
        eid = find_eid(hass, "switch", sw_key)
        if hass.states.get(eid):
            try:
                await hass.services.async_call("switch", "turn_off", {"entity_id": eid}, blocking=True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("EMS: nie udało się wyłączyć %s: %s", eid, err)
    runtime.state["auto_enabled"] = []
    for sw_key in list(runtime.state.get("auto_disabled") or []):    # zestawy sprzedaży wyłączone przez plan wracają jako włączone
        eid = find_eid(hass, "switch", sw_key)
        if hass.states.get(eid):
            try:
                await hass.services.async_call("switch", "turn_on", {"entity_id": eid}, blocking=True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("EMS: nie udało się włączyć %s: %s", eid, err)
    runtime.state["auto_disabled"] = []
    runtime.state["last_applied"] = {}
    runtime.state["zeroed"] = {}
    runtime._save_state()  # noqa: SLF001
    runtime.log.add("auto", f"Cofnięto auto-zastosowane godziny ({applied_n})", "ok")
    return {"applied": applied_n, "skipped": skipped}


def _store_sale_plan(runtime, proposals: dict[str, Any]) -> None:
    """Zapamiętuje zaplanowaną sprzedaż (kWh, przychód brutto, zysk netto) na dany dzień — do porównania z faktem.

    Każdy zestaw (poranny / wieczorny szczyt) zapisywany osobno, więc późniejsze odświeżenie planu nie kasuje okna,
    które już minęło."""
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    today = dt_util.now().date()
    store = runtime.state.setdefault("sale_plan", {})
    changed = False
    for key in ("bateria_sprzedaz_start", "bateria_sprzedaz_start_2"):
        p = proposals.get(key)
        if not isinstance(p, dict) or p.get("skip") or "sale_kwh" not in p:
            continue
        d = (today + timedelta(days=int(p.get("sale_day") or 0))).isoformat()
        rec = store.setdefault(d, {"sets": {}})
        rec.setdefault("sets", {})[key] = {"kwh": round(float(p.get("sale_kwh") or 0.0), 2),
                                           "gross": round(float(p.get("sale_gross_pln") or 0.0), 2),
                                           "net": round(float(p.get("gain_pln") or 0.0), 2)}
        for f in ("kwh", "gross", "net"):
            rec[f] = round(sum(v[f] for v in rec["sets"].values()), 2)
        changed = True
    if changed:
        runtime._save_state()  # noqa: SLF001


async def async_daily_suggest(runtime, hass: HomeAssistant, optimizer) -> None:
    """Uruchamiane codziennie (16:00): propozycja + opcjonalnie automatyczne zastosowanie."""
    result = await optimizer.suggest()
    if result.get("error"):
        runtime.log.add("auto", f"Propozycja harmonogramu: {result['error']}", "warn")
        return
    proposals = result.get("proposals") or {}
    _store_sale_plan(runtime, proposals)
    worthwhile = [
        p for k, p in proposals.items()
        if not p.get("skip") and p.get("proposed") and p.get("proposed") != p.get("current")
        and not inbox.is_rejected(runtime.state, k, p.get("proposed"))
    ]
    locked = switch_on(hass, "day_lock", True)
    if not worthwhile:
        if switch_on(hass, "auto_apply", False) and not locked:      # nawet bez zmian godzin: wyłącz zestaw sprzedaży, gdy plan jej nie przewiduje
            outcome = await async_auto_apply(runtime, hass, result, source="daily")
            off = outcome.get("disabled_sets") or []
            if off:
                await runtime.monitor.notifier.send(
                    "auto_apply", "🤖 EMS: wyłączono sprzedaż z baterii",
                    "Plan nie przewiduje dziś opłacalnej sprzedaży, więc wyłączyłem: " + ", ".join(off)
                    + ".\nZestaw włączy się sam, gdy plan znów zaproponuje sprzedaż (albo cofnij: usługa bms_komp_dec.undo_auto_apply).",
                    key="auto_apply", level="info")
        runtime.log.add("auto", "Propozycja harmonogramu: bez zmian")
        return

    lines = ["Nowa propozycja harmonogramu (EMS):", ""]
    for p in worthwhile:
        lines.append(f"• {p['label']}: {p['current']} → {p['proposed']}")

    if switch_on(hass, "auto_apply", False) and locked:
        runtime.log.add("auto", f"Nowa propozycja harmonogramu ({len(worthwhile)} zmian) — plan dnia zamrożony, zastosuję o {DAY_LOCK_HOUR}:00")
        lines += ["", f"Plan dnia zamrożony: zastosuję te zmiany o {DAY_LOCK_HOUR}:00 (plan na następny dzień), w ciągu dnia niczego nie przestawiam."]
    elif switch_on(hass, "auto_apply", False):
        outcome = await async_auto_apply(runtime, hass, result, source="daily")
        if outcome.get("dry_run"):
            lines += ["", f"PODGLĄD (przełącznik „Auto-stosowanie: tylko podgląd”): zmieniłbym {len(outcome.get('would_apply') or {})}, "
                          "ale nic nie zapisano."]
        else:
            lines += ["", f"Zastosowano automatycznie: {len(outcome['applied'])}."]
            if outcome.get("disabled_sets"):
                lines += [f"Wyłączono zestawy sprzedaży (plan jej nie przewiduje): {', '.join(outcome['disabled_sets'])}."]
        if outcome["skipped"]:
            lines += ["Pominięto:"] + [f"– {s}" for s in outcome["skipped"]]
        lines += ["", "Cofnięcie: usługa bms_komp_dec.undo_auto_apply lub zakładka EMS."]
    else:
        runtime.log.add("auto", f"Nowa propozycja harmonogramu ({len(worthwhile)} zmian) — czeka na zatwierdzenie")
        lines += ["", "Zatwierdź albo odrzuć: przyciskiem w powiadomieniu (aplikacja Home Assistant) lub w panelu, dzwonek 🔔 → „Do decyzji”."]
        await runtime.monitor.notifier.send(
            "plan_decision", "🤖 EMS: plan czeka na zatwierdzenie", "\n".join(lines), key="plan_decision", level="info",
            ask={"act": "plan", "data": {"times": {k: p["proposed"] for k, p in proposals.items() if p in worthwhile}}})
        return

    await runtime.monitor.notifier.send("proposal", "🤖 EMS: propozycja harmonogramu", "\n".join(lines),
                                        key="proposal", level="info")
