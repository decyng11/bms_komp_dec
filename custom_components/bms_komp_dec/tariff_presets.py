"""Gotowe taryfy zakupu (PGE, Tauron, Enea, Energa: G11, G12, G12w) z cenami KOŃCOWYMI brutto za 1 kWh.

Cena końcowa = energia + dystrybucja zmienna + opłaty zmienne + akcyza + VAT 23%, bez opłat stałych (zł/mies.).
To wartości orientacyjne z cenników na 2026 rok (zestawienie vaspero.pl, dane URE): cennik zmienia się, a dystrybucja zależy
od regionu, więc przy rozjazdach wybierz „Własna” i podaj okna szczytu, a ceny EMS nauczy się z encji zakupu."""
from __future__ import annotations

VAT = 1.23
CUSTOM = "custom"
PRICES_AS_OF = "2026"

# klucz: (nazwa, okna szczytu, weekend tani, święta tanie, cena szczytu brutto, cena poza szczytem brutto)
_G12_STD = "6-13,15-22"
_ENERGA = "7-13,16-21"
PRESETS: dict[str, dict] = {}


def _add(key: str, label: str, peaks: str, wk: bool, hd: bool, peak: float, off: float) -> None:
    PRESETS[key] = {"label": label, "peaks": peaks, "weekend_offpeak": wk, "holiday_offpeak": hd, "peak": peak, "off": off}


for _op, _g11, _g12, _g12w, _pk in (
    ("PGE", 1.0991, (1.2491, 0.6111), (1.3016, 0.6845), _G12_STD),
    ("Tauron", 0.9740, (1.0770, 0.6363), (1.2304, 0.6306), _G12_STD),
    ("Enea", 0.9743, (1.1123, 0.5863), (1.1937, 0.5858), _G12_STD),
    ("Energa", 1.0994, (1.2445, 0.6230), (1.2988, 0.6489), _ENERGA),
):
    k = _op.lower()
    _add(f"{k}_g11", f"{_op} G11 (całodobowa)", "brak", False, False, _g11, _g11)
    _add(f"{k}_g12", f"{_op} G12", _pk, False, False, *_g12)
    _add(f"{k}_g12w", f"{_op} G12w", _pk, True, True, *_g12w)


def options() -> list[str]:
    return [CUSTOM] + list(PRESETS)


def get(key: str | None) -> dict | None:
    return PRESETS.get(str(key or ""))


def prices_for(cfg: dict) -> dict[str, float] | None:
    """{"peak","off_peak"} z wybranej taryfy (brutto albo netto wg `tariff_prices_gross`) albo None (taryfa „własna”)."""
    p = get(cfg.get("tariff_preset"))
    if not p or p.get("dynamic"):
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
_dyn("dyn_tauron", "Tauron Ceny Dynamiczne (RDN + 0,11 zł)", 0.0892, _DIST["Tauron"])
_dyn("dyn_pge", "PGE Dynamiczna energia (RDN + 0,11 zł)", 0.0905, _DIST["PGE"])
_dyn("dyn_enea", "Enea Ceny Dynamiczne (RDN + 0,107 zł)", 0.0870, _DIST["Enea"])
_dyn("dyn_energa", "Energa dynamiczna (RDN + 0,15 zł)", 0.1220, _DIST["Energa"])
for _op in ("Tauron", "PGE", "Enea", "Energa"):
    _dyn(f"pstryk_{_op.lower()}", f"Pstryk (marża 0,08 zł) w sieci {_op}", 0.08, _DIST[_op])
for _k, _v in DYNAMIC.items():
    PRESETS[_k] = {"label": _v["label"], "peaks": "brak", "weekend_offpeak": False, "holiday_offpeak": False,
                   "peak": 0.0, "off": 0.0, "dynamic": True}


def is_dynamic(cfg: dict) -> bool:
    return str(cfg.get("tariff_preset") or "") in DYNAMIC


def has_preset(cfg: dict) -> bool:
    return get(cfg.get("tariff_preset")) is not None


def dynamic_fit(cfg: dict) -> dict | None:
    """Gotowy model ceny zakupu `a × RCE + b` dla taryfy dynamicznej (zamiast uczenia z prawdziwych cen)."""
    d = DYNAMIC.get(str(cfg.get("tariff_preset") or ""))
    if not d:
        return None
    k = VAT if cfg.get("tariff_prices_gross", True) else 1.0
    b = round(((d["mark_net"] + AKCYZA) * VAT + d["dist"]) / (1.0 if k == VAT else VAT), 4)
    return {"a": round(k, 4), "b": [b] * 24, "rmse": None, "quality": "szacunek", "days": 0, "pairs": 0, "b_free": None, "preset": True}
