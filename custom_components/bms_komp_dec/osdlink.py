"""Licznik operatora sieci w EMS (Tauron, Enea): hasło, pobieranie raz na dobę i porównanie z pomiarem EMS.

Login i hasło leżą w osobnym magazynie (.storage/bms_komp_dec_osd, plik tylko dla HA), poza stanem EMS — nie trafiają więc
do diagnostyki, eksportu ustawień, encji ani dziennika. Ostrożnie z operatorem, żeby nie zablokował konta: raz na dobę rano,
po błędzie przerwa 6 h, po limicie zapytań 48 h, a po odrzuconym logowaniu żadnych prób do ponownego wpisania hasła.
"""
from __future__ import annotations

import asyncio
import logging
import random
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import energybill, osd, osdenea, osdtauron
from .helpers import is_num, is_ts

_LOGGER = logging.getLogger(__name__)

PROVIDERS = {"tauron": osdtauron, "enea": osdenea}
BACKFILL_DAYS = {"tauron": 35, "enea": 62}      # Tauron to dwa zapytania na dobę, Enea dwa na cały zakres
LATE_DAYS = 10                                  # tyle czekamy na spóźnione dane
KEEP_DAYS = 420
RETRY_S = 6 * 3600.0
LIMIT_S = 48 * 3600.0
MANUAL_GAP_S = 600.0
LOGIN_GAP_S = 60.0
BAD_LIMIT = 3
BAD_BLOCK_S = 3600.0
MORNING_H = 7                                   # dane za wczoraj pojawiają się w nocy
JITTER_S = 7200.0
AUTH_TEXT = ("{name} odrzucił logowanie — sprawdź login i hasło. Jeśli są dobre, zaloguj się raz na stronie operatora "
             "i spróbuj ponownie.")


def _store(hass):
    return Store(hass, 1, "bms_komp_dec_osd", private=True)


async def async_forget(hass) -> None:
    await _store(hass).async_remove()


def _day_ok(row: Any) -> bool:
    """[pobór, oddanie, po bilansowaniu pobór, oddanie] — jak z osd.day_row."""
    if not (isinstance(row, list) and len(row) == 4 and is_num(row[0]) and all(x is None or is_num(x) for x in row[1:])):
        return False
    return row[1] is None or (is_num(row[2]) and is_num(row[3]))


def clean(data: Any) -> dict[str, Any]:
    """Zapis po uszkodzeniu: pola o złym typie odpadają, reszta (w tym hasło) zostaje."""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    for k in ("provider", "user", "password", "tariff", "error"):
        if k in out and not isinstance(out[k], str):
            del out[k]
    for k in ("last_ok", "next_ts", "last_try"):
        if k in out and not is_ts(out[k]):
            del out[k]
    for k in ("need_login", "backfilled"):
        if k in out:
            out[k] = bool(out[k])
    if "meters" in out:
        meters = out["meters"] if isinstance(out["meters"], list) else []
        out["meters"] = [m for m in meters if isinstance(m, dict) and isinstance(m.get("id"), (str, int))
                         and isinstance(m.get("label"), str)]
    if "meter_id" in out and not isinstance(out["meter_id"], (str, int, type(None))):
        out["meter_id"] = None
    if "days" in out:
        days = out["days"] if isinstance(out["days"], dict) else {}
        out["days"] = {k: v for k, v in days.items() if isinstance(k, str) and _day_ok(v)}
    return out


class OsdLink:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._store = _store(rt.hass)
        self.data: dict[str, Any] = {}
        self.session = self._session
        self.pause = asyncio.sleep
        self._lock = asyncio.Lock()
        self._task = None
        self._login_after = 0.0
        self._bad = 0

    async def async_load(self) -> None:
        self.data = clean(await self._store.async_load())

    async def _save(self) -> None:
        await self._store.async_save(dict(self.data))

    def _session(self):
        """Osobna sesja (własne ciasteczka) na jedno pobranie: (request, zamknij)."""
        import aiohttp
        from homeassistant.helpers.aiohttp_client import async_create_clientsession
        session = async_create_clientsession(self.rt.hass, auto_cleanup=False)

        async def request(method: str, url: str, data: dict | None = None, json: Any = None, headers: dict | None = None):
            # bez przekierowań: o tym, czy wolno pójść dalej, decyduje klient operatora
            async with session.request(method, url, data=data, json=json, headers=headers, allow_redirects=False,
                                       timeout=aiohttp.ClientTimeout(total=30)) as resp:
                return resp.status, await resp.text(errors="replace"), resp.headers.get("Location")

        return request, session.detach

    # ------------------------------------------------------------------ odczyt
    @property
    def connected(self) -> bool:
        return bool(self.data.get("password") and self.data.get("user") and self.data.get("provider") in PROVIDERS)

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    @staticmethod
    def _iso(ts: Any) -> str | None:
        return dt_util.as_local(datetime.fromtimestamp(float(ts), tz=dt_util.now().tzinfo)).isoformat(timespec="minutes") if ts else None

    def _meter_label(self) -> str | None:
        return next((m["label"] for m in self.data.get("meters") or [] if m["id"] == self.data.get("meter_id")), None)

    def status(self, now: datetime) -> dict[str, Any]:
        d = self.data
        name, _, host = str(d.get("user") or "").partition("@")
        masked = (name[:2 if len(name) > 2 else 1] + "•••" + ("@" + host if host else "")) if name else ""
        days = d.get("days") or {}
        ready = self.connected and not d.get("need_login") and d.get("meter_id") is not None
        return {"connected": self.connected, "provider": d.get("provider") if self.connected else None, "user": masked,
                "meters": [{"id": m["id"], "label": m["label"]} for m in d.get("meters") or []],
                "meter_id": d.get("meter_id"), "meter": self._meter_label(), "tariff": d.get("tariff") or "",
                "days": len(days), "last_day": max(days) if days else None, "last_ok": self._iso(d.get("last_ok")),
                "next": self._iso(d.get("next_ts")) if ready else None, "busy": self.busy,
                "error": d.get("error") or "", "need_login": bool(d.get("need_login"))}

    def summary(self, cfg: dict[str, Any], hours: dict[str, Any], now: datetime) -> dict[str, Any] | None:
        """Blok w Rachunku: licznik operatora obok pomiaru EMS, tylko za doby pełne po obu stronach."""
        if not self.connected:
            return None
        ems: dict[str, list[float]] = {}
        for key, h in hours.items():
            rec = energybill._rec(h)
            if rec:
                x = ems.setdefault(str(key)[:10], [0, 0.0, 0.0])
                x[0] += 1
                x[1] += rec[0]
                x[2] += rec[1]
        days = self.data.get("days") or {}
        today = now.date()
        start, end = energybill.period_bounds(cfg, today)
        periods = [(start, end), (energybill.period_bounds(cfg, start - timedelta(days=1))[0], start)]
        out = []
        for a, b in periods:
            mine = {k: r for k, r in days.items() if a.isoformat() <= k < b.isoformat()}
            if not mine:
                continue
            both = [k for k in mine if k < today.isoformat() and ems.get(k, [0])[0] >= osd.MIN_HOURS]
            out_days = [k for k in both if mine[k][1] is not None]
            item: dict[str, Any] = {"start": a.isoformat(), "end": b.isoformat(), "meter_days": len(mine), "days": len(both)}
            for tag, idx, pool in (("imp", 0, both), ("exp", 1, out_days)):
                meter = round(sum(mine[k][idx] for k in pool), 2) if pool else None
                mine_ems = round(sum(ems[k][idx + 1] for k in pool), 2) if pool else None
                diff = round(mine_ems - meter, 2) if pool else None
                item.update({f"{tag}_meter": meter, f"{tag}_ems": mine_ems, f"{tag}_diff": diff,
                             f"{tag}_pct": round(diff / meter * 100, 1) if meter else None})
            item["bal_imp"] = round(sum(mine[k][2] for k in out_days), 2) if out_days else None
            item["bal_exp"] = round(sum(mine[k][3] for k in out_days), 2) if out_days else None
            out.append(item)
        return {"provider": PROVIDERS[self.data["provider"]].NAME, "tariff": self.data.get("tariff") or "",
                "last_day": max(days) if days else None, "fetched": self._iso(self.data.get("last_ok")), "periods": out}

    # ------------------------------------------------------------------ działania użytkownika
    async def _stop(self) -> None:
        if self.busy:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def login(self, provider: str, user: str, password: str, now: datetime) -> dict[str, Any]:
        mod = PROVIDERS.get(str(provider or ""))
        user, password = str(user or "").strip(), str(password or "")
        if mod is None:
            raise ValueError("Wybierz operatora")
        if not user or not password:
            raise ValueError("Podaj login i hasło")
        ts = now.timestamp()
        if ts < self._login_after:
            raise ValueError("Za dużo nieudanych prób — spróbuj ponownie za godzinę" if self._login_after - ts > LOGIN_GAP_S
                             else "Odczekaj minutę przed kolejną próbą logowania")
        await self._stop()
        async with self._lock:
            request, close = self.session()
            try:
                meters = await mod.meters(request, user, password)
            except osd.OsdError as err:
                bad = isinstance(err, osd.OsdAuthError)
                self._bad += 1 if bad else 0
                self._login_after = ts + (BAD_BLOCK_S if self._bad >= BAD_LIMIT else LOGIN_GAP_S)
                raise ValueError(AUTH_TEXT.format(name=mod.NAME) if bad else f"Nie udało się połączyć: {err}") from None
            finally:
                close()
            self._bad, self._login_after = 0, ts + LOGIN_GAP_S
            old = self.data
            same = old.get("provider") == provider and old.get("user") == user
            data = {"provider": provider, "user": user, "password": password, "error": "", "need_login": False,
                    "meters": [{"id": m["id"], "label": m["label"], "tariff": m.get("tariff", "")} for m in meters],
                    "meter_id": None, "days": {}, "backfilled": False, "tariff": ""}
            if same and any(m["id"] == old.get("meter_id") for m in meters):
                for k in ("meter_id", "days", "backfilled", "tariff", "last_ok"):
                    if k in old:
                        data[k] = old[k]
            elif len(meters) == 1:
                data["meter_id"] = meters[0]["id"]
            self.data = data
            await self._save()
        self.rt.log.add("command", f"Połączono z licznikiem operatora ({mod.NAME}, ręcznie)", "ok")
        if self.data["meter_id"] is not None:
            self._start(now)
        return self.status(now)

    async def choose(self, meter_id: Any, now: datetime) -> dict[str, Any]:
        if not any(m["id"] == meter_id for m in self.data.get("meters") or []):
            raise ValueError("Nie ma takiego licznika")
        if self.data.get("need_login"):
            raise ValueError("Zaloguj się ponownie — operator odrzucił ostatnie logowanie")
        if meter_id == self.data.get("meter_id"):
            return self.status(now)
        if self.data.get("meter_id") is not None and now.timestamp() - float(self.data.get("last_try") or 0) < LOGIN_GAP_S:
            raise ValueError("Dane pobrano przed chwilą — zmień licznik za minutę")
        await self._stop()
        for k in ("last_ok", "error"):
            self.data.pop(k, None)
        self.data.update(meter_id=meter_id, days={}, backfilled=False, tariff="")
        await self._save()
        self._start(now)
        return self.status(now)

    async def refresh(self, now: datetime) -> dict[str, Any]:
        d = self.data
        if not self.connected:
            raise ValueError("Najpierw połącz konto operatora")
        if d.get("need_login"):
            raise ValueError("Zaloguj się ponownie — operator odrzucił ostatnie logowanie")
        if d.get("meter_id") is None:
            raise ValueError("Najpierw wybierz licznik")
        if now.timestamp() - float(d.get("last_try") or 0) < MANUAL_GAP_S:
            raise ValueError("Dane pobrano przed chwilą — spróbuj za 10 minut")
        self._start(now)
        return self.status(now)

    async def disconnect(self) -> dict[str, Any]:
        await self._stop()
        async with self._lock:
            self.data = {}
            await self._save()
        self.rt.log.add("command", "Rozłączono licznik operatora i usunięto zapisane hasło (ręcznie)", "ok")
        return self.status(dt_util.now())

    # ------------------------------------------------------------------ pobieranie
    def _wanted(self, today: date) -> list[date]:
        """Doby do pobrania: przy pierwszym połączeniu całe okno, potem tylko spóźnione z ostatnich dni."""
        days = self.data.get("days") or {}
        has_export = any(r[1] is not None for r in days.values())
        out = []
        for age in range(BACKFILL_DAYS[self.data["provider"]], 0, -1):
            day = today - timedelta(days=age)
            row = days.get(day.isoformat())
            if row is None and (not self.data.get("backfilled") or age <= LATE_DAYS):
                out.append(day)
            elif row is not None and row[1] is None and has_export and age <= LATE_DAYS:
                out.append(day)
        return out

    def _apply(self, got: dict, today: date) -> None:
        days = dict(self.data.get("days") or {})
        for k, row in got.get("days", {}).items():
            if not (row[1] is None and days.get(k, [None, None])[1] is not None):
                days[k] = row
        cut = (today - timedelta(days=KEEP_DAYS)).isoformat()
        self.data["days"] = {k: v for k, v in sorted(days.items()) if k >= cut}
        if got.get("tariff"):
            self.data["tariff"] = got["tariff"]

    @staticmethod
    def _next_morning(now: datetime) -> float:
        local = dt_util.as_local(now) + timedelta(days=1)
        return local.replace(hour=MORNING_H, minute=0, second=0, microsecond=0).timestamp() + random.uniform(0, JITTER_S)

    def _start(self, now: datetime) -> None:
        if self.busy:
            return
        self.data["next_ts"] = now.timestamp() + RETRY_S            # zanim zadanie ruszy — bez podwójnego startu
        self.data["last_try"] = now.timestamp()
        self._task = self.rt.hass.async_create_task(self._fetch(now))

    async def _fetch(self, now: datetime) -> None:
        async with self._lock:
            d, ts, today = self.data, now.timestamp(), now.date()
            if not self.connected or d.get("meter_id") is None:
                return
            mod = PROVIDERS[d["provider"]]
            wanted = self._wanted(today)
            if not wanted:
                d["next_ts"] = self._next_morning(now)
                await self._save()
                return
            request, close = self.session()
            try:
                got = await mod.fetch(request, d["user"], d["password"], d["meter_id"], wanted, self.pause)
                self._apply(got, today)
                d.update(last_ok=ts, error="", backfilled=True, next_ts=self._next_morning(now))
            except osd.OsdAuthError:
                d.update(need_login=True, error=AUTH_TEXT.format(name=mod.NAME))
                self.rt.log.add("command", f"{mod.NAME} odrzucił logowanie — kolejnych prób nie będzie do ponownego zalogowania", "warn")
            except osd.OsdError as err:
                if err.partial:
                    self._apply(err.partial, today)
                wait = LIMIT_S if isinstance(err, osd.OsdLimitError) else RETRY_S
                d.update(error=f"{err}. Ponowię za {wait / 3600:.0f} h.", next_ts=ts + wait)
                _LOGGER.warning("EMS %s: %s", mod.NAME, err)
            except Exception as err:  # noqa: BLE001 — tylko rodzaj błędu: treść mogłaby zawierać żądanie z hasłem
                d.update(error=f"Nieoczekiwany błąd ({type(err).__name__}). Ponowię za {RETRY_S / 3600:.0f} h.", next_ts=ts + RETRY_S)
                _LOGGER.error("EMS %s: pobieranie nieudane (%s)", mod.NAME, type(err).__name__)
            finally:
                close()
            await self._save()

    async def wait(self) -> None:
        if self._task is not None:
            await self._task

    async def tick(self, now: datetime) -> None:
        d = self.data
        if (self.connected and not self.busy and not d.get("need_login") and d.get("meter_id") is not None
                and now.timestamp() >= float(d.get("next_ts") or 0)):
            self._start(now)
