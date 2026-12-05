"""Eksport danych prognoz do pliku (do backtestu: tools/backtest_forecasts.py).

Jeden plik JSON z historią zużycia (sumy dobowe, profile godzinowe, temperatury, zachmurzenie) i historią prognoz PV
(prognozy z każdego horyzontu, wykonanie, bieżące sumy godzinowe). Są w nim wyłącznie liczby i daty: bez adresów, nazw
encji, numerów seryjnych, haseł i ustawień. Część czysta (bez HA): `build`."""
from __future__ import annotations

from typing import Any

FORMAT = "bms_komp_dec_forecast_export"
VERSION = 1
LOAD_KEYS = ("days", "profiles", "temperatures", "clouds", "wind", "humidity", "forecast_history", "model_history")


def _plain(v: Any) -> Any:
    """Kopia samych danych JSON: słowniki, listy, liczby skończone, napisy; reszta (nan, obiekty) znika."""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, (int, float)):
        return v if v == v and v not in (float("inf"), float("-inf")) else None
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return None


def build(load_forecaster: Any, insights: Any, app_version: str, stamp: str) -> dict[str, Any]:
    """Dokument eksportu; brak jednej z części nie psuje drugiej."""
    load: dict[str, Any] = {}
    if load_forecaster is not None:
        for k in LOAD_KEYS:
            v = getattr(load_forecaster, k, None)
            if v:
                load[k] = _plain(v)
        away = getattr(load_forecaster, "away", None)
        if away:
            load["away"] = sorted(str(a) for a in away)
    ins: dict[str, Any] = {}
    if insights is not None:
        for k in ("fc", "hours"):
            v = getattr(insights, k, None)
            if v:
                ins[k] = _plain(v)
    return {
        "format": FORMAT,
        "version": VERSION,
        "app_version": app_version,
        "exported": stamp,
        "load": load,
        "insights": ins,
        "counts": {"load_days": len(load.get("days", {})), "pv_days": len(ins.get("fc", {})),
                   "hour_buckets": len(ins.get("hours", {}))},
    }


def filename(stamp: str) -> str:
    digits = "".join(c for c in stamp[:16] if c.isdigit())
    return f"ems_dane_prognoz_{digits or 'plik'}.json"
