"""Zysk ze sprzedaży liczony jak PGE (net-billing, bilans godzinowy).

PGE rozlicza prosumenta godzinami: w każdej pełnej godzinie pobór odejmuje się od oddania, a do rozliczenia trafia tylko
nadwyżka netto = max(0, oddanie − pobór), wyceniona godzinową ceną rynkową z TEJ godziny. Dane to liczniki skumulowane
licznika energii (forward = pobór, reverse = oddanie). Wersja brutto (cały eksport × cena) zostaje obok do porównania.

Zapis trwały: migawka liczników z początku bieżącej godziny, ostatnia cena w godzinie i rozliczone godziny (62 doby),
więc restart HA w środku dnia niczego nie gubi. Godziny, których nie dało się rozliczyć na bieżąco (HA był wyłączony),
uzupełnia `backfill` z rekordera (statystyki godzinowe liczników)."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from homeassistant.util import dt as dt_util

from .helpers import ThrottledStore

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_pgenet"
STORAGE_VERSION = 1
KEEP_DAYS = 62
SETTLE_WINDOW_S = 600          # godzinę rozliczamy z odczytu liczników tylko do 10 min po jej końcu; później — z rejestratora
MAX_HOUR_KWH = 50.0            # odczyt „na godzinę” większy niż to = reset licznika lub błąd, pomijamy
DEFAULT_FORWARD = "sensor.zamel_mew_01_electricity_meter_total_forward_active_energy"
DEFAULT_REVERSE = "sensor.zamel_mew_01_electricity_meter_total_reverse_active_energy"
SUFFIX_FORWARD = "total_forward_active_energy"
SUFFIX_REVERSE = "total_reverse_active_energy"

Fetcher = Callable[[str, datetime, datetime], Awaitable[dict[str, float]]]


def hour_key(dt: datetime) -> str:
    """Lokalna godzina jako 'RRRR-MM-DDTHH'."""
    return dt_util.as_local(dt).replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()[:13]


def _hour_dt(k: str) -> datetime:
    return datetime.fromisoformat(k + ":00:00")


def _next_key(k: str) -> str:
    return (_hour_dt(k) + timedelta(hours=1)).isoformat()[:13]


def _label(k: str) -> str:
    h = int(k[11:13])
    return f"{h:02d}–{(h + 1) % 24:02d}"


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def settle(pobor: float, oddanie: float, cena: float | None) -> dict[str, Any]:
    """Jedna godzina wg PGE: netto = max(0, oddanie − pobór), wartość = netto × cena godziny."""
    netto = max(0.0, oddanie - pobor)
    wartosc = netto * cena if cena is not None else 0.0
    return {"pobor": round(pobor, 5), "oddanie": round(oddanie, 5), "netto": round(netto, 5),
            "cena": None if cena is None else round(cena, 5), "wartosc": round(wartosc, 5)}


class PgeNet:
    def __init__(self, hass) -> None:
        self.hass = hass
        self._store = ThrottledStore(hass, STORAGE_VERSION, STORAGE_KEY, delay=120)
        self.hours: dict[str, dict[str, Any]] = {}      # 'RRRR-MM-DDTHH' → wiersz godziny
        self.snap: dict[str, Any] | None = None          # {'k', 'fwd', 'rev'} — liczniki na początku godziny k
        self.price: dict[str, float] = {}                # 'RRRR-MM-DDTHH' → ostatnia cena widziana W tej godzinie (kilka ostatnich godzin)
        self.gaps: list[str] = []                        # godziny do uzupełnienia z rejestratora
        self.last_error: str | None = None

    # ------------------------------------------------------------------ zapis
    async def async_load(self) -> None:
        raw = await self._store.async_load()
        if not isinstance(raw, dict):
            return
        for k, row in (raw.get("hours") or {}).items():
            if isinstance(row, dict) and isinstance(k, str) and len(k) == 13:
                p, o = _num(row.get("pobor")), _num(row.get("oddanie"))
                if p is not None and o is not None and p >= 0 and o >= 0:
                    self.hours[k] = settle(p, o, _num(row.get("cena")))
        s = raw.get("snap")
        if isinstance(s, dict) and isinstance(s.get("k"), str) and _num(s.get("fwd")) is not None and _num(s.get("rev")) is not None:
            self.snap = {"k": s["k"], "fwd": float(s["fwd"]), "rev": float(s["rev"])}
        pr = raw.get("price")
        if isinstance(pr, dict):
            self.price = {k: float(v) for k, v in pr.items() if isinstance(k, str) and len(k) == 13 and _num(v) is not None}
        self.gaps = [g for g in (raw.get("gaps") or []) if isinstance(g, str) and len(g) == 13]

    def to_data(self) -> dict[str, Any]:
        return {"hours": self.hours, "snap": self.snap, "price": self.price, "gaps": self.gaps}

    def _save(self) -> None:
        self._store.request_save(self.to_data)

    # ------------------------------------------------------------------ liczniki
    def entities(self, cfg: dict | None = None) -> tuple[str, str]:
        """Encje liczników: z ustawień (meter_forward_entity / meter_reverse_entity), domyślne albo znalezione po końcówce nazwy."""
        cfg = cfg or {}
        out = []
        for conf, default, suffix in (("meter_forward_entity", DEFAULT_FORWARD, SUFFIX_FORWARD),
                                      ("meter_reverse_entity", DEFAULT_REVERSE, SUFFIX_REVERSE)):
            eid = str(cfg.get(conf) or default)
            if self.hass.states.get(eid) is None:
                eid = next((e for e in sorted(self.hass.states.async_entity_ids("sensor")) if e.endswith(suffix)), eid)
            out.append(eid)
        return out[0], out[1]

    def _read(self, eid: str) -> float | None:
        st = self.hass.states.get(eid)
        v = _num(st.state) if st is not None else None
        if v is None:
            return None
        if str((st.attributes or {}).get("unit_of_measurement") or "").lower() == "wh":
            v /= 1000.0
        return v

    # ------------------------------------------------------------------ rozliczanie
    def _price_for(self, k: str) -> float | None:
        return self.price.get(k)

    def tick(self, now: datetime, fwd: float | None, rev: float | None, price: float | None) -> None:
        """Wołane co kilka sekund. Rozlicza poprzednią godzinę tuż po pełnej godzinie, z odczytu liczników i ceny zapamiętanej W TEJ godzinie."""
        hk = hour_key(now)
        if price is not None and _num(price) is not None:
            if self.price.get(hk) != price:
                self.price[hk] = float(price)                          # cena pod kluczem godziny, w której ją widzimy (bez wyścigu o :00)
                for old in sorted(self.price)[:-4]:
                    del self.price[old]
        if fwd is None or rev is None:
            return
        if self.snap is None:
            self.snap = {"k": hk, "fwd": fwd, "rev": rev}
            self._save()
            return
        prev_k = self.snap["k"]
        if prev_k == hk:
            return
        if prev_k > hk:                                               # zegar cofnięty — zaczynamy od nowa
            self.snap = {"k": hk, "fwd": fwd, "rev": rev}
            self._save()
            return
        # godzina prev_k się skończyła. Odczyt liczników jest „na koniec” tylko, jeśli to tuż po jej końcu.
        end = _hour_dt(_next_key(prev_k))
        late_s = (dt_util.as_local(now).replace(tzinfo=None) - end).total_seconds()
        if _next_key(prev_k) == hk and late_s <= SETTLE_WINDOW_S:
            self._settle(prev_k, fwd - self.snap["fwd"], rev - self.snap["rev"], self._price_for(prev_k))
        else:                                                         # restart / przerwa: godziny od prev_k do poprzedniej uzupełni rejestrator
            k = prev_k
            while k < hk and len(self.gaps) < 24 * 7:
                if k not in self.hours and k not in self.gaps:
                    self.gaps.append(k)
                k = _next_key(k)
        self.snap = {"k": hk, "fwd": fwd, "rev": rev}
        self._prune(hk)
        self._save()

    def _settle(self, k: str, pobor: float, oddanie: float, cena: float | None) -> None:
        if not (math.isfinite(pobor) and math.isfinite(oddanie)) or pobor < -1e-6 or oddanie < -1e-6 \
                or pobor > MAX_HOUR_KWH or oddanie > MAX_HOUR_KWH:
            _LOGGER.debug("EMS PGE: godzina %s pominięta (pobór %s, oddanie %s)", k, pobor, oddanie)
            return
        self.hours[k] = settle(max(0.0, pobor), max(0.0, oddanie), cena)

    def _prune(self, hk: str) -> None:
        cut = (_hour_dt(hk) - timedelta(days=KEEP_DAYS)).isoformat()[:13]
        for k in [k for k in self.hours if k < cut]:
            del self.hours[k]

    # ------------------------------------------------------------------ uzupełnianie z rejestratora
    async def backfill(self, fetch: Fetcher, cfg: dict | None, billhours: dict | None = None) -> int:
        """Dla godzin z `gaps` pobiera zmianę liczników z rejestratora i rozlicza je. Cena: z magazynu godzin rachunku (jeśli jest)."""
        if not self.gaps:
            return 0
        f_eid, r_eid = self.entities(cfg)
        n = 0
        done: list[str] = []
        for k in sorted(self.gaps):
            if k >= hour_key(dt_util.now()):
                continue
            start = _hour_dt(k)
            try:
                f = (await fetch(f_eid, start, start + timedelta(hours=1))).get(k)
                r = (await fetch(r_eid, start, start + timedelta(hours=1))).get(k)
            except Exception as err:  # noqa: BLE001
                self.last_error = f"rejestrator: {err}"
                break
            if f is None or r is None:
                continue
            row = (billhours or {}).get(k)
            cena = _num(row[3]) if row and len(row) >= 4 and _num(row[3]) else None
            self._settle(k, f, r, cena)
            if k in self.hours:
                n += 1
            done.append(k)
        self.gaps = [g for g in self.gaps if g not in done]
        if n or done:
            self._save()
        return n

    # ------------------------------------------------------------------ widok
    def view(self, now: datetime, fwd: float | None, rev: float | None, price: float | None) -> dict[str, Any]:
        """Dzisiejsze godziny + podgląd bieżącej: sumy wg PGE i brutto."""
        loc = dt_util.as_local(now)
        day = loc.date().isoformat()
        rows = []
        for k in sorted(k for k in self.hours if k[:10] == day):
            h = self.hours[k]
            rows.append({"godzina": _label(k), "pobor": h["pobor"], "oddanie": h["oddanie"], "netto": h["netto"],
                         "cena": h["cena"], "wartosc": h["wartosc"], "trwa": False})
        hk = hour_key(now)
        if self.snap and self.snap.get("k") == hk and hk[:10] == day and fwd is not None and rev is not None:
            cena = price if price is not None else self._price_for(hk)
            cur = settle(max(0.0, fwd - self.snap["fwd"]), max(0.0, rev - self.snap["rev"]), cena)
            rows.append({"godzina": _label(hk), **{k: cur[k] for k in ("pobor", "oddanie", "netto", "cena", "wartosc")}, "trwa": True})
        netto_kwh = sum(r["netto"] for r in rows)
        zysk = sum(r["wartosc"] for r in rows)
        brutto_kwh = sum(r["oddanie"] for r in rows)
        brutto_zl = sum(r["oddanie"] * (r["cena"] or 0.0) for r in rows)
        return {"zysk_zl": round(zysk, 4), "netto_kwh": round(netto_kwh, 4), "brutto_zl": round(brutto_zl, 4),
                "brutto_kwh": round(brutto_kwh, 4), "godziny": rows, "luki": len(self.gaps)}
