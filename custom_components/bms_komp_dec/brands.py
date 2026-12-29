"""Sterowanie falownikami różnych marek: te same komendy EMS, różne kroki na falowniku.

Deye (domyślnie): tryb pracy Zero Export / Export First, prąd ładowania, moc nadwyżki, Time of Use — jak dotąd
(inverter_ctl + runtime._steps).

Sofar G3 (HYD 5–20KTL-3PH, HYD 3–6K-EP; definicje sofar_g3 / sofar_g3hyd): tryb magazynu „Storage Control Mode”
i tryb pasywny (Passive) z trzema mocami: sieci, minimalną i maksymalną baterii (dodatnia = ładowanie):
  • praca normalna → Self Use,
  • ładowanie z sieci → Passive, bateria min = max = +moc ładowania,
  • sprzedaż z baterii → Passive, bateria min = max = −moc sprzedaży,
  • blokada ładowania z PV → Passive, bateria min = −moc rozładowania, max = 0 (bateria może oddawać, nie ładuje).
Sofar hybrydowy (HYD 3–6K ES, ME3000SP; definicja sofar_hybrid): „Work Mode” Auto / Timed i okna ładowania
i rozładowania z mocą, a blokada ładowania z PV — maksymalny prąd ładowania 0 (jak w Deye).

GoodWe (serie ET/EH i pokrewne, oficjalna integracja HA „goodwe” albo wersja HACS mletenay): select „EMS mode” i number
„EMS power limit” (moc w W; Xset/Xmax w dokumentacji integracji):
  • praca normalna → Auto (samokonsumpcja),
  • ładowanie z sieci → Import AC (ładowanie baterii z sieci z wysokim priorytetem), moc = moc ładowania,
  • sprzedaż z baterii → Export AC (sprzedaż do sieci z mocą EMS power, PV ma pierwszeństwo, bateria pokrywa braki),
  • blokada ładowania z PV → Discharge PV z mocą 0 (bateria stoi, PV idzie do domu i sieci). W tym trybie „EMS power” to moc, z którą
    bateria ODDAJE energię, więc każda większa wartość sprzedawałaby z baterii; dlatego moc idzie przed trybem.
Tryby EMS wymagają nowszego oprogramowania falownika; na starszym nie ma ich na liście opcji i EMS zgłosi to w teście.

Falowniki opisane mapą (direct/maps.py: Huawei, Sungrow, Sigenergy, FoxESS, SolaX, Growatt, SolarEdge, Fronius, Kostal, SMA, Solis i inne):
te same cztery tryby co GoodWe, a na rejestry danej marki zamienia je mapa. Tu najpierw idzie moc, potem tryb.

Sterowanie Sofarem, GoodWe i falownikami z map NIE było sprawdzone na prawdziwym falowniku. Dlatego dopóki włączony jest
switch.bms_brand_test_mode (domyślnie włączony), komendy dla tych marek trafiają tylko do dziennika jako
„ustawiłbym …” i niczego nie zapisują.
"""
from __future__ import annotations

import time
from typing import Any

from homeassistant.core import HomeAssistant

from . import inverter_ctl as ictl
from .helpers import number_value, own_entity_ids, state_float, state_str

DEYE = "deye"
SOFAR_G3 = "sofar_g3"
SOFAR_HYBRID = "sofar_hybrid"
GOODWE = "goodwe"
MAPPED = "map"
LABELS = {DEYE: "Deye (i zgodne)", SOFAR_G3: "Sofar G3 (tryb pasywny)", SOFAR_HYBRID: "Sofar hybrydowy (Work Mode)",
          GOODWE: "GoodWe (tryby EMS)", MAPPED: "falownik innej marki (tryby EMS)"}

# rola → (domena, końcówki nazwy encji)
ROLES: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    SOFAR_G3: {
        "mode": ("select", ("storage_control_mode",)),
        "grid": ("number", ("passive_grid_power",)),
        "bat_min": ("number", ("passive_minimum_battery_power", "passive_min_battery_power")),
        "bat_max": ("number", ("passive_maximum_battery_power", "passive_max_battery_power")),
    },
    GOODWE: {
        "mode": ("select", ("ems_mode",)),
        "power": ("number", ("ems_power_limit", "ems_power", "ems_power_set", "ems_power_setting")),
    },
    MAPPED: {
        "mode": ("select", ("ems_mode",)),
        "power": ("number", ("ems_power_limit",)),
    },
    SOFAR_HYBRID: {
        "mode": ("select", ("work_mode",)),
        "tc_start": ("time", ("timed_charge_start",)),
        "tc_end": ("time", ("timed_charge_end",)),
        "tc_power": ("number", ("timed_charge_power",)),
        "td_start": ("time", ("timed_discharge_start",)),
        "td_end": ("time", ("timed_discharge_end",)),
        "td_power": ("number", ("timed_discharge_power",)),
        "charge_current": ("number", ("battery_max_charge_current",)),
    },
}
OPTIONS = {
    "self_use": ("Self Use", "Self-Use", "Self use"),
    "passive": ("Passive", "Passive Mode"),
    "auto": ("Auto", "Self Use", "Self-Use"),
    "timed": ("Timed", "Timing", "Timed Mode"),
    "import_ac": ("Import AC", "Charge Battery"),      # gdy firmware nie ma Import AC: wymuszone ładowanie (PV, brakującą część z sieci)
    "export_ac": ("Export AC",),
    "discharge_pv": ("Discharge PV",),
    "hold": ("No Discharge",),                        # wstrzymanie baterii, tylko falowniki z map
}
_CACHE: dict[int, tuple[float, str]] = {}
_CACHE_S = 60.0


def _norm(o: Any) -> str:
    """Opcja do porównań: małe litery, „_” i „-” jak spacja („export_ac” = „Export AC”, „Self-Use” = „self use”)."""
    return " ".join(str(o).strip().lower().replace("_", " ").replace("-", " ").split())


def _opts(hass: HomeAssistant, eid: str | None) -> list[str]:
    return [_norm(o) for o in (ictl.options_of(hass, eid) or [])] if eid else []


def brand_of(hass: HomeAssistant, eid: str | None) -> str | None:
    """Marka po opcjach jednej encji trybu pracy; None, gdy nic z nich nie wynika."""
    o = set(_opts(hass, eid))
    if not o:
        return None
    if _is_mapped(hass, eid):
        return MAPPED
    if "import ac" in o or "export ac" in o or ("battery standby" in o and "auto" in o):
        return GOODWE
    if "passive" in o and "self use" in o:
        return SOFAR_G3
    if "auto" in o and ("timed" in o or "passive" in o):
        return SOFAR_HYBRID
    if any(x in o for x in ("zero export to load", "export first", "selling first", "zero export to ct")):
        return DEYE
    return None


def detect(hass: HomeAssistant, cfg: dict[str, Any]) -> str:
    """Marka po opcjach encji trybu pracy (z konfiguracji albo wykrytej)."""
    key = id(hass)
    hit = _CACHE.get(key)
    now = time.monotonic()
    if hit and now - hit[0] < _CACHE_S:
        return hit[1]
    brand = DEYE
    cands = [ictl.resolve(hass, cfg, "work_mode")]
    try:
        cands += [e for e in own_entity_ids(hass, "select")
                  if e.endswith("_storage_control_mode") or e.endswith("_work_mode") or e.endswith("_ems_mode")]
    except Exception:  # noqa: BLE001
        pass
    for eid in dict.fromkeys(cands):
        if (found := brand_of(hass, eid)) is not None:
            brand = found
            break
    _CACHE[key] = (now, brand)
    return brand


def _is_mapped(hass: HomeAssistant, eid: str | None) -> bool:
    st = hass.states.get(eid) if eid else None
    return st is not None and (st.attributes or {}).get("ems_control") == "map"


def label(hass: HomeAssistant, cfg: dict[str, Any], brand: str) -> str:
    """Nazwa marki dla użytkownika; przy falowniku z mapy podaje ją sama encja trybu."""
    if brand == MAPPED:
        st = hass.states.get(role_eid(hass, cfg, brand, "mode") or "")
        if st is not None and (name := (st.attributes or {}).get("inverter_label")):
            return str(name)
    return LABELS.get(brand, brand)


def reset_cache() -> None:
    _CACHE.clear()


def role_eid(hass: HomeAssistant, cfg: dict[str, Any], brand: str, role: str) -> str | None:
    """Encja roli marki: najpierw z tym samym prefiksem co encja trybu pracy, potem dowolna z pasującą końcówką."""
    dom, tails = ROLES[brand][role]
    wm = ictl.resolve(hass, cfg, "work_mode")
    obj = wm.partition(".")[2]
    prefix = None
    for t in ("storage_control_mode", "work_mode", "ems_mode"):
        if obj.endswith(t):
            prefix = obj[: -len(t)].rstrip("_")
            break
    if role == "mode" and wm.startswith("select.") and any(obj.endswith(t) for t in tails) and hass.states.get(wm) is not None:
        return wm
    for t in tails:
        guess = f"{dom}.{prefix}_{t}" if prefix else f"{dom}.{t}"
        if hass.states.get(guess) is not None:
            return guess
    try:
        for eid in own_entity_ids(hass, dom):
            obj = eid.partition(".")[2]
            if any(obj == t or obj.endswith("_" + t) for t in tails):
                return eid
    except Exception:  # noqa: BLE001
        pass
    return None


def control_entities(hass: HomeAssistant, cfg: dict[str, Any]) -> dict[str, str | None]:
    """Encje, którymi EMS steruje falownikiem (do sprawdzenia i podglądu)."""
    brand = detect(hass, cfg)
    if brand == DEYE:
        return {r: ictl.resolve(hass, cfg, r) for r in ("work_mode", "charge_current", "export_surplus", "tou_select")}
    return {r: role_eid(hass, cfg, brand, r) for r in ROLES[brand]}


def pick(hass: HomeAssistant, eid: str, kind: str) -> str | None:
    opts = ictl.options_of(hass, eid)
    if opts is None:
        return None
    low = {_norm(o): o for o in opts}
    for c in OPTIONS[kind]:
        if _norm(c) in low:
            return low[_norm(c)]            # zwracamy nazwę dokładnie tak, jak ją podaje encja (np. „export_ac”)
    return None


def _goodwe_operation_mode(hass: HomeAssistant, ems_mode_eid: str) -> str | None:
    """Encja „operation mode” integracji GoodWe stojąca obok „EMS mode” (ten sam prefiks), jeśli istnieje."""
    obj = ems_mode_eid.partition(".")[2]
    if obj.endswith("ems_mode"):
        guess = "select." + obj[: -len("ems_mode")] + "operation_mode"
        if hass.states.get(guess) is not None:
            return guess
    return None


def pick_general(hass: HomeAssistant, eid: str) -> str | None:
    for o in ictl.options_of(hass, eid) or []:
        if _norm(o) == "general":
            return o
    return None


def _num(v: float) -> float:
    return int(v) if float(v).is_integer() else round(float(v), 1)


class StepError(Exception):
    """Brak encji albo opcji — komenda nie może być zbudowana."""


def steps(hass: HomeAssistant, cfg: dict[str, Any], brand: str, key: str, *, sell_w: float, charge_w: float,
          discharge_w: float, normal_current: float | None) -> list[tuple[str, str, Any]]:
    """Kroki komendy EMS dla Sofara (domena, encja, wartość)."""
    r = {role: role_eid(hass, cfg, brand, role) for role in ROLES[brand]}

    def need(*roles: str) -> None:
        miss = [ROLES[brand][x][1][0] for x in roles if not r.get(x)]
        if miss:
            raise StepError("nie znaleziono encji falownika: " + ", ".join(miss))

    def opt(kind: str) -> str:
        val = pick(hass, r["mode"], kind)
        if val is None:
            raise StepError(f"encja {r['mode']} nie ma opcji {' / '.join(OPTIONS[kind])}; dostępne: "
                            f"{', '.join(ictl.options_of(hass, r['mode']) or [])}")
        return val

    def clamp(role: str, v: float) -> float:
        return _num(ictl.clamp_to_entity(hass, r[role], v))

    if brand in (GOODWE, MAPPED):
        need("mode", "power")
        normal = lambda: [("select", r["mode"], opt("auto"))]  # noqa: E731

        def general() -> list[tuple[str, str, Any]]:
            # tryby EMS działają tylko przy trybie pracy falownika „general” (select „operation mode” tej samej integracji)
            eid = _goodwe_operation_mode(hass, r["mode"])
            g = pick_general(hass, eid) if eid else None
            return [("select", eid, g)] if eid and g and _norm(state_str(hass, eid) or "") != "general" else []

        def ems(kind: str, w: float) -> list[tuple[str, str, Any]]:
            if brand == MAPPED:                  # moc jest pamiętana w EMS i wchodzi razem z trybem
                return [("number", r["power"], clamp("power", w)), ("select", r["mode"], opt(kind))]
            # najpierw tryb pracy i tryb EMS, potem moc (po zmianie trybu falownik przyjmuje nową moc)
            return general() + [("select", r["mode"], opt(kind)), ("number", r["power"], clamp("power", w))]

        def block() -> list[tuple[str, str, Any]]:
            if brand == MAPPED:                  # moc nie ma tu znaczenia: mapa każdej marki sama ustawia bezpieczne wartości
                return [("select", r["mode"], opt("discharge_pv"))]
            return general() + [("number", r["power"], 0), ("select", r["mode"], opt("discharge_pv"))]

        table = {
            "sprzedaz_6000w": lambda: ems("export_ac", sell_w),
            "nadwyzka_9700w": normal,
            "eksport_pv_blokada": block,
            "przywroc_ladowanie": normal,
            "zablokuj_ladowanie": block,
            "odblokuj_ladowanie": normal,
            "wlacz_ladowanie_siec": lambda: ems("import_ac", charge_w),
            "wylacz_ladowanie_siec": normal,
        }
    elif brand == SOFAR_G3:
        need("mode", "grid", "bat_min", "bat_max")
        normal = lambda: [("select", r["mode"], opt("self_use"))]  # noqa: E731

        def passive(bmin: float, bmax: float) -> list[tuple[str, str, Any]]:
            # moce najpierw, tryb na końcu — falownik nie wchodzi w Passive ze starymi wartościami
            return [("number", r["grid"], 0), ("number", r["bat_min"], clamp("bat_min", bmin)),
                    ("number", r["bat_max"], clamp("bat_max", bmax)), ("select", r["mode"], opt("passive"))]

        table = {
            "sprzedaz_6000w": lambda: passive(-sell_w, -sell_w),
            "nadwyzka_9700w": normal,
            "eksport_pv_blokada": lambda: passive(-discharge_w, 0),
            "przywroc_ladowanie": normal,
            "zablokuj_ladowanie": lambda: passive(-discharge_w, 0),
            "odblokuj_ladowanie": normal,
            "wlacz_ladowanie_siec": lambda: passive(charge_w, charge_w),
            "wylacz_ladowanie_siec": normal,
        }
    else:
        need("mode")
        auto = lambda: [("select", r["mode"], opt("auto"))]  # noqa: E731

        def timed(charge: bool) -> list[tuple[str, str, Any]]:
            need("tc_start", "tc_end", "td_start", "td_end", "tc_power" if charge else "td_power")
            on, off = ("tc", "td") if charge else ("td", "tc")
            pw = charge_w if charge else sell_w
            return [("time", r[f"{off}_start"], "00:00:00"), ("time", r[f"{off}_end"], "00:00:00"),
                    ("time", r[f"{on}_start"], "00:00:00"), ("time", r[f"{on}_end"], "23:59:00"),
                    ("number", r[f"{on}_power"], clamp(f"{on}_power", pw)), ("select", r["mode"], opt("timed"))]

        def cc(v: float | None) -> list[tuple[str, str, Any]]:
            need("charge_current")
            return [("number", r["charge_current"], clamp("charge_current", v if v and v > 0 else 0))]

        table = {
            "sprzedaz_6000w": lambda: timed(False),
            "nadwyzka_9700w": auto,
            "eksport_pv_blokada": lambda: cc(0),
            "przywroc_ladowanie": lambda: cc(normal_current) + auto(),
            "zablokuj_ladowanie": lambda: cc(0),
            "odblokuj_ladowanie": lambda: cc(normal_current),
            "wlacz_ladowanie_siec": lambda: timed(True),
            "wylacz_ladowanie_siec": auto,
        }
    build = table.get(key)
    return build() if build else []


# ------------------------------------------------------------------ stan (co falownik teraz robi)
def _f(hass: HomeAssistant, eid: str | None) -> float | None:
    return state_float(hass, eid) if eid else None


def _mode_is(hass: HomeAssistant, eid: str | None, kind: str) -> bool:
    s = _norm(state_str(hass, eid) or "") if eid else ""
    return bool(s) and s in {_norm(c) for c in OPTIONS[kind]}


def state(hass: HomeAssistant, cfg: dict[str, Any], brand: str) -> dict[str, Any]:
    """{'selling', 'grid_charging', 'pv_blocked', 'charge_current', 'mode'} dla Sofara."""
    r = {role: role_eid(hass, cfg, brand, role) for role in ROLES[brand]}
    mode = state_str(hass, r.get("mode")) if r.get("mode") else None
    out = {"selling": False, "grid_charging": False, "pv_blocked": False, "charge_current": None, "mode": mode}
    if brand in (GOODWE, MAPPED):
        pw = _f(hass, r.get("power")) or 0
        out["selling"] = _mode_is(hass, r.get("mode"), "export_ac") and pw > 0
        out["grid_charging"] = _mode_is(hass, r.get("mode"), "import_ac") and pw > 0
        out["pv_blocked"] = _mode_is(hass, r.get("mode"), "discharge_pv")
    elif brand == SOFAR_G3:
        if _mode_is(hass, r.get("mode"), "passive"):
            bmin, bmax = _f(hass, r.get("bat_min")), _f(hass, r.get("bat_max"))
            out["selling"] = bmax is not None and bmax < -1
            out["grid_charging"] = bmin is not None and bmin > 1
            out["pv_blocked"] = bmax is not None and abs(bmax) <= 1
    else:
        if _mode_is(hass, r.get("mode"), "timed"):
            def win(p: str) -> bool:
                a, b = state_str(hass, r.get(f"{p}_start")), state_str(hass, r.get(f"{p}_end"))
                return bool(a and b and a[:5] != b[:5])
            out["selling"] = win("td") and (_f(hass, r.get("td_power")) or 0) > 0
            out["grid_charging"] = win("tc") and (_f(hass, r.get("tc_power")) or 0) > 0
        cc = _f(hass, r.get("charge_current"))
        out["charge_current"] = cc
        out["pv_blocked"] = cc is not None and cc <= 0.1
    return out


def state_known(hass: HomeAssistant, cfg: dict[str, Any], brand: str, slot: str) -> bool:
    """Czy encje, z których state() czyta „slot” ("grid" / "sale" / "pv"), mają teraz odczyt."""
    if brand in (GOODWE, MAPPED):
        roles = ("mode",) if slot == "pv" else ("mode", "power")
    elif brand == SOFAR_G3:
        roles = ("mode", "bat_min", "bat_max")
    else:
        roles = ("charge_current",) if slot == "pv" else ("mode",)
    return all(state_str(hass, role_eid(hass, cfg, brand, r)) is not None for r in roles)


def powers(hass: HomeAssistant, cfg: dict[str, Any]) -> tuple[float, float, float]:
    """(moc sprzedaży, moc ładowania z sieci, moc rozładowania) w W — z ustawień EMS."""
    sell = number_value(hass, "sell_export_power_w", 6000.0) or 6000.0
    try:
        chg = float(cfg.get("max_charge_power_w") or 5000.0)
    except (TypeError, ValueError):
        chg = 5000.0
    try:
        dis = float(cfg.get("max_discharge_power_w") or 5000.0)
    except (TypeError, ValueError):
        dis = 5000.0
    return float(sell), chg, dis


def map_mode(hass: HomeAssistant, cfg: dict[str, Any]) -> tuple[str, str | None] | None:
    """(encja trybu, bieżący tryb) falownika z mapy albo None, gdy to inny falownik."""
    if detect(hass, cfg) != MAPPED:
        return None
    eid = role_eid(hass, cfg, MAPPED, "mode")
    return (eid, state_str(hass, eid)) if eid else None


def map_attr(hass: HomeAssistant, eid: str, name: str) -> Any:
    st = hass.states.get(eid)
    return (st.attributes or {}).get(name) if st is not None else None


def can_hold(hass: HomeAssistant, cfg: dict[str, Any]) -> bool:
    """Czy falownik z mapy umie wstrzymać baterię (tryb „No Discharge”)."""
    m = map_mode(hass, cfg)
    return m is not None and pick(hass, m[0], "hold") is not None


NO_EXPORT = "ten falownik nie oddaje prądu do sieci"


def no_export(hass: HomeAssistant, cfg: dict[str, Any]) -> bool:
    """Falownik off-grid z mapy: nie ma trybu sprzedaży, więc odpada też blokada ładowania z PV (nadwyżka nie miałaby gdzie iść)."""
    m = map_mode(hass, cfg)
    return m is not None and bool(_opts(hass, m[0])) and pick(hass, m[0], "export_ac") is None


def charge_power_w(hass: HomeAssistant, cfg: dict[str, Any]) -> float:
    """Moc ładowania z sieci [W] dla falownika bez prądu ładowania: maksimum z konfiguracji, a gdy ustawiono „Moc ładowania z sieci”, to ona."""
    chg, cap_kw = powers(hass, cfg if isinstance(cfg, dict) else {})[1], number_value(hass, "grid_charge_power_kw", 0.0)
    return min(chg, cap_kw * 1000.0) if cap_kw and cap_kw > 0 else chg


def goodwe_export_limit(hass: HomeAssistant, cfg: dict[str, Any]) -> tuple[str, float] | None:
    """(encja, wartość W) limitu eksportu do sieci w GoodWe (number „grid export limit”), jeśli integracja go udostępnia."""
    mode = role_eid(hass, cfg, GOODWE, "mode")
    prefix = mode.partition(".")[2][: -len("ems_mode")].rstrip("_") if mode and mode.endswith("ems_mode") else None
    tails = ("grid_export_limit", "export_limit")
    cands = [f"number.{prefix}_{t}" if prefix else f"number.{t}" for t in tails]
    try:
        cands += [e for e in own_entity_ids(hass, "number") if any(e.partition(".")[2].endswith(t) for t in tails)]
    except Exception:  # noqa: BLE001
        pass
    for eid in cands:
        st = hass.states.get(eid)
        if st is None:
            continue
        try:
            return eid, float(st.state)
        except (TypeError, ValueError):
            continue
    return None
