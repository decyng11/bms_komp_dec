"""Gotowe taryfy zakupu (PGE, Tauron, Enea, Energa, E.ON/Stoen: G11, G12, G12w; Tauron G13; taryfy dynamiczne) z cenami KOŃCOWYMI brutto za 1 kWh.

Cena końcowa = energia + dystrybucja zmienna + opłaty zmienne + akcyza + VAT 23%, bez opłat stałych (zł/mies.).
To wartości orientacyjne z cenników (2026: zestawienie vaspero.pl, dane URE; od 1.01.2027: taryfy zatwierdzone 17.12.2026):
cennik zmienia się, a dystrybucja zależy od regionu, więc przy rozjazdach wybierz „Własna” i podaj okna szczytu, a ceny EMS
nauczy się z encji zakupu. Ceny 2027 włączają się same 1 stycznia."""
from __future__ import annotations

from datetime import date

from homeassistant.util import dt as dt_util

VAT = 1.23
AKCYZA = 0.005
CUSTOM = "custom"
FROM_2027 = date(2027, 1, 1)

# klucz: (nazwa, okna szczytu, weekend tani, święta tanie, cena szczytu brutto, cena poza szczytem brutto)
_G12_STD = "6-13,15-22"
PRESETS: dict[str, dict] = {}


def _add(key: str, label: str, peaks: str, wk: bool, hd: bool, peak: float, off: float, sunday_only: bool = False) -> None:
    PRESETS[key] = {"label": label, "peaks": peaks, "weekend_offpeak": wk, "holiday_offpeak": hd, "peak": peak, "off": off,
                    "sunday_only": sunday_only}


# (operator, G11, G12 (szczyt, poza), G12w (szczyt, poza), okna G12, okna G12w); PGE G12 zmienia okna sezonowo (g12pge)
for _op, _g11, _g12, _g12w, _w12, _w12w in (
    ("PGE", 1.0991, (1.2491, 0.6111), (1.3016, 0.6845), "g12pge", _G12_STD),
    ("Tauron", 0.9740, (1.0770, 0.6363), (1.2304, 0.6306), _G12_STD, _G12_STD),
    ("Enea", 0.9743, (1.1123, 0.5863), (1.1937, 0.5858), _G12_STD, "6-21"),
    ("Energa", 1.0994, (1.2445, 0.6230), (1.2988, 0.6489), _G12_STD, _G12_STD),
    ("E.ON (Stoen)", 0.9628, (1.0300, 0.6501), (1.0208, 0.7329), _G12_STD, "6-22"),
):
    k = _op.lower().split()[0].replace(".", "")
    _add(f"{k}_g11", f"{_op} G11 (całodobowa)", "brak", False, False, _g11, _g11)
    _add(f"{k}_g12", f"{_op} G12", _w12, False, False, *_g12)
    _add(f"{k}_g12w", f"{_op} G12w", _w12w, True, True, *_g12w)
# Energa G12r: tania 13–16 i 22–7 (szczyt 7–13 i 16–22); ceny z cennika Energa-Obrót (energia 0,83/0,38 + sieć 0,50/0,16)
_add("energa_g12r", "Energa G12r", "7-13,16-22", False, False, 1.33, 0.54)
# PGE G12n (niedzielna): tania 1–5 od poniedziałku do soboty, niedziela i święta całą dobę
_add("pge_g12n", "PGE G12n (tania niedziela)", "0-1,5-24", True, True, 1.1643, 0.5835, sunday_only=True)
# Tauron G13 (trzy strefy): szczyt przedpołudniowy 0,9048 zł, popołudniowy 1,4960 zł, reszta 0,6257 zł; model ma dwa koszyki,
# więc „szczyt” to średnia ważona godzinami (3 strefy → 2): przybliżenie, dokładne ceny dają okna i tania reszta doby.
_add("tauron_g13", "Tauron G13 (3 strefy, cena szczytu uśredniona)", "g13", True, True, 1.14, 0.6257)


def options() -> list[str]:
    return [CUSTOM] + list(PRESETS)


# --- od 1.01.2027: (energia netto, składnik zmienny sieci netto) zł/kWh: szczyt, potem poza szczytem. Tylko taryfy z
# potwierdzonymi stawkami netto. Jakościowa 35,80 zł/MWh to stawka z taryf operatorów (35,24 z komunikatu URE to stawka PSE, przed stratami).
_FEES_2027 = 0.0358 + 0.0064 + 0.00341          # jakościowa + OZE + kogeneracyjna, netto
_NET_2027: dict[str, tuple[tuple[float, float], tuple[float, float] | None]] = {
    "pge_g11": ((0.4982, 0.3375), None),
    "pge_g12": ((0.5656, 0.3905), (0.3718, 0.0744)),
    "pge_g12w": ((0.5821, 0.4160), (0.4235, 0.0822)),
    "pge_g12n": ((0.5511, 0.3376), (0.3912, 0.0011)),
    "tauron_g11": ((0.4970, 0.2360), None),
    "tauron_g12": ((0.5430, 0.2758), (0.4130, 0.0524)),
    "tauron_g12w": ((0.6220, 0.3217), (0.4130, 0.0491)),
    "enea_g11": ((0.4980, 0.2406), None),
    "enea_g12": ((0.5779, 0.2723), (0.3369, 0.0895)),
    "enea_g12w": ((0.6518, 0.2647), (0.3465, 0.0797)),
    "energa_g11": ((0.4968, 0.3422), None),
}

# od 1.01.2027 gotowe ceny brutto (szczyt, poza szczytem) z zestawienia vaspero.pl (odczyt 25.12.2026); te same dane co powyżej dają dla PGE,
# Tauronu, Enei i Energi G11 identyczny wynik. G13: szczyt uśredniony jak w presecie (0,8926 i 1,4785 zł). Energa G12r: brak danych, zostaje 2026.
_GROSS_2027: dict[str, tuple[float, float]] = {
    "energa_g12": (1.2386, 0.6237),
    "energa_g12w": (1.2924, 0.6497),
    "eon_g11": (1.0291, 1.0291),
    "eon_g12": (1.1067, 0.7363),
    "eon_g12w": (1.1459, 0.7953),
    "tauron_g13": (1.12, 0.6276),
}


def _gross(part: tuple[float, float]) -> float:
    return round((part[0] + AKCYZA + part[1] + _FEES_2027) * VAT, 4)


def _today() -> date:
    return dt_util.now().date()


def get(key: str | None, day: date | None = None) -> dict | None:
    """Gotowa taryfa z cenami obowiązującymi w podanym dniu (domyślnie dziś)."""
    p = PRESETS.get(str(key or ""))
    net, ready = _NET_2027.get(str(key or "")), _GROSS_2027.get(str(key or ""))
    if not p or not (net or ready) or (day or _today()) < FROM_2027:
        return p
    if ready:
        return {**p, "peak": ready[0], "off": ready[1]}
    peak = _gross(net[0])
    return {**p, "peak": peak, "off": _gross(net[1]) if net[1] else peak}


def prices_for(cfg: dict, day: date | None = None) -> dict[str, float] | None:
    """{"peak","off_peak"} z wybranej taryfy (brutto albo netto wg `tariff_prices_gross`) albo None (taryfa „własna”)."""
    p = get(cfg.get("tariff_preset"), day)
    if not p or p.get("dynamic") or from_entities(cfg):
        return None
    k = 1.0 if cfg.get("tariff_prices_gross", True) else 1.0 / VAT
    return {"peak": round(p["peak"] * k, 4), "off_peak": round(p["off"] * k, 4)}


# --- taryfy dynamiczne: cena godzinowa = (RCE z PSE + marża netto + akcyza) × VAT + dystrybucja zmienna (jak G11 u operatora sieci)
# Cena giełdowa (TGE RDN) i RCE (PSE) są zbliżone, ale nie równe, więc to SZACUNEK; bez klucza i bez tokenu, ceny pobiera EMS z PSE.
DYNAMIC: dict[str, dict] = {}


def _dyn(key: str, label: str, mark_net: float, op: str) -> None:
    DYNAMIC[key] = {"label": label, "mark_net": mark_net, "dist": _DIST[op], "dist_2027": _DIST_2027[op]}


_DIST = {"PGE": 0.480, "Tauron": 0.3565, "Enea": 0.3568, "Energa": 0.4819}   # dystrybucja zmienna + opłaty, brutto zł/kWh (G11)
_DIST["E.ON (Stoen)"] = 0.3416
_DIST_2027 = {op: round((var + _FEES_2027) * VAT, 4)                          # to samo od 1.01.2027
              for op, var in (("PGE", 0.3375), ("Tauron", 0.2360), ("Enea", 0.2406), ("Energa", 0.3422), ("E.ON (Stoen)", 0.2280))}
_dyn("dyn_tauron", "Tauron Ceny Dynamiczne (RDN + 0,11 zł)", 0.0892, "Tauron")
_dyn("dyn_pge", "PGE Dynamiczna energia (RDN + 0,11 zł)", 0.0905, "PGE")
_dyn("dyn_enea", "Enea Ceny Dynamiczne (RDN + 0,107 zł)", 0.0870, "Enea")
_dyn("dyn_energa", "Energa dynamiczna (RDN + 0,15 zł)", 0.1220, "Energa")
for _op in ("Tauron", "PGE", "Enea", "Energa", "E.ON (Stoen)"):
    _dyn(f"pstryk_{_op.lower().split()[0].replace('.', '')}", f"Pstryk (marża 0,08 zł) w sieci {_op}", 0.08, _op)
for _k, _v in DYNAMIC.items():
    PRESETS[_k] = {"label": _v["label"], "peaks": "brak", "weekend_offpeak": False, "holiday_offpeak": False,
                   "peak": 0.0, "off": 0.0, "dynamic": True}


def is_dynamic(cfg: dict) -> bool:
    return str(cfg.get("tariff_preset") or "") in DYNAMIC


def has_preset(cfg: dict) -> bool:
    return get(cfg.get("tariff_preset")) is not None


def from_entities(cfg: dict) -> bool:
    """Gotowa taryfa daje tylko okna/zasady, a ceny (zakup i sprzedaż) idą z Twoich encji („tariff_price_source” = entity)."""
    return str(cfg.get("tariff_price_source") or "preset") == "entity"


def feeds(cfg: dict) -> bool:
    """Czy EMS sam podaje ceny (z presetu i PSE), a nie z encji użytkownika."""
    return has_preset(cfg) and not from_entities(cfg)


def dynamic_fit(cfg: dict, day: date | None = None) -> dict | None:
    """Gotowy model ceny zakupu `a × RCE + b` dla taryfy dynamicznej (zamiast uczenia z prawdziwych cen)."""
    d = DYNAMIC.get(str(cfg.get("tariff_preset") or ""))
    if not d or from_entities(cfg):
        return None
    k = VAT if cfg.get("tariff_prices_gross", True) else 1.0
    dist = d["dist_2027"] if (day or _today()) >= FROM_2027 else d["dist"]
    b = round(((d["mark_net"] + AKCYZA) * VAT + dist) / (1.0 if k == VAT else VAT), 4)
    return {"a": round(k, 4), "b": [b] * 24, "rmse": None, "quality": "szacunek", "days": 0, "pairs": 0, "b_free": None, "preset": True}


SELL_ENTITY = "sensor.bms_sell_rce"
BUY_ENTITY = "sensor.bms_buy_rce"


def apply_to_config(cfg: dict) -> dict:
    """Po wybraniu gotowej taryfy: źródła cen z PSE bez własnych encji (sprzedaż = RCE; zakup dynamiczny = RCE + opłaty) i tryb taryfy.
    Przy „ceny z encji” encje zostają Twoje: strefowa liczy okna z presetu, dynamiczna czyta godzinowe ceny z encji zakupu."""
    if not has_preset(cfg):
        return cfg
    if from_entities(cfg):
        cfg["tariff_mode"] = "auto" if is_dynamic(cfg) else "zone"
        return cfg
    cfg["price_sell_entity"] = SELL_ENTITY
    if is_dynamic(cfg):
        cfg["price_buy_entity"] = BUY_ENTITY
        cfg["tariff_mode"] = "dynamic"
    else:
        cfg["tariff_mode"] = "zone"
    return cfg
