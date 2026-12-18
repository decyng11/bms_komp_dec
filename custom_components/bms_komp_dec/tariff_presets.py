"""Gotowe taryfy zakupu (PGE, Tauron, Enea, Energa, E.ON/Stoen: G11, G12, G12w; Tauron G13; taryfy dynamiczne) z cenami KOŃCOWYMI brutto za 1 kWh.

Cena końcowa = energia + dystrybucja zmienna + opłaty zmienne + akcyza + VAT 23%, bez opłat stałych (zł/mies.).
To wartości orientacyjne z cenników na 2026 rok (zestawienie vaspero.pl, dane URE): cennik zmienia się, a dystrybucja zależy
od regionu, więc przy rozjazdach wybierz „Własna” i podaj okna szczytu, a ceny EMS nauczy się z encji zakupu."""
from __future__ import annotations

VAT = 1.23
CUSTOM = "custom"
PRICES_AS_OF = "2026"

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


def get(key: str | None) -> dict | None:
    return PRESETS.get(str(key or ""))


def prices_for(cfg: dict) -> dict[str, float] | None:
    """{"peak","off_peak"} z wybranej taryfy (brutto albo netto wg `tariff_prices_gross`) albo None (taryfa „własna”)."""
    p = get(cfg.get("tariff_preset"))
    if not p or p.get("dynamic") or from_entities(cfg):
        return None
    k = 1.0 if cfg.get("tariff_prices_gross", True) else 1.0 / VAT
    return {"peak": round(p["peak"] * k, 4), "off_peak": round(p["off"] * k, 4)}


# --- taryfy dynamiczne: cena godzinowa = (RCE z PSE + marża netto + akcyza) × VAT + dystrybucja zmienna (jak G11 u operatora sieci)
# Cena giełdowa (TGE RDN) i RCE (PSE) są zbliżone, ale nie równe, więc to SZACUNEK; bez klucza i bez tokenu, ceny pobiera EMS z PSE.
AKCYZA = 0.005
DYNAMIC: dict[str, dict] = {}


def _dyn(key: str, label: str, mark_net: float, dist: float) -> None:
    DYNAMIC[key] = {"label": label, "mark_net": mark_net, "dist": dist}


_DIST = {"PGE": 0.480, "Tauron": 0.3565, "Enea": 0.3568, "Energa": 0.4819}   # dystrybucja zmienna + opłaty, brutto zł/kWh (G11)
_DIST["E.ON (Stoen)"] = 0.3416
_dyn("dyn_tauron", "Tauron Ceny Dynamiczne (RDN + 0,11 zł)", 0.0892, _DIST["Tauron"])
_dyn("dyn_pge", "PGE Dynamiczna energia (RDN + 0,11 zł)", 0.0905, _DIST["PGE"])
_dyn("dyn_enea", "Enea Ceny Dynamiczne (RDN + 0,107 zł)", 0.0870, _DIST["Enea"])
_dyn("dyn_energa", "Energa dynamiczna (RDN + 0,15 zł)", 0.1220, _DIST["Energa"])
for _op in ("Tauron", "PGE", "Enea", "Energa", "E.ON (Stoen)"):
    _dyn(f"pstryk_{_op.lower().split()[0].replace('.', '')}", f"Pstryk (marża 0,08 zł) w sieci {_op}", 0.08, _DIST[_op])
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


def dynamic_fit(cfg: dict) -> dict | None:
    """Gotowy model ceny zakupu `a × RCE + b` dla taryfy dynamicznej (zamiast uczenia z prawdziwych cen)."""
    d = DYNAMIC.get(str(cfg.get("tariff_preset") or ""))
    if not d or from_entities(cfg):
        return None
    k = VAT if cfg.get("tariff_prices_gross", True) else 1.0
    b = round(((d["mark_net"] + AKCYZA) * VAT + d["dist"]) / (1.0 if k == VAT else VAT), 4)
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
