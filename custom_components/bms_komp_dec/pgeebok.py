"""Klient konta PGE (interfejs aplikacji mobilnej mBOK): faktury, kwota do zapłaty, termin, bank energii.

Czysta logika bez Home Assistanta: żądania wykonuje przekazana funkcja ``request(method, url, json=, headers=) -> (status, dane)``.
To NIE jest oficjalne, udokumentowane API — PGE może je w każdej chwili zmienić albo zablokować.

Adresy, format logowania i rozbiór odpowiedzi na podstawie PGE_sensor (https://github.com/procaktomasz/PGE_sensor),
Copyright (c) 2026 Tomasz Procak, licencja MIT — pełny tekst w THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import asyncio
import math
from datetime import date
from typing import Any

HOST = "https://mbok-services.gkpge.pl"
AUTH_URL = HOST + "/authorization-service/api/auth/login"
ACCOUNTS_URL = HOST + "/billing-service-v1/billingAccounts/filter"
PAGE_SIZE, MAX_PAGES, MAX_HISTORY = 100, 10, 240
_HEADERS = {"User-Agent": "okhttp/4.9.2", "Content-Type": "application/json", "Accept": "application/json"}


class PgeError(Exception):
    """Błąd tymczasowy (sieć, przerwa techniczna, nieznana odpowiedź). Komunikat nie zawiera danych logowania."""


class PgeAuthError(PgeError):
    """PGE odrzuciło logowanie — nie ponawiać bez udziału użytkownika (ryzyko blokady konta)."""


class PgeLimitError(PgeError):
    """PGE ogranicza liczbę zapytań — długa przerwa."""


# ------------------------------------------------------------------ rozbiór danych
def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _day(v: Any) -> str | None:
    try:
        return date.fromisoformat(str(v or "")[:10]).isoformat()
    except ValueError:
        return None


def _docs(docs: Any) -> list[dict]:
    return [d for d in (docs if isinstance(docs, list) else []) if isinstance(d, dict)]


def _key(d: dict) -> tuple[str, str]:
    return str(d.get("creationDate") or ""), str(d.get("issueDate") or "")


def _single_ppm(d: dict) -> dict | None:
    """Jedyny punkt poboru na fakturze; przy kilku nie zgadujemy, który jest który."""
    p = d.get("ppmConsumptions")
    return p[0] if isinstance(p, list) and len(p) == 1 and isinstance(p[0], dict) else None


def invoices(docs: Any) -> list[dict[str, Any]]:
    """Rzeczywiste faktury z okresem i kWh (bez prognoz); korekta tego samego okresu zastępuje starszą. Najnowsze najpierw."""
    best: dict[tuple[str, str], tuple[tuple[str, str], dict]] = {}
    for d in _docs(docs):
        ppm = _single_ppm(d)
        if d.get("documentType") != "INVOICE" or ppm is None:
            continue
        d0, d1 = _day(ppm.get("billingPeriodFrom")), _day(ppm.get("billingPeriodTo"))
        if not d0 or not d1 or d1 < d0:
            continue
        imp = _num(ppm.get("consumptionValue"))
        exp = _num(ppm.get("feedInValue")) if d.get("prosument") is not False else None
        imp = None if imp is None or imp < 0 else imp
        exp = None if exp is None or exp < 0 else exp
        if imp is None and exp is None:
            continue
        k = _key(d)
        if (d0, d1) not in best or k >= best[(d0, d1)][0]:
            best[(d0, d1)] = (k, {"from": d0, "to": d1, "import_kwh": imp, "export_kwh": exp})
    return [best[k][1] for k in sorted(best, reverse=True)]


def _kind(doc_type: str) -> str:
    return "prognoza" if doc_type.startswith("PREPAYMENT") else "korekta" if "CORRECT" in doc_type else "faktura"


def _invoice_docs(docs: Any) -> list[dict]:
    return [d for d in _docs(docs) if str(d.get("documentType") or "").endswith("INVOICE")]


def _ppms(d: dict) -> list[dict]:
    p = d.get("ppmConsumptions")
    return [x for x in p if isinstance(x, dict)] if isinstance(p, list) else []


def history(docs: Any) -> list[dict[str, Any]]:
    """Wszystkie faktury z PGE (także prognozy, korekty i faktury bez odczytu) — do listy i powiadomień. Najnowsze najpierw.
    kWh tylko przy jednej pozycji odczytu: przy kilku nie wiemy, czy to strefy, podokresy czy punkty, więc nie sumujemy."""
    found: dict[str, dict[str, Any]] = {}
    for d in _invoice_docs(docs):
        ident = d.get("documentId") or d.get("documentNumber")
        if ident is None:
            continue
        ppms = _ppms(d)
        starts = [x for x in (_day(p.get("billingPeriodFrom")) for p in ppms) if x]
        ends = [x for x in (_day(p.get("billingPeriodTo")) for p in ppms) if x]
        d0, d1 = (min(starts), max(ends)) if starts and ends and min(starts) <= max(ends) else (None, None)
        ppm = _single_ppm(d)
        imp = _num(ppm.get("consumptionValue")) if ppm else None
        exp = _num(ppm.get("feedInValue")) if ppm and d.get("prosument") is not False else None
        found[str(ident)] = {"id": str(ident), "number": str(d.get("documentNumber") or ""), "kind": _kind(str(d["documentType"])),
                             "issued": _day(d.get("creationDate")) or _day(d.get("issueDate")), "from": d0, "to": d1,
                             "import_kwh": None if imp is None or imp < 0 else imp, "export_kwh": None if exp is None or exp < 0 else exp,
                             "amount": _num(d.get("totalAmount"))}
    return sorted(found.values(), key=lambda x: (x["issued"] or "", x["to"] or "", x["id"]), reverse=True)[:MAX_HISTORY]


def counts(docs: Any) -> dict[str, int]:
    """Ile PGE zwróciło dokumentów i faktur — żeby było widać, dlaczego jakiejś brakuje w porównaniu."""
    inv = _invoice_docs(docs)
    return {"docs": len(_docs(docs)), "invoices": len(inv), "no_kwh": sum(1 for d in inv if _single_ppm(d) is None)}


def due_date(docs: Any) -> str | None:
    """Najbliższy termin płatności spośród dokumentów z kwotą do zapłaty."""
    days = [_day(d.get("paymentDueDate")) for d in _docs(docs) if (_num(d.get("amountToPay")) or 0) > 0]
    return min((x for x in days if x), default=None)


def bank_total(storage: Any) -> float | None:
    """Energia do odebrania z banku (opusty): suma stref po współczynniku; None, gdy którejś strefy brakuje."""
    zones = storage.get("zones") if isinstance(storage, dict) else None
    if not isinstance(zones, dict):
        return None
    total, seen = 0.0, 0
    for name in ("Strefa 1", "Strefa 2"):
        if name not in zones and f"{name} w sumie" not in zones:
            continue
        z = zones.get(name) or zones.get(f"{name} w sumie")
        s = z.get("dataWarehouseSummary") if isinstance(z, dict) else None
        raw, factor = (_num(s.get("leftEnergyAmountSum")), _num(s.get("factor"))) if isinstance(s, dict) else (None, None)
        if raw is None or factor is None or raw < 0 or not 0 < factor <= 1:
            return None
        total, seen = total + raw * factor, seen + 1
    return round(total, 2) if seen else None


def account_label(acc: dict) -> str:
    """Opis konta do wyboru: adres punktu poboru (jeśli PGE go podaje) i numer konta."""
    places = []
    ppms = acc.get("ppms")
    for p in ppms if isinstance(ppms, list) else []:
        if not isinstance(p, dict):
            continue
        street = " ".join(str(p.get(k) or "").strip() for k in ("street", "buildingNumber")).strip()
        place = str(p.get("address") or "").strip() or ", ".join(x for x in (street, str(p.get("city") or "").strip()) if x)
        if place:
            places.append(place)
    label = " / ".join(dict.fromkeys(places))
    number = acc.get("accountNumber") or acc.get("consumerNumber") or acc.get("number") or acc.get("id")
    label = f"{label} · konto {number}" if label else f"Konto {number}"
    return label + (" · prosument" if acc.get("prosument") else "") + (" · archiwalne" if acc.get("archived") else "")


# ------------------------------------------------------------------ pobieranie
async def _call(request, method: str, url: str, *, token: str | None = None, body: dict | None = None) -> dict:
    headers = dict(_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        status, data = await request(method, url, json=body, headers=headers)
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 — treść wyjątku może zawierać żądanie, więc tylko jego rodzaj
        raise PgeError(f"brak połączenia z PGE ({type(err).__name__})") from None
    if status == 429:
        raise PgeLimitError("PGE ogranicza liczbę zapytań")
    if url == AUTH_URL and status in (400, 401, 403):
        raise PgeAuthError("PGE odrzuciło logowanie")
    if status != 200 or not isinstance(data, dict):
        raise PgeError(f"PGE odpowiedziało błędem {status}")
    return data


async def _documents(request, token: str, account_id: Any) -> list[dict]:
    """Wszystkie dokumenty konta, strona po stronie (stare faktury). Powtórzona strona kończy czytanie."""
    out: list[dict] = []
    previous = None
    for page in range(MAX_PAGES):
        url = f"{HOST}/mbok-service-v1/billingAccounts/{account_id}/documents/filter?pageNo={page}&pageSize={PAGE_SIZE}"
        got = _docs((await _call(request, "POST", url, token=token, body={})).get("documents"))
        if got == previous:
            break
        out += got
        if len(got) < PAGE_SIZE:
            break
        previous = got
    return out


async def fetch(request, email: str, password: str, device_id: str, account_id: Any) -> tuple[list[dict], dict | None]:
    """Loguje się i pobiera dane jednego konta. Zwraca (konta, dane); dane = None, gdy trzeba najpierw wybrać konto."""
    login = await _call(request, "POST", AUTH_URL, body={"email": email, "password": password, "deviceId": device_id,
                                                          "deviceName": "Home Assistant", "platform": "Android"})
    token = login.get("accessToken")
    if not isinstance(token, str) or not token:
        raise PgeError("PGE nie zwróciło tokenu logowania")
    raw = (await _call(request, "POST", ACCOUNTS_URL, token=token, body={})).get("billingAccounts")
    accounts = sorted((a for a in raw or [] if isinstance(a, dict) and a.get("id") is not None),
                      key=lambda a: (bool(a.get("archived")), not a.get("defaultAccount")))
    if not accounts:
        raise PgeError("na tym koncie PGE nie ma rachunków do odczytu")
    if account_id is None:
        active = [a for a in accounts if not a.get("archived")] or accounts
        if len(active) != 1:
            return accounts, None
        account_id = active[0]["id"]
    elif not any(a["id"] == account_id for a in accounts):
        raise PgeError("wybrane konto rozliczeniowe zniknęło — zaloguj się ponownie")
    balance = await _call(request, "GET", f"{HOST}/billing-service-v1/billingAccounts/{account_id}/balance", token=token)
    docs = await _documents(request, token, account_id)
    amount = _num(balance.get("totalAmount"))
    data = {"account_id": account_id, "amount": amount, "due": due_date(docs) if (amount or 0) > 0 else None,
            "invoices": invoices(docs), "history": history(docs), "counts": counts(docs), "bank_kwh": None}
    actual = [d for d in docs if d.get("documentType") == "INVOICE" and _single_ppm(d) and d.get("prosument") is True]
    if actual:
        doc = max(actual, key=lambda d: (str(_single_ppm(d).get("billingPeriodTo") or ""), _key(d)))
        ppm_id = (_single_ppm(doc).get("ppm") or {}).get("id")
        if doc.get("documentId") and ppm_id:
            try:
                data["bank_kwh"] = bank_total(await _call(
                    request, "GET", f"{HOST}/mbok-service-v1/billingAccountsDocument/{int(doc['documentId'])}/datawarehouse/{int(ppm_id)}", token=token))
            except PgeLimitError:
                raise
            except (PgeError, TypeError, ValueError):
                pass                                           # bank jest dodatkiem — brak nie psuje reszty
    return accounts, data
