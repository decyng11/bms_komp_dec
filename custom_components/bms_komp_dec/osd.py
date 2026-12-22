"""Licznik operatora sieci (OSD): wspólne błędy, odczyt liczb i składanie doby z godzin. Bez Home Assistanta.

Klienci operatorów dostają funkcję ``request(method, url, data=, json=, headers=) -> (status, tekst, nagłówek Location)``,
która trzyma ciasteczka, ale NIE podąża za przekierowaniami — o tym, gdzie wolno pójść, decyduje klient.
"""
from __future__ import annotations

import asyncio
import math
from typing import Any

MIN_HOURS = 23               # doba z mniejszą liczbą godzin jest niepełna (przy zmianie czasu na letni ma 23)


class OsdError(Exception):
    """Błąd tymczasowy (sieć, przerwa, nieznana odpowiedź). Komunikat nie zawiera danych logowania."""
    partial: dict | None = None      # dni pobrane, zanim wystąpił błąd


class OsdAuthError(OsdError):
    """Operator odrzucił logowanie — nie ponawiać bez udziału użytkownika (ryzyko blokady konta)."""


class OsdLimitError(OsdError):
    """Operator ogranicza liczbę zapytań — długa przerwa."""


async def call(request, operator: str, method: str, url: str, *, data: dict | None = None, json: Any = None,
               headers: dict | None = None) -> tuple[int, str, str | None]:
    try:
        status, text, location = await request(method, url, data=data, json=json, headers=headers)
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 — treść wyjątku może zawierać żądanie, więc tylko jego rodzaj
        raise OsdError(f"brak połączenia z serwisem {operator} ({type(err).__name__})") from None
    if status == 429:
        raise OsdLimitError(f"{operator} ogranicza liczbę zapytań")
    return status, text or "", location


def value(v: Any) -> float | None:
    """kWh z jednej godziny; None dla braku i śmieci."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) and 0 <= x <= 1000 else None


def day_row(imp: dict, exp: dict) -> list[float | None] | None:
    """[pobór, oddanie, pobór po bilansowaniu, oddanie po bilansowaniu] z godzin {klucz: kWh}; None = doba niepełna.

    Same zera to u operatora „jeszcze nie ma danych”, a nie doba bez prądu, więc też są pomijane.
    """
    if len(imp) < MIN_HOURS:
        return None
    total_in = sum(imp.values())
    full = len(exp) >= MIN_HOURS
    total_out = sum(exp.values()) if full else None
    if not total_in and not total_out:
        return None
    if not full:
        return [round(total_in, 3), None, None, None]
    keys = set(imp) | set(exp)
    bal_in = sum(max(0.0, imp.get(k, 0.0) - exp.get(k, 0.0)) for k in keys)
    bal_out = sum(max(0.0, exp.get(k, 0.0) - imp.get(k, 0.0)) for k in keys)
    return [round(total_in, 3), round(total_out, 3), round(bal_in, 3), round(bal_out, 3)]
