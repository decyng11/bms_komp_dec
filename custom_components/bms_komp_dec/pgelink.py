"""Połączenie EMS z kontem PGE: przechowywanie loginu, pobieranie raz na dobę, faktury do porównania, przypomnienie o płatności.

Login i hasło leżą w osobnym magazynie (.storage/bms_komp_dec_pge, plik tylko dla HA), poza stanem EMS — nie trafiają więc
do diagnostyki, eksportu ustawień, encji ani dziennika. Ostrożnie z PGE, żeby nie zablokowało konta: automatycznie raz na dobę,
po błędzie sieci przerwa 6 h, po limicie zapytań 48 h, a po odrzuconym logowaniu żadnych prób do ponownego wpisania hasła.
"""
from __future__ import annotations

import asyncio
import logging
import random
import uuid
from datetime import date, datetime
from typing import Any

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import energybill, pgeebok
from .helpers import is_num, is_ts

_LOGGER = logging.getLogger(__name__)

DAY_S = 86400.0
JITTER_S = 3600.0            # rozrzut, żeby instalacje nie odpytywały PGE o tej samej porze
RETRY_S = 6 * 3600.0
LIMIT_S = 48 * 3600.0
MANUAL_GAP_S = 600.0         # „Pobierz teraz”
LOGIN_GAP_S = 60.0           # między logowaniami i przełączeniami konta
BAD_LIMIT = 3                # tyle złych haseł z rzędu…
BAD_BLOCK_S = 3600.0         # …i godzina przerwy (PGE blokuje konta po serii prób)
REMIND_DAYS = 3
AUTH_TEXT = ("PGE odrzuciło logowanie — sprawdź e-mail i hasło. Jeśli są dobre, zaloguj się raz na ebok.gkpge.pl "
             "(PGE bywa, że każe potwierdzić SMS-em lub mailem) i spróbuj ponownie.")


def _store(hass):
    return Store(hass, 1, "bms_komp_dec_pge", private=True)


async def async_forget(hass) -> None:
    await _store(hass).async_remove()


def _date_ok(v: Any) -> bool:
    try:
        date.fromisoformat(v)
    except (TypeError, ValueError):
        return False
    return True


def clean(data: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: pola o złym typie odpadają, reszta (w tym hasło) zostaje."""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    for k in ("email", "password", "device_id", "error", "reminded"):
        if k in out and not isinstance(out[k], str):
            del out[k]
    for k in ("last_ok", "next_ts", "last_try"):
        if k in out and not is_ts(out[k]):
            del out[k]
    for k in ("amount", "bank_kwh"):
        if out.get(k) is not None and not is_num(out[k]):
            out[k] = None
    if out.get("due") is not None and not _date_ok(out["due"]):
        out["due"] = None
    if "need_login" in out:
        out["need_login"] = bool(out["need_login"])
    if "account_id" in out and not isinstance(out["account_id"], (str, int, type(None))):
        out["account_id"] = None
    lists = {"accounts": lambda a: isinstance(a, dict) and isinstance(a.get("id"), (str, int)) and isinstance(a.get("label"), str),
             "invoices": lambda a: isinstance(a, dict),
             "dismissed": lambda a: isinstance(a, list) and len(a) == 2 and all(isinstance(x, str) for x in a)}
    for k, ok in lists.items():
        if k in out:
            out[k] = [x for x in out[k] if ok(x)] if isinstance(out[k], list) else []
    return out


class PgeLink:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._store = _store(rt.hass)
        self.data: dict[str, Any] = {}
        self.request = self._http
        self._lock = asyncio.Lock()
        self._task = None
        self._login_after = 0.0
        self._bad = 0                # odrzucone logowania z rzędu

    async def async_load(self) -> None:
        self.data = clean(await self._store.async_load())

    async def _save(self) -> None:
        await self._store.async_save(dict(self.data))

    async def _http(self, method: str, url: str, json: Any = None, headers: dict | None = None):
        import aiohttp
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        session = async_get_clientsession(self.rt.hass)
        # bez przekierowań: hasło nie może zostać wysłane pod inny adres
        async with session.request(method, url, json=json, headers=headers, allow_redirects=False,
                                   timeout=aiohttp.ClientTimeout(total=20)) as resp:
            try:
                data = await resp.json(content_type=None)
            except ValueError:
                data = None
            return resp.status, data

    # ------------------------------------------------------------------ odczyt
    @property
    def connected(self) -> bool:
        return bool(self.data.get("password") and self.data.get("email"))

    @staticmethod
    def _iso(ts: Any) -> str | None:
        return dt_util.as_local(datetime.fromtimestamp(float(ts), tz=dt_util.now().tzinfo)).isoformat(timespec="minutes") if ts else None

    def status(self, now: datetime) -> dict[str, Any]:
        d = self.data
        mail = str(d.get("email") or "")
        name, _, host = mail.partition("@")
        accounts = [{"id": a["id"], "label": a["label"]} for a in d.get("accounts") or []]
        current = next((a["label"] for a in accounts if a["id"] == d.get("account_id")), None)
        return {"connected": self.connected, "email": (name[:2 if len(name) > 2 else 1] + "•••" + ("@" + host if host else "")) if mail else "",
                "accounts": accounts, "account": current, "account_id": d.get("account_id"),
                "amount": d.get("amount"), "due": d.get("due"), "bank_kwh": d.get("bank_kwh"),
                "invoices": len(d.get("invoices") or []), "last_ok": self._iso(d.get("last_ok")),
                "next": self._iso(d.get("next_ts")) if self.connected and not d.get("need_login") and d.get("account_id") is not None else None,
                "error": d.get("error") or "", "need_login": bool(d.get("need_login"))}

    def summary(self) -> dict[str, Any] | None:
        """Skrót do zakładki Rachunek."""
        d = self.data
        if not self.connected or not d.get("last_ok"):
            return None
        return {"amount": d.get("amount"), "due": d.get("due"), "bank_kwh": d.get("bank_kwh"), "fetched": self._iso(d.get("last_ok"))}

    # ------------------------------------------------------------------ działania użytkownika
    async def login(self, email: str, password: str, now: datetime) -> dict[str, Any]:
        email, password = str(email or "").strip(), str(password or "")
        if not email or not password:
            raise ValueError("Podaj e-mail i hasło do PGE eBOK")
        ts = now.timestamp()
        if ts < self._login_after:
            raise ValueError("Za dużo nieudanych prób — spróbuj ponownie za godzinę" if self._login_after - ts > LOGIN_GAP_S
                             else "Odczekaj minutę przed kolejną próbą logowania")
        async with self._lock:
            device = self.data.get("device_id") or str(uuid.uuid4())      # stały: nowy przy każdym logowaniu PGE uznałoby za nowe urządzenie
            try:
                accounts, got = await pgeebok.fetch(self.request, email, password, device, None)
            except pgeebok.PgeError as err:
                bad = isinstance(err, pgeebok.PgeAuthError)
                self._bad += 1 if bad else 0
                self._login_after = ts + (BAD_BLOCK_S if self._bad >= BAD_LIMIT else LOGIN_GAP_S)
                raise ValueError(AUTH_TEXT if bad else f"Nie udało się połączyć: {err}") from None
            self._bad, self._login_after = 0, ts + LOGIN_GAP_S
            self.data = {"email": email, "password": password, "device_id": device, "dismissed": self.data.get("dismissed") or [],
                         "account_id": None, "error": "", "need_login": False, "last_try": ts}
            self._accounts(accounts)
            if got is not None:
                self._apply(got, ts)
            await self._save()
        self.rt.log.add("command", "Połączono z kontem PGE (ręcznie)", "ok")
        return self.status(now)

    async def choose(self, account_id: Any, now: datetime) -> dict[str, Any]:
        if not any(a["id"] == account_id for a in self.data.get("accounts") or []):
            raise ValueError("Nie ma takiego konta rozliczeniowego")
        if self.data.get("need_login"):
            raise ValueError("Zaloguj się ponownie — PGE odrzuciło ostatnie logowanie")
        current = self.data.get("account_id")
        if account_id == current:
            return self.status(now)
        if current is not None and now.timestamp() - float(self.data.get("last_try") or 0) < LOGIN_GAP_S:
            raise ValueError("Dane pobrano przed chwilą — zmień konto za minutę")
        for k in ("amount", "due", "bank_kwh", "invoices", "last_ok", "reminded"):
            self.data.pop(k, None)
        self.data["account_id"] = account_id
        await self._fetch(now)
        return self.status(now)

    async def refresh(self, now: datetime, manual: bool = False) -> dict[str, Any]:
        d = self.data
        if not self.connected:
            raise ValueError("Najpierw zaloguj się do PGE")
        if d.get("need_login"):
            raise ValueError("Zaloguj się ponownie — PGE odrzuciło ostatnie logowanie")
        if d.get("account_id") is None:
            raise ValueError("Najpierw wybierz konto rozliczeniowe")
        if manual and now.timestamp() - float(d.get("last_try") or 0) < MANUAL_GAP_S:
            raise ValueError("Dane pobrano przed chwilą — spróbuj za 10 minut")
        await self._fetch(now)
        return self.status(now)

    async def disconnect(self) -> dict[str, Any]:
        async with self._lock:
            self.data = {k: self.data[k] for k in ("device_id", "dismissed") if k in self.data}
            await self._save()
        self.rt.log.add("command", "Rozłączono konto PGE i usunięto zapisane hasło (ręcznie)", "ok")
        return self.status(dt_util.now())

    def dismiss(self, key: tuple[str, str]) -> None:
        """Faktura z PGE usunięta przez użytkownika — nie przywracać przy następnym pobraniu."""
        items = [x for x in self.data.get("dismissed") or [] if x != list(key)]
        self.data["dismissed"] = (items + [list(key)])[-200:]
        self.rt.hass.async_create_task(self._save())

    # ------------------------------------------------------------------ pobieranie
    def _accounts(self, accounts: list[dict]) -> None:
        self.data["accounts"] = [{"id": a["id"], "label": pgeebok.account_label(a)} for a in accounts]

    def _apply(self, got: dict, ts: float) -> None:
        self.data.update(got)
        self.data.update(last_ok=ts, error="", next_ts=ts + DAY_S + random.uniform(0, JITTER_S))
        self._import(got.get("invoices") or [])

    def _import(self, found: list[dict]) -> None:
        """Dopisuje faktury z PGE do porównania z licznikami. Wpis ręczny z tym samym okresem ma pierwszeństwo."""
        cur = [x for x in (energybill.clean_invoice(v) for v in self.rt.state.get("invoices") or []) if x]
        items = {(x["from"], x["to"]): x for x in cur}
        skip = {tuple(x) for x in self.data.get("dismissed") or []}
        for raw in found:
            inv = energybill.clean_invoice(dict(raw, src="pge"))
            if not inv:
                continue
            key = (inv["from"], inv["to"])
            if key in skip or (key in items and items[key].get("src") != "pge"):
                continue
            items[key] = inv
        new = [items[k] for k in sorted(items, reverse=True)][:energybill.MAX_INVOICES]
        if new != cur:
            self.rt.state["invoices"] = new
            self.rt._save_state()

    async def _fetch(self, now: datetime) -> None:
        async with self._lock:
            d, ts = self.data, now.timestamp()
            if not self.connected:
                return
            d["last_try"] = ts
            try:
                accounts, got = await pgeebok.fetch(self.request, d["email"], d["password"], d["device_id"], d.get("account_id"))
                self._accounts(accounts)
                if got is not None:
                    self._apply(got, ts)
            except pgeebok.PgeAuthError:
                d.update(need_login=True, error=AUTH_TEXT)
                self.rt.log.add("command", "PGE odrzuciło logowanie — kolejnych prób nie będzie do ponownego zalogowania", "warn")
            except pgeebok.PgeError as err:
                wait = LIMIT_S if isinstance(err, pgeebok.PgeLimitError) else RETRY_S
                d.update(error=f"{err}. Ponowię za {wait / 3600:.0f} h.", next_ts=ts + wait)
                _LOGGER.warning("EMS PGE: %s", err)
            except Exception as err:  # noqa: BLE001 — tylko rodzaj błędu: treść mogłaby zawierać żądanie z hasłem
                d.update(error=f"Nieoczekiwany błąd ({type(err).__name__}). Ponowię za {RETRY_S / 3600:.0f} h.", next_ts=ts + RETRY_S)
                _LOGGER.error("EMS PGE: pobieranie nieudane (%s)", type(err).__name__)
            await self._save()

    async def wait(self) -> None:
        if self._task is not None:
            await self._task

    async def tick(self, now: datetime) -> None:
        d = self.data
        if not self.connected:
            return
        busy = self._task is not None and not self._task.done()
        if not busy and not d.get("need_login") and d.get("account_id") is not None and now.timestamp() >= float(d.get("next_ts") or 0):
            d["next_ts"] = now.timestamp() + RETRY_S            # zanim zadanie ruszy — bez podwójnego startu
            self._task = self.rt.hass.async_create_task(self._fetch(now))
        await self._remind(now)

    async def _remind(self, now: datetime) -> None:
        d = self.data
        local = dt_util.as_local(now)
        due, amount = d.get("due"), d.get("amount")
        if not due or not amount or amount <= 0 or d.get("reminded") == due or not 9 <= local.hour < 21:
            return
        if now.timestamp() - float(d.get("last_ok") or 0) > 2 * DAY_S:
            return                                             # stare dane: rachunek mógł być już zapłacony
        try:
            left = (date.fromisoformat(due) - local.date()).days
        except ValueError:
            return
        if not 0 <= left <= REMIND_DAYS:
            return
        d["reminded"] = due
        await self._save()
        when = "dziś" if left == 0 else "jutro" if left == 1 else f"za {left} dni"
        money = f"{amount:.2f}".replace(".", ",")
        text = f"Do zapłaty {money} zł, termin {when} ({due[8:10]}.{due[5:7]})."
        await self.rt.monitor.notifier.send("pge_due", "🧾 EMS: rachunek PGE do zapłaty", text, key="pge_due", level="info")
