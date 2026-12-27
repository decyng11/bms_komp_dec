"""Planowane wyłączenia prądu.

Adres bierzemy z lokalizacji serwera Home Assistant (geoportal GUGiK), operatora rozpoznajemy sami, a listę wyłączeń czytamy
z jego publicznej strony (kod w outages/ pochodzi z projektu ha-poland-power-outages, licencja MIT). Falownikiem sterujemy
dopiero po zgodzie użytkownika: ładowanie z sieci do 100% w tanich godzinach, bez sprzedaży do końca wyłączenia i wstrzymanie
rozładowania do chwili wyłączenia. Domyślnie wyłączone — włączenie wysyła lokalizację domu do geoportalu i operatora."""
from __future__ import annotations

import logging
import math
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import brands
from .const import CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH
from .helpers import switch_on
from .outages.geocoding import GeocodedPlace
from .outages.models import OutageKind
from .outages.operators import Coverage

_LOGGER = logging.getLogger(__name__)

KIND = "planned_outage"
LOOK_AHEAD_DAYS = 7
CHECK_S = 3 * 3600.0            # zwykłe sprawdzanie
CHECK_SOON_S = 3600.0           # gdy jest zatwierdzone wyłączenie (żeby wyłapać odwołanie)
RETRY_S = 3600.0
MAX_ADVANCE_S = 14 * 3600.0     # nie ładujemy wcześniej niż tyle przed wyłączeniem
CHARGE_MARGIN_H = 0.5           # zapas na koniec ładowania
FULL_PROTECT_S = 3 * 3600.0     # bateria pełna: od kiedy przed wyłączeniem jej pilnujemy
RELEASE_BEFORE_S = 600.0        # wstrzymanie zdejmujemy chwilę przed wyłączeniem, żeby falownik miał swoje ustawienia
EFFICIENCY = 0.9
OPEN_END_H = 12                 # wyłączenie bez podanego końca
POLAND = (49.0, 54.9, 14.1, 24.2)     # szerokość od–do, długość od–do
MAX_TEXT = 120


class _Problem(Exception):
    """Coś, co trzeba pokazać użytkownikowi w panelu."""


def _local(value: datetime) -> datetime:
    return dt_util.as_local(value)


def outage_items(matched, now: datetime, days: int = LOOK_AHEAD_DAYS) -> list[dict[str, Any]]:
    """Planowane, nieodwołane wyłączenia, które mogą dotyczyć adresu — jeden wpis na każde przyszłe (albo trwające) okno."""
    horizon = now + timedelta(days=days)
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for m in matched:
        o = m.outage
        if o.kind != OutageKind.PLANNED or o.revoked or not m.proximity.affects_location:
            continue
        for w in o.windows:
            start = _local(w.start)
            end = _local(w.end) if w.end is not None else start + timedelta(hours=OPEN_END_H)
            if end <= now or start > horizon or (start.isoformat(), end.isoformat()) in seen:
                continue
            seen.add((start.isoformat(), end.isoformat()))
            out.append({"id": str(o.id), "key": f"{o.id}@{start.isoformat()}", "start": start.isoformat(), "end": end.isoformat(),
                        "open_end": w.end is None, "desc": " ".join(str(o.description or "").split())[:200],
                        "uncertain": m.proximity.value == "uncertain"})
    return sorted(out, key=lambda i: datetime.fromisoformat(i["start"]))


def charge_start(now_ts: float, outage_ts: float, soc: float, cap: float, kw: float, eff: float, price_fn, tz) -> float | None:
    """Od kiedy ładować do 100%: najtańsze okno, które zdąży przed wyłączeniem (przy równej cenie — jak najpóźniej).
    None, gdy bateria jest pełna. Gdy czasu jest mało — od razu."""
    if soc >= 99.0:
        return None
    need_h = (100.0 - soc) / 100.0 * cap / max(0.1, kw * eff)
    latest = outage_ts - (need_h + CHARGE_MARGIN_H) * 3600.0
    if latest <= now_ts:
        return now_ts
    earliest = min(latest, max(now_ts, outage_ts - MAX_ADVANCE_S))
    candidates = {earliest, latest}
    hour = math.ceil(earliest / 3600.0) * 3600.0
    while hour < latest:
        candidates.add(hour)
        hour += 3600.0

    def cost(start: float) -> float:
        total, t, left = 0.0, start, need_h * 3600.0
        while left > 1.0:
            step = min(left, 3600.0 - (t % 3600.0))
            total += float(price_fn(datetime.fromtimestamp(t, tz))) * step
            t += step
            left -= step
        return total

    return min(candidates, key=lambda t: (round(cost(t), 3), -t))


def _clean_text(value: Any) -> str:
    return "".join(ch for ch in str(value or "") if ch.isprintable()).strip()[:MAX_TEXT]


class OutageWatch:
    def __init__(self, rt, geocoder=None, operators: dict | None = None) -> None:
        self.rt = rt
        self._geocoder = geocoder
        self._operators = operators
        self._watch = None
        self._watch_key = ""
        self._busy = False

    # ------------------------------------------------------------------ stan
    def _st(self) -> dict[str, Any]:
        st = self.rt.state.get("outage_watch")
        if not isinstance(st, dict):
            st = self.rt.state["outage_watch"] = {}
        for key, kind in (("items", list), ("decisions", dict), ("prepared", dict), ("notified", list)):
            if not isinstance(st.get(key), kind):
                st[key] = kind()
        return st

    @property
    def enabled(self) -> bool:
        return self._st().get("enabled") is True

    # ------------------------------------------------------------------ usługi z sieci (tworzone dopiero, gdy potrzebne)
    def _ops(self) -> dict:
        if self._operators is None:
            from homeassistant.helpers.aiohttp_client import async_get_clientsession

            from .outages.const import USER_AGENT
            from .outages.operators.registry import OPERATORS
            session = async_get_clientsession(self.rt.hass)
            self._operators = {key: cls(session, USER_AGENT) for key, cls in OPERATORS.items()}
        return self._operators

    def _geo(self):
        if self._geocoder is None:
            from homeassistant.helpers.aiohttp_client import async_get_clientsession

            from .outages.geocoding import GugikGeocoder
            self._geocoder = GugikGeocoder(async_get_clientsession(self.rt.hass))
        return self._geocoder

    async def _place(self, st: dict) -> GeocodedPlace:
        address = st.get("address") or ""
        if address:
            key = f"addr:{address}"
        else:
            cfg = getattr(self.rt.hass, "config", None)
            lat, lon = getattr(cfg, "latitude", None), getattr(cfg, "longitude", None)
            if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) \
                    or not (POLAND[0] <= lat <= POLAND[1] and POLAND[2] <= lon <= POLAND[3]):
                raise _Problem("Lokalizacja serwera Home Assistant nie wskazuje miejsca w Polsce — ustaw ją w Home Assistant "
                               "albo wpisz adres poniżej")
            key = f"geo:{lat:.5f},{lon:.5f}"
        if st.get("place_key") == key and isinstance(st.get("place"), dict):
            try:
                return GeocodedPlace(**st["place"])
            except TypeError:
                pass
        found = await (self._geo().async_find(address) if address else self._geo().async_reverse(lat, lon))
        if not found:
            raise _Problem("Geoportal nie znalazł adresu — wpisz go ręcznie (miejscowość, ulica, numer)")
        place = found[0]
        data = asdict(place)
        data["plot"] = None
        st.update({"place": data, "place_key": key, "detected": "", "watch": {}})
        return place

    def _hints(self) -> list[str]:
        """Konta operatorów połączone w panelu — mocna wskazówka, kto jest operatorem."""
        out = []
        if getattr(getattr(self.rt, "pge", None), "connected", False):
            out.append("pge")
        osd = getattr(self.rt, "osd", None)
        if getattr(osd, "connected", False):
            out.append(str((getattr(osd, "data", None) or {}).get("provider") or ""))
        return out

    async def _operator(self, st: dict, place: GeocodedPlace) -> str:
        ops = self._ops()
        if st.get("operator") in ops:
            return st["operator"]
        if st.get("detected") in ops:
            return st["detected"]
        location = place.to_location()
        answers: dict[str, bool | None] = {}

        async def serves(key: str) -> bool | None:
            if key not in answers:
                try:
                    answers[key] = await ops[key].async_serves(location)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("EMS wyłączenia: %s nie odpowiada: %s", key, err)
                    answers[key] = None
            return answers[key]

        for key in self._hints():
            if key in ops and await serves(key) is not False:
                st["detected"] = key
                return key
        yes = [key for key in ops if await serves(key) is True]
        if len(yes) == 1:
            st["detected"] = yes[0]
            return yes[0]
        raise _Problem("Nie udało się ustalić, kto jest Twoim operatorem — wybierz go poniżej")

    # ------------------------------------------------------------------ sprawdzenie
    async def tick(self, now: datetime, wait: bool = True) -> None:
        st = self._st()
        if not self.enabled:
            return
        if not self._busy and now.timestamp() >= float(st.get("next") or 0.0):
            self._busy = True
            if wait:
                await self._check(now)
            else:
                self.rt._spawn(self._check(now))  # noqa: SLF001
        self._apply(now)

    async def _check(self, now: datetime) -> None:
        st = self._st()
        ts = now.timestamp()
        st["next"] = ts + RETRY_S
        try:
            place = await self._place(st)
            key = await self._operator(st, place)
            watch_key = f"{key}|{st.get('place_key')}"
            if self._watch is None or self._watch_key != watch_key:
                kept = st.get("watch") if st.get("watch_key") == watch_key else {}
                self._watch = self._ops()[key].watch(place.to_location(), kept or {})
                self._watch_key = watch_key
            report = await self._watch.async_update()
            st["watch"], st["watch_key"] = dict(self._watch.state), watch_key
        except _Problem as err:
            st["error"] = str(err)
            st["next"] = ts + CHECK_S
            return
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS wyłączenia: sprawdzenie nieudane: %s", err)
            st["error"] = "Nie udało się pobrać wyłączeń (operator albo geoportal nie odpowiada) — spróbuję ponownie"
            return
        finally:
            self._busy = False
        if not self.enabled:
            return
        await self._store(now, report)

    async def _store(self, now: datetime, report) -> None:
        st = self._st()
        ts = now.timestamp()
        old = [i for i in st["items"] if datetime.fromisoformat(i["end"]) > now]
        new = outage_items(report.outages, now)
        keys = {i["key"] for i in new}
        revoked = {str(m.outage.id) for m in report.outages if m.outage.revoked}
        for item in old:
            if item["key"] in keys or datetime.fromisoformat(item["start"]) <= now:
                if item["key"] not in keys:
                    new.append(item)                       # trwające zniknęło z listy — zostaje do końca
                continue
            if report.published == 0 and item["id"] not in revoked:
                new.append(item)                           # pusta lista to raczej kłopot operatora niż odwołanie
                continue
            moved = any(i["id"] == item["id"] for i in new)
            self._drop(item["key"])
            if not moved and item["key"] in st["notified"]:
                await self._notify("Wyłączenie prądu odwołane", f"{self._when(item)}: operator odwołał albo usunął zapowiedziane wyłączenie. "
                                   "Wracam do zwykłego planu.", f"{item['key']}:off")
        st["items"] = sorted(new, key=lambda i: datetime.fromisoformat(i["start"]))
        st["error"] = ""
        st["checked"] = ts
        soon = any(st["decisions"].get(i["key"]) == "yes" for i in st["items"])
        interval = CHECK_SOON_S if soon else CHECK_S
        if report.coverage != Coverage.SERVED and report.next_update is not None:
            interval = max(interval, report.next_update.total_seconds())
        st["next"] = ts + interval
        live = {i["key"] for i in st["items"]}
        st["notified"] = [k for k in st["notified"] if k in live]
        st["decisions"] = {k: v for k, v in st["decisions"].items() if k in live}
        operator = self._operator_name()
        for item in st["items"]:
            if item["key"] in st["notified"] or item["key"] in st["decisions"]:
                continue
            st["notified"].append(item["key"])
            maybe = " (opis operatora nie mówi jednoznacznie, czy obejmuje Twój numer)" if item["uncertain"] else ""
            await self._notify("Planowane wyłączenie prądu",
                               f"{self._when(item)} ({operator}){maybe}. Czy przygotować baterię? Wybierz w panelu EMS albo przyciskiem tutaj.", item["key"], ask=True)
        self.rt._save_state()  # noqa: SLF001

    async def _notify(self, title: str, message: str, key: str, ask: bool = False) -> None:
        try:
            await self.rt.monitor.notifier.send(KIND, title, message, key=f"{KIND}:{key}", level="warn",
                                                ask={"act": "outage", "data": {"key": key}, "yes": "Przygotuj baterię", "no": "Nie trzeba"} if ask else None)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS wyłączenia: powiadomienie nieudane: %s", err)

    @staticmethod
    def _when(item: dict) -> str:
        a, b = datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])
        if item.get("open_end"):
            return f"{a:%d.%m} od {a:%H:%M}"
        return f"{a:%d.%m} {a:%H:%M}–{b:%H:%M}" if a.date() == b.date() else f"{a:%d.%m %H:%M} – {b:%d.%m %H:%M}"

    def _operator_name(self) -> str:
        st = self._st()
        key = st.get("operator") or st.get("detected") or ""
        op = (self._operators or {}).get(key)
        return str(getattr(op, "name", "") or key)

    # ------------------------------------------------------------------ przygotowanie po zgodzie
    def _drop(self, key: str) -> None:
        """Zdejmuje nadpisania, które sami dodaliśmy dla tego wyłączenia."""
        st = self._st()
        prep = st["prepared"].pop(key, None) or {}
        have = {o.get("id") for o in self.rt.state.get("overrides") or []}
        for oid in (prep.get("charge"), prep.get("no_sell")):
            if oid and oid in have:
                self.rt.override_remove(oid, why="planowane wyłączenie")

    def _apply(self, now: datetime) -> None:
        st = self._st()
        for item in list(st["items"]):
            if datetime.fromisoformat(item["end"]) <= now:
                st["items"].remove(item)
                st["prepared"].pop(item["key"], None)
                st["decisions"].pop(item["key"], None)
                continue
            if st["decisions"].get(item["key"]) == "yes":
                try:
                    self._prepare(now, item)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("EMS wyłączenia: przygotowanie nieudane: %s", err)

    def _add(self, kind: str, start: float, end: float, target: float | None = None) -> str:
        items = self.rt.override_add(kind, start, min(end, start + 48 * 3600), target, why="planowane wyłączenie")
        return next(o["id"] for o in items if o["kind"] == kind and o["start"] == start)

    def _prepare(self, now: datetime, item: dict) -> None:
        st = self._st()
        ts = now.timestamp()
        start = datetime.fromisoformat(item["start"]).timestamp()
        end = datetime.fromisoformat(item["end"]).timestamp()
        prep = st["prepared"].setdefault(item["key"], {})
        if ts >= start or prep.get("done"):
            return
        soc = self.rt.soc()
        if soc is None:
            prep["note"] = "Czekam na odczyt stanu baterii"
            return
        cfg = self.rt.optimizer.config
        try:
            cap = float(cfg.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
        except (TypeError, ValueError):
            cap = float(DEFAULT_BATTERY_CAPACITY_KWH)
        kw = self.rt.optimizer._grid_chg_kw()  # noqa: SLF001
        at = charge_start(ts, start, float(soc), cap, kw, EFFICIENCY, self.rt.optimizer.tariff.get_price, now.tzinfo)
        begin = at if at is not None else start - FULL_PROTECT_S
        prep["charge_at"] = at
        if ts < begin:
            return
        notes = []
        try:
            prep["no_sell"] = self._add("no_sell", ts, end)
            if at is not None:
                if switch_on(self.rt.hass, "grid_charge_enabled", True):
                    prep["charge"] = self._add("charge", ts, start, 100.0)
                else:
                    notes.append("Ładowanie z sieci jest wyłączone w ustawieniach — nie ładuję, tylko nie sprzedaję i pilnuję baterii")
        except ValueError as err:
            prep["note"] = f"Nie mogę dodać nadpisania planu: {err}"
            return
        if not self._can_hold():
            notes.append("Na tym falowniku nie da się wstrzymać rozładowania — przed wyłączeniem dom może trochę zużyć z baterii")
        prep.update({"done": True, "from": ts, "note": ". ".join(notes)})
        self.rt._save_state()  # noqa: SLF001

    def _can_hold(self) -> bool:
        try:
            return self.rt.brand() == brands.DEYE or brands.can_hold(self.rt.hass, self.rt.cfg)
        except Exception:  # noqa: BLE001
            return False

    def hold_hours(self, now: datetime) -> list[str]:
        """Godziny (ISO, czas lokalny), w których bateria ma czekać na wyłączenie — dla wstrzymania baterii."""
        st = self._st()
        if not self.enabled:
            return []
        out: set[str] = set()
        ts = now.timestamp()
        for item in st["items"]:
            prep = st["prepared"].get(item["key"]) or {}
            if st["decisions"].get(item["key"]) != "yes" or not prep.get("done"):
                continue
            start = datetime.fromisoformat(item["start"])
            if ts >= start.timestamp() - RELEASE_BEFORE_S:
                continue
            hour = _local(now).replace(minute=0, second=0, microsecond=0)
            while hour < start:
                out.add(hour.replace(tzinfo=None).isoformat())
                hour += timedelta(hours=1)
        return sorted(out)

    def banner(self, now: datetime) -> list[dict[str, Any]]:
        """Skrót dla banera panelu (atrybut sensora monitor_status) — bez adresu."""
        if not self.enabled:
            return []
        st = self._st()
        out = []
        for item in st["items"]:
            if datetime.fromisoformat(item["end"]) <= now:
                continue
            prep = st["prepared"].get(item["key"]) or {}
            out.append({"key": item["key"], "when": self._when(item), "status": st["decisions"].get(item["key"]) or "ask",
                        "uncertain": item["uncertain"], "ready": bool(prep.get("done")), "note": prep.get("note") or ""})
        return out[:3]

    def household_line(self, now: datetime) -> str | None:
        """Jedno zdanie dla domowników (karta „Kiedy włączyć?”): wyłączenie w ciągu 48 h, także bez zgody na sterowanie."""
        if not self.enabled:
            return None
        for item in self._st()["items"]:
            start, end = datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])
            if end <= now or start - now > timedelta(hours=48):
                continue
            if start <= now:
                return f"Trwa planowane wyłączenie prądu (do {end:%H:%M}) — nie włączaj dużych urządzeń."
            days = (start.date() - _local(now).date()).days
            day = "Dziś" if days == 0 else "Jutro" if days == 1 else f"{start:%d.%m}"
            hours = f"od {start:%H:%M}" if item.get("open_end") else f"{start:%H:%M}–{end:%H:%M}"
            what = "może nie być prądu" if item["uncertain"] else "nie będzie prądu"
            return f"{day} {hours} {what} (planowane wyłączenie)."
        return None

    # ------------------------------------------------------------------ działania użytkownika
    def decide(self, key: str, approve: bool) -> None:
        st = self._st()
        if not self.enabled or key not in {i["key"] for i in st["items"]}:
            raise ValueError("Nie ma takiego wyłączenia — odśwież panel")
        if approve:
            st["decisions"][key] = "yes"
            st["next"] = min(float(st.get("next") or 0.0), dt_util.now().timestamp() + CHECK_SOON_S)
        else:
            st["decisions"][key] = "no"
            self._drop(key)
        self.rt.log.add("command", f"Planowane wyłączenie: {'przygotować baterię' if approve else 'nie przygotowywać'}", "ok")
        self.rt._save_state()  # noqa: SLF001

    def _forget(self) -> None:
        st = self._st()
        for key in list(st["prepared"]):
            self._drop(key)
        st.update({"items": [], "decisions": {}, "prepared": {}, "notified": [], "place": None, "place_key": "", "detected": "",
                   "watch": {}, "watch_key": "", "error": "", "checked": None, "next": 0})
        self._watch = None

    def set_config(self, enabled: bool | None = None, operator: str | None = None, address: str | None = None) -> None:
        st = self._st()
        if operator is not None:
            from .outages.operators.registry import OPERATORS
            if operator and operator not in (self._operators or OPERATORS):
                raise ValueError("nieznany operator")
        before = (self.enabled, st.get("operator") or "", st.get("address") or "")
        if enabled is not None:
            st["enabled"] = bool(enabled)
        if operator is not None:
            st["operator"] = operator
        if address is not None:
            st["address"] = _clean_text(address)
        if (self.enabled, st.get("operator") or "", st.get("address") or "") != before:
            self._forget()
        else:
            st["next"] = 0
        self.rt._save_state()  # noqa: SLF001

    def view(self, now: datetime) -> dict[str, Any]:
        st = self._st()
        ops = self._operators
        if ops is None:
            from .outages.operators.registry import OPERATORS as ops
        key = st.get("operator") or st.get("detected") or ""
        place = None
        if isinstance(st.get("place"), dict):
            try:
                place = GeocodedPlace(**st["place"])
            except TypeError:
                place = None
        items = []
        for item in st["items"]:
            if datetime.fromisoformat(item["end"]) <= now:
                continue
            prep = st["prepared"].get(item["key"]) or {}
            at = prep.get("from") or prep.get("charge_at")
            items.append(dict(item, status={"yes": "yes", "no": "no"}.get(st["decisions"].get(item["key"]), "ask"), when=self._when(item),
                              note=prep.get("note") or "", ready=bool(prep.get("done")),
                              charge_at=datetime.fromtimestamp(float(at), now.tzinfo).isoformat(timespec="minutes") if at else None))
        checked = st.get("checked")
        return {"enabled": self.enabled, "operator": key, "operator_name": str(getattr((ops or {}).get(key), "name", "") or ""),
                "operator_auto": not st.get("operator"), "operator_setting": st.get("operator") or "",
                "operators": [{"key": k, "name": str(getattr(o, "name", k))} for k, o in (ops or {}).items()],
                "address": place.label if place else "", "address_setting": st.get("address") or "", "items": items,
                "error": st.get("error") or "",
                "checked": datetime.fromtimestamp(float(checked), now.tzinfo).isoformat(timespec="minutes") if checked else None}
