"""Łącznik z chmurą EMS. Instalacja sama dzwoni do serwera (połączenie wychodzące), więc nie trzeba otwierać portów.

Zasady:
- domyślnie wyłączony; włącza go administrator w lokalnym panelu, a instalacja trafia na konto dopiero po wpisaniu jednorazowego kodu,
- plan i zapis do falownika zostają tutaj; chmura tylko przekazuje kliknięcia zalogowanego właściciela,
- brak chmury niczego nie zatrzymuje, a brakująca historia dosyła się z lokalnej bazy po powrocie łączności,
- na zewnątrz wychodzą wyłącznie encje EMS i falownika; zamki, alarmy, obecność i kamery nigdy,
- nową wersję programu instaluje dopiero kliknięcie i hasło; o tym, co jest wydaniem, decyduje administrator chmury."""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import random
import re
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_BATTERY_POWER, CONF_GRID_POWER, CONF_LOAD_POWER, CONF_PV_POWER, CONF_SOC, DOMAIN, VERSION
from .direct import is_inverter_entry
from .helpers import entry_settings, state_float

_LOGGER = logging.getLogger(__name__)

DATA = "bms_komp_dec_cloud"              # klucz pliku zapisu i miejsce w hass.data
STEP = 300                               # punkt historii co 5 minut
SEND_S = 2.0                             # zmiany stanów zbierane przez tyle sekund
SNAPSHOT_S = 1800.0
SUMMARY_S = 60.0
META_S = 6 * 3600.0
DETAIL_DAYS = 9                          # tyle dokładnej historii bierzemy z lokalnej bazy, starszą z danych godzinowych
BACKFILL_DAYS = 800
CHUNK = 4000
MAX_TRACK = 120
ENTITY = re.compile(r"[a-z_]+\.[a-z0-9_]+")
FIND = re.compile(r"(?<![a-z0-9_.])[a-z_]+\.[a-z0-9_]+(?![a-z0-9_])")
CONTROL = {"number": {"set_value"}, "select": {"select_option"}, "switch": {"turn_on", "turn_off", "toggle"}, "time": {"set_value"},
           "button": {"press"}}
# czego nigdy nie pokazujemy ani nie ruszamy przez chmurę, nawet gdy ktoś wskaże to w ustawieniach EMS
PRIVATE = {"lock", "alarm_control_panel", "person", "device_tracker", "camera", "cover", "siren", "image", "zone", "calendar", "todo", "conversation"}
# opis instalacji dla serwisu: która encja co mierzy. Chmura liczy z tego uzysk, awarie i raporty
ROLES = ("soc", "pv_power", "load_power", "grid_power", "battery_power", "battery_temperature", "battery_voltage", "pv1_voltage", "pv1_current",
         "pv2_voltage", "pv2_current", "grid_voltage_l1", "grid_voltage_l2", "grid_voltage_l3", "energy_pv_today", "energy_load_today",
         "energy_grid_import_today", "energy_grid_export_today", "energy_batt_charge_today", "energy_batt_discharge_today")
MORE_ROLES = {"soh": re.compile(r"_battery(_1)?_soh$"), "cell_max": re.compile(r"_max_cell_voltage$"), "cell_min": re.compile(r"_min_cell_voltage$")}
CLOUD_URL = "https://decspec.eu"          # serwer właściciela systemu; inny można wpisać w panelu
LOCAL_ONLY = {"cloud_pair", "cloud_unpair", "cloud_update"}     # łączenie tylko z domu; instalacja wersji z chmury idzie ścieżką z hasłem
WS_KINDS = {"history/history_during_period", "recorder/statistics_during_period", "energy/get_prefs", "energy/info", "energy/solar_forecast",
            "frontend/get_user_data", "frontend/set_user_data", "config/entity_registry/get"}
# strona ustawień na Raspberry: bez zmiany hasła, wgrywania kodu i kopii z hasłami
PI_PATHS = {"status", "ws", "search", "identify", "cables", "inverter", "planner", "location", "notify", "notify_test", "mqtt", "wizard", "write", "wifi",
            "release", "restart"}


def check_url(url: str) -> str:
    """https zawsze; samo http tylko do serwera w sieci domowej (próby)."""
    u = urlsplit(str(url or "").strip().rstrip("/") if "://" in str(url) else "https://" + str(url or "").strip().rstrip("/"))
    host = u.hostname or ""
    try:
        u.port
    except ValueError:
        host = ""
    if u.scheme not in ("http", "https") or not host or u.username or u.query or u.fragment or u.path:
        raise ValueError("Adres chmury ma wyglądać tak: https://decspec.eu")
    if u.scheme == "http":
        try:
            local = ipaddress.ip_address(host).is_private
        except ValueError:
            local = host.endswith((".local", ".lan"))
        if not local:
            raise ValueError("Poza siecią domową adres chmury musi zaczynać się od https://")
    return f"{u.scheme}://{u.netloc}"


def _default(o: Any) -> Any:
    if isinstance(o, datetime):
        return o.isoformat()
    if hasattr(o, "as_dict"):
        return o.as_dict()
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    return str(o)


def dumps(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False, default=_default, separators=(",", ":"))


def state_json(s) -> dict[str, Any]:
    return {"entity_id": s.entity_id, "state": s.state, "attributes": dict(s.attributes), "last_changed": s.last_changed.isoformat(),
            "last_updated": s.last_updated.isoformat(), "context": {"id": s.context.id}}


def walk_ids(value: Any, out: set[str], depth: int = 0) -> None:
    """Identyfikatory encji wpisane gdziekolwiek w ustawieniach EMS."""
    if depth > 8:
        return
    if isinstance(value, str):
        if ENTITY.fullmatch(value):
            out.add(value)
    elif isinstance(value, dict):
        for v in value.values():
            walk_ids(v, out, depth + 1)
    elif isinstance(value, (list, tuple, set)):
        for v in value:
            walk_ids(v, out, depth + 1)


def every_id(value: Any) -> set[str]:
    """Wszystko, co mogłoby być encją, w dowolnym miejscu polecenia: także duże litery, spacje, listy po przecinku, klucze i JSON w tekście.

    Home Assistant sam zamienia „ Lock.Front ” na lock.front, więc granica zaufania musi patrzeć tak samo."""
    out, todo, seen = set(), [value], 0
    while todo:
        v = todo.pop()
        seen += 1
        if seen > 3_000_000:
            raise Refused("Za dużo danych")
        if isinstance(v, str):
            if "." in v:
                out.update(m[0] for m in FIND.finditer(v.lower()))
        elif isinstance(v, dict):
            todo.extend(v.keys())
            todo.extend(v.values())
        elif isinstance(v, (list, tuple, set, frozenset)):
            todo.extend(v)
    return out


class Refused(Exception):
    """Polecenie z chmury, którego instalacja nie wykona."""


class CloudLink:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = Store(hass, 1, DATA, private=True)
        self.cfg: dict[str, Any] = {}
        self.online = False
        self.error = ""
        self.code: dict[str, Any] | None = None
        self.release: dict[str, Any] | None = None
        self._task: asyncio.Task | None = None
        self._ws = None
        self._watch = False
        self._changed: dict[str, Any] = {}
        self._visible: tuple[float, set[str]] | None = None
        self._acks: dict[int, asyncio.Future] = {}
        self._n = 0
        self._slots = asyncio.Semaphore(8)
        self._send_lock = asyncio.Lock()
        self._bg: set[asyncio.Task] = set()
        self._notes: list[dict[str, Any]] = []         # powiadomienia czekające na wysłanie do aplikacji na telefonie

    # ------------------------------------------------------------------ podstawy
    @property
    def pi(self) -> dict | None:
        """Wersja bez Home Assistanta zostawia tu port i jednorazowy klucz swojej strony."""
        return self.hass.data.get("ems_local")

    @property
    def rt(self):
        for v in (self.hass.data.get(DOMAIN) or {}).values():
            rt = getattr(v, "runtime", None)
            if rt is not None:
                return rt
        return None

    def planner(self):
        return next((e for e in self.hass.config_entries.async_entries(DOMAIN) if not is_inverter_entry(e)), None)

    def inverters(self) -> list:
        return [e for e in self.hass.config_entries.async_entries(DOMAIN) if is_inverter_entry(e)]

    def main_inverter(self):
        """Falownik, którym steruje EMS (podłączony bezpośrednio) albo None."""
        from .inverters import main_entry
        planner = self.planner()
        return main_entry(self.hass, entry_settings(planner) if planner is not None else None)

    async def async_load(self) -> None:
        data = await self._store.async_load()
        self.cfg = data if isinstance(data, dict) else {}
        if self.cfg.get("id"):
            self._start()

    async def _save(self) -> None:
        await self._store.async_save(dict(self.cfg))

    def _start(self) -> None:
        if self._task is None or self._task.done():
            create = getattr(self.hass, "async_create_background_task", None)
            self._task = create(self._run(), "ems-chmura") if create else self.hass.async_create_task(self._run())

    async def async_stop(self, *_: Any) -> None:
        for t in [self._task, *self._bg]:
            if t is not None and not t.done():
                t.cancel()
        self._task = None
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()
        self.online = False

    def view(self) -> dict[str, Any]:
        c, rel = self.cfg, self.release
        code = self.code if self.code and self.code["until"] > time.time() else None
        return {"url": c.get("url", ""), "state": "off" if not c.get("id") else "on" if c.get("owner") and self.online else "wait" if not c.get("owner") else "down",
                "owner": c.get("owner"), "name": c.get("name", ""), "code": code, "error": self.error, "since": c.get("since"),
                "version": VERSION, "release": {k: rel.get(k) for k in ("version", "build", "notes")} if rel and self.newer(rel) else None,
                "standalone": self.pi is not None, "sent": c.get("sent_ts")}

    # ------------------------------------------------------------------ łączenie z kontem
    async def pair(self, url: str, name: str, user_id: str | None, firm: str = "") -> dict[str, Any]:
        """`firm`: kod firmy instalatora. Urządzenie zgłasza się wtedy do niej i czeka na przyjęcie, bez przepisywania kodu."""
        if self.cfg.get("owner"):
            raise ValueError("Ta instalacja jest już połączona. Najpierw ją odłącz.")
        url = check_url(url or CLOUD_URL)
        try:
            async with async_get_clientsession(self.hass).post(f"{url}/agent/pair", json={"kind": "pi" if self.pi else "ha", "name": str(name or "")[:40], "version": VERSION, **({"firm": firm} if firm else {})},
                                                               timeout=aiohttp.ClientTimeout(total=20), allow_redirects=False) as r:
                d = await r.json(content_type=None)
                if r.status != 200:
                    raise ValueError(str((d or {}).get("error") or f"Serwer odpowiedział {r.status}"))
        except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as err:
            raise ValueError("Nie mogę połączyć się z chmurą. Sprawdź adres i internet.") from err
        await self.async_stop()
        self.cfg = {"url": url, "id": str(d["id"]), "secret": str(d["secret"]), "name": str(name or "")[:40], "user": user_id, "track": []}
        self.code = {"code": str(d["code"]), "until": time.time() + 60 * int(d["minutes"])}
        self.error = ""
        await self._save()
        self._start()
        return {**self.view(), "firm": d.get("firm"), "firm_known": "firm" in d}

    async def unpair(self) -> dict[str, Any]:
        await self.async_stop()
        self.cfg, self.code, self.release, self.error = {}, None, None, ""
        await self._save()
        return self.view()

    # ------------------------------------------------------------------ połączenie
    def _headers(self) -> dict[str, str]:
        return {"Authorization": "Basic " + base64.b64encode(f"{self.cfg['id']}:{self.cfg['secret']}".encode()).decode()}

    async def _run(self) -> None:
        wait = 5.0
        while self.cfg.get("id"):
            began = time.monotonic()
            try:
                stop = await self._connect()
                if stop:
                    return
                self.error = "Połączenie przerwane, łączę ponownie"
            except asyncio.CancelledError:
                raise
            except aiohttp.WSServerHandshakeError as err:
                if err.status == 401:                 # usunięta w chmurze albo kod wygasł
                    self.error = "Chmura nie zna tej instalacji. Połącz ją jeszcze raz." if self.cfg.get("owner") else "Kod wygasł. Połącz jeszcze raz."
                    self.cfg = {"url": self.cfg.get("url", "")}
                    await self._save()
                    return
                self.error = f"Chmura odpowiedziała {err.status}"
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
                self.error = "Chmura jest niedostępna. EMS działa dalej, a historia dośle się później."
                _LOGGER.debug("EMS chmura: %s", err)
            except Exception:  # noqa: BLE001
                self.error = "Błąd połączenia z chmurą"
                _LOGGER.exception("EMS chmura: nieoczekiwany błąd")
            finally:
                self.online = False
            wait = 5.0 if time.monotonic() - began > 300 else min(wait * 2, 120.0)
            await asyncio.sleep(wait * random.uniform(0.7, 1.3))

    async def _connect(self) -> bool:
        """Jedno połączenie. True = instalacja została odłączona i nie łączymy się ponownie."""
        url = self.cfg["url"].replace("http", "ws", 1) + "/agent"
        async with async_get_clientsession(self.hass).ws_connect(url, headers=self._headers(), heartbeat=30, max_msg_size=8 * 1024 * 1024, compress=15,
                                                                 timeout=aiohttp.ClientWSTimeout(ws_close=10)) as ws:
            self._ws, self._watch, self._changed = ws, False, {}
            tasks: list[asyncio.Task] = []
            remove = self.hass.bus.async_listen("state_changed", self._on_state)
            await self._send({"t": "hi", "version": VERSION, "build": (self.pi or {}).get("build", 0)})
            try:
                async for msg in ws:
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue
                    m = json.loads(msg.data)
                    t = m.get("t")
                    if t == "hello":
                        self.online, self.error, self.code = True, "", None
                        self.cfg.update(owner=str(m.get("owner") or "")[:80], name=str(m.get("name") or "")[:40])
                        self.cfg.setdefault("since", int(time.time()))
                        await self._save()
                        self._watch = bool(m.get("watch"))
                        for x in tasks:
                            x.cancel()
                        have = {str(k): int(v) for k, v in (m.get("have") or {}).items()}
                        tasks = [asyncio.create_task(self._guarded(x)) for x in (self._pump(), self._history(have), self._daily())]
                        await self._offer(m.get("release"))
                        self._spawn(self._send_notes())
                        if self._watch:
                            await self._full()
                    elif t == "wait":
                        self.online = True
                    elif t == "watch":
                        self._watch, self._changed = bool(m.get("on")), {}
                        if self._watch:
                            await self._full()
                    elif t == "req":
                        self._spawn(self._request(m))
                    elif t == "ok":
                        f = self._acks.pop(int(m.get("i") or 0), None)
                        if f and not f.done():
                            f.set_result(True)
                    elif t == "track":
                        await self._track(m.get("ids") or [])
                    elif t == "release":
                        await self._offer(m.get("release"))
                    elif t == "bye":
                        await self._removed()
                        return True
            finally:
                remove()
                for x in tasks:
                    x.cancel()
                for f in self._acks.values():
                    f.cancel()
                self._acks.clear()
                self._ws = None
        return False

    async def _guarded(self, coro) -> None:
        """Przerwane wysyłanie zamyka połączenie, żeby zestawić je od nowa i dosłać brakujące dane."""
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except (aiohttp.ClientError, ConnectionError, asyncio.TimeoutError):
            pass
        except Exception:  # noqa: BLE001
            _LOGGER.exception("EMS chmura: przerwane zadanie")
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()

    async def _removed(self) -> None:
        self.cfg = {"url": self.cfg.get("url", "")}
        self.error = "Instalacja została odłączona w chmurze."
        await self._save()

    def _spawn(self, coro) -> None:
        t = asyncio.create_task(coro)
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)

    async def _send(self, data: dict[str, Any]) -> None:
        ws = self._ws
        if ws is None or ws.closed:
            raise ConnectionResetError
        text = await self.hass.async_add_executor_job(dumps, data) if len(data) > 2 else dumps(data)
        async with self._send_lock:
            await ws.send_str(text)

    async def _acked(self, data: dict[str, Any]) -> None:
        """Wysyła i czeka na potwierdzenie: przy słabym łączu nie zapychamy pamięci."""
        self._n += 1
        f = self._acks[self._n] = asyncio.get_running_loop().create_future()
        await self._send({**data, "i": self._n})
        await asyncio.wait_for(f, 120)

    # ------------------------------------------------------------------ co widać z zewnątrz
    def visible(self) -> set[str]:
        """Encje pokazywane w chmurze: własne EMS, falownik, wskazane w ustawieniach EMS i pogoda."""
        now = time.monotonic()
        if self._visible and now - self._visible[0] < 60:
            return self._visible[1]
        hass, out = self.hass, set()
        if self.pi:
            out = set(hass.states.async_entity_ids())
        else:
            from homeassistant.helpers import entity_registry as er
            reg = er.async_get(hass)
            picked: set[str] = set()
            planner, rt = self.planner(), self.rt
            if planner is not None:
                walk_ids(entry_settings(planner), picked)
            if rt is not None:
                walk_ids(getattr(rt.devices, "devices", None), picked)
                walk_ids(rt.state.get("fleet"), picked)
                walk_ids(rt.state.get("energybill_cfg"), picked)
                anchor = rt.inv_watch._anchor()  # noqa: SLF001
                base = reg.async_get(anchor) if anchor else None
                if base is not None and base.device_id:
                    out |= {e.entity_id for e in reg.entities.values() if e.device_id == base.device_id}
            out |= {e.entity_id for e in reg.entities.values() if e.platform == DOMAIN}
            out |= {e for e in picked if hass.states.get(e) is not None}
            out |= set(hass.states.async_entity_ids("weather"))
        out = {e for e in out if e.split(".", 1)[0] not in PRIVATE}
        self._visible = (now, out)
        return out

    @callback
    def _on_state(self, event) -> None:
        if event.data.get("old_state") is None:              # nowa encja (np. pogoda, która wczytała się po EMS): policz listę widocznych od nowa
            self._visible = None
        if self._watch and self.cfg.get("owner"):
            self._changed[event.data["entity_id"]] = event.data.get("new_state")

    def _snapshot(self) -> dict[str, Any]:
        hass, seen = self.hass, self.visible()
        from homeassistant.helpers import entity_registry as er
        ents = {e.entity_id: {"entity_id": e.entity_id, "platform": e.platform, "device_id": e.device_id, "translation_key": e.translation_key, "name": e.name}
                for e in er.async_get(hass).entities.values() if e.entity_id in seen and not e.disabled_by}
        services = {d: {s: {} for s in v} for d, v in hass.services.async_services().items() if d in (DOMAIN, "notify", "solarman", *CONTROL)}
        return {"t": "states", "full": True, "states": {s.entity_id: state_json(s) for s in hass.states.async_all() if s.entity_id in seen},
                "entities": ents, "services": services}

    async def _full(self) -> None:
        self._changed = {}
        await self._send(self._snapshot())

    def _summary(self) -> dict[str, Any]:
        planner, h = self.planner(), self.hass
        cfg = entry_settings(planner) if planner is not None else {}
        v = {k: state_float(h, cfg.get(c)) for k, c in (("soc", CONF_SOC), ("pv", CONF_PV_POWER), ("load", CONF_LOAD_POWER), ("grid", CONF_GRID_POWER), ("batt", CONF_BATTERY_POWER))}
        st = next((s for s in h.states.async_all("sensor") if s.entity_id.endswith("monitor_status") and "issues" in s.attributes), None)
        alarms = [str(a.get("text") or f"{a.get('entity_id')} = {a.get('state')}") for a in (st.attributes.get("alarms") or []) if isinstance(a, dict)] if st else []
        first = self.main_inverter()
        v.update(alarms=alarms[:5], write=bool(first and (first.options or {}).get("allow_write")))
        rt = self.rt
        try:
            v["fc"] = rt.optimizer._read_pv_forecast_kwh("pv_forecast_today", "") if rt is not None else None  # noqa: SLF001
        except Exception:  # noqa: BLE001
            v["fc"] = None
        return v

    def _device_roles(self) -> tuple[dict[str, str], Any]:
        """Kondycja baterii i napięcia ogniw z urządzenia falownika, jeśli je podaje."""
        from homeassistant.helpers import device_registry as dr, entity_registry as er
        rt = self.rt
        anchor = rt.inv_watch._anchor() if rt is not None else None  # noqa: SLF001
        reg = er.async_get(self.hass)
        base = reg.async_get(anchor) if anchor else None
        if base is None or not base.device_id:
            return {}, None
        out: dict[str, str] = {}
        for eid in sorted(e.entity_id for e in reg.entities.values() if e.device_id == base.device_id and not e.disabled_by):
            for role, rx in MORE_ROLES.items():
                if role not in out and eid.startswith("sensor.") and rx.search(eid):
                    out[role] = eid
        try:
            dev = dr.async_get(self.hass).async_get(base.device_id)
        except Exception:  # noqa: BLE001
            dev = None
        return out, dev

    def roles(self) -> dict[str, str]:
        planner = self.planner()
        cfg = entry_settings(planner) if planner is not None else {}
        out = {k: str(cfg[k]) for k in ROLES if isinstance(cfg.get(k), str) and ENTITY.fullmatch(cfg[k])}
        try:
            out.update(self._device_roles()[0])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS chmura: opis urządzenia: %s", err)
        seen = self.visible()
        return {k: v for k, v in out.items() if v in seen}

    def _meta(self) -> dict[str, Any]:
        """Położenie zaokrąglone do około 5 km: wystarcza do pogody i porównania z sąsiednimi instalacjami."""
        planner = self.planner()
        cfg = entry_settings(planner) if planner is not None else {}
        out: dict[str, Any] = {"roles": self.roles(), "cap": cfg.get("battery_capacity_kwh"), "tariff": cfg.get("tariff_preset"),
                               "charge_w": cfg.get("max_charge_power_w"), "discharge_w": cfg.get("max_discharge_power_w")}
        lat, lon = self.hass.config.latitude, self.hass.config.longitude
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and (lat or lon) and (lat, lon) != (52.0, 19.0):      # 52, 19 = położenie jeszcze nieustawione
           
            out.update(lat=round(round(lat / 0.05) * 0.05, 2), lon=round(round(lon / 0.05) * 0.05, 2))
        kwp = 0.0
        for e in self.hass.config_entries.async_entries("forecast_solar") + self.hass.config_entries.async_entries("open_meteo_solar_forecast"):
            o = {**(e.data or {}), **(e.options or {})}
            try:
                kwp += float(o["kwp"]) if o.get("kwp") else float(o.get("modules_power") or o.get("modules power") or 0) / 1000.0
            except (TypeError, ValueError):
                pass
        out["kwp"] = round(kwp, 2) or None
        try:
            dev = self._device_roles()[1]
            out.update(model=str(getattr(dev, "model", None) or "")[:60], maker=str(getattr(dev, "manufacturer", None) or "")[:40],
                       serial=str(getattr(dev, "serial_number", None) or "")[:40], fw=str(getattr(dev, "sw_version", None) or "")[:60])
        except Exception:  # noqa: BLE001
            pass
        return out

    async def _pump(self) -> None:
        """Zmiany na żywo tylko wtedy, gdy ktoś patrzy; skrót do listy instalacji co minutę; pełny stan co pół godziny na wypadek awarii."""
        summary = full = meta = 0.0
        began = time.monotonic()
        while True:
            now = time.monotonic()
            if now - summary >= SUMMARY_S:
                v = self._summary()
                # tuż po starcie odczytów jeszcze nie ma: puste wartości skasowałyby w chmurze ostatnie znane
                if now - began > 180 or any(v[k] is not None for k in ("soc", "pv", "load", "grid", "batt")):
                    await self._send({"t": "sum", "v": v})
                    summary = now
            if now >= meta:
                await self._send({"t": "meta", "v": self._meta()})
                meta = now + (180.0 if meta == 0.0 else META_S)       # drugi raz po chwili, gdy falownik zdążył się już zgłosić
            if now - full >= SNAPSHOT_S and not self._watch:
                await self._full()
                full = now
            if self._changed:
                batch, self._changed = self._changed, {}
                seen = self.visible()
                states = {k: (state_json(v) if v is not None else None) for k, v in batch.items() if k in seen}
                if states:
                    await self._send({"t": "states", "states": states})
            await asyncio.sleep(SEND_S)

    # ------------------------------------------------------------------ historia
    def tracked(self) -> list[str]:
        """Encje, których historia trafia do chmury: przypisane w EMS oraz te, które ktoś ogląda na wykresach."""
        planner, picked = self.planner(), set()
        if planner is not None:
            walk_ids({k: v for k, v in entry_settings(planner).items() if k.startswith(("entity_", "energy_", "price_")) or str(v).startswith("sensor.")}, picked)
        picked |= set(self.cfg.get("track") or []) | set(self.roles().values())
        seen = self.visible()
        return sorted(e for e in picked if e in seen and e.split(".", 1)[0] in ("sensor", "number", "binary_sensor", "switch"))[:MAX_TRACK]

    async def _track(self, ids: list) -> None:
        old, seen = list(self.cfg.get("track") or []), self.visible()
        new = [str(i) for i in ids if str(i) in seen and str(i) not in old]
        if new and len(old) + len(new) <= MAX_TRACK:
            self.cfg["track"] = old + new
            await self._save()

    @staticmethod
    def _value(text: Any) -> float | None:
        if text in ("on", "off"):
            return 1.0 if text == "on" else 0.0
        try:
            v = float(text)
        except (TypeError, ValueError):
            return None
        return v if v == v and abs(v) < 1e12 else None

    def _describe(self, eid: str) -> list:
        st = self.hass.states.get(eid)
        a = st.attributes if st is not None else {}
        return [eid, "t" if a.get("state_class") in ("total", "total_increasing") else "m", str(a.get("unit_of_measurement") or "")]

    async def _history(self, have: dict[str, int]) -> None:
        """Najpierw luki (po awarii chmury, internetu albo świeżo dodane encje), potem punkt co 5 minut."""
        done = dict(have)
        await asyncio.sleep(5)
        while True:
            now = time.time()
            for eid in self.tracked():
                last = done.get(eid, 0)
                if now - last > 1.2 * STEP:
                    try:
                        await self._backfill(eid, max(last, now - BACKFILL_DAYS * 86400), now)
                    except (aiohttp.ClientError, ConnectionError, asyncio.TimeoutError):
                        raise
                    except Exception as err:  # noqa: BLE001
                        _LOGGER.warning("EMS chmura: historia %s: %s", eid, err)
                    done[eid] = now
                    await asyncio.sleep(0.2)                  # Raspberry Pi Zero ma też inne zajęcia
            now = time.time()
            await asyncio.sleep(STEP - now % STEP + 1)
            t = int(time.time()) // STEP * STEP
            names, rows = [], []
            for eid in self.tracked():
                if eid not in done:
                    continue
                st = self.hass.states.get(eid)
                v = self._value(st.state) if st is not None else None
                if v is not None:
                    rows.append([len(names), t, v])
                    names.append(self._describe(eid))
                done[eid] = t                                # brak odczytu to przerwa w danych, nie powód do ponownego szukania w bazie
            if rows:
                await self._acked({"t": "hist", "n": names, "r": rows})
            self.cfg["sent_ts"] = t

    async def _backfill(self, eid: str, start: float, now: float) -> None:
        points: dict[int, float] = {}
        detail = now - DETAIL_DAYS * 86400
        info = self._describe(eid)
        if start < detail and eid.startswith("sensor."):
            for r in (await self._local_stats(eid, start, detail)).get(eid) or []:
                v = r.get("state") if info[1] == "t" else r.get("mean")
                ts = float(r["start"]) + (3590 if info[1] == "t" else 1800)
                if isinstance(v, (int, float)):
                    points[int(ts) // STEP * STEP] = float(v)
        raw = await self._local_states(eid, max(start, detail), now)
        if raw:
            i, cur = 0, None
            t = int(max(start, detail, raw[0][0])) // STEP * STEP + STEP
            while t <= now:
                while i < len(raw) and raw[i][0] <= t:
                    cur = self._value(raw[i][1])
                    i += 1
                if cur is not None:
                    points[t] = cur
                t += STEP
        rows = [[0, t, v] for t, v in sorted(points.items()) if t > start]
        for k in range(0, len(rows), CHUNK):
            await self._acked({"t": "hist", "n": [info], "r": rows[k:k + CHUNK]})

    async def _local_stats(self, eid: str, a: float, b: float) -> dict:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        return await get_instance(self.hass).async_add_executor_job(statistics_during_period, self.hass, dt_util.utc_from_timestamp(a), dt_util.utc_from_timestamp(b), {eid}, "hour", None, {"mean", "state"})

    async def _local_states(self, eid: str, a: float, b: float) -> list[tuple[float, str]]:
        from homeassistant.components.recorder import get_instance
        rec = get_instance(self.hass)
        if self.pi:
            got = await rec.async_add_executor_job(rec.history, [eid], a, b)
            return [(float(x["lu"]), x["s"]) for x in got.get(eid) or []]
        from homeassistant.components.recorder.history import state_changes_during_period
        fn = lambda: state_changes_during_period(self.hass, dt_util.utc_from_timestamp(a), dt_util.utc_from_timestamp(b), eid, no_attributes=True)  # noqa: E731
        got = await rec.async_add_executor_job(fn)
        return [(s.last_updated.timestamp(), s.state) for s in got.get(eid) or []]

    async def _daily(self) -> None:
        """Raz na dobę kopia EMS bez haseł: zyski, rachunki i dzienniki, których nie ma w odczytach."""
        while True:
            await asyncio.sleep(random.uniform(60, 600))
            rt, day = self.rt, dt_util.now().date().isoformat()
            if rt is not None and self.cfg.get("backup_day") != day and (dt_util.now().hour >= 1 or not self.cfg.get("backup_day")):
                try:
                    made = await rt.backup.make(["settings", "config", "energy", "learning", "devices", "journal", "inverter"], quiet=True)
                    await self._acked({"t": "backup", "data": made["data"]})
                    self.cfg["backup_day"] = day
                    await self._save()
                except ValueError as err:
                    _LOGGER.warning("EMS chmura: nocna kopia: %s", err)
            await asyncio.sleep(1800)

    # ------------------------------------------------------------------ polecenia z chmury
    async def _request(self, m: dict[str, Any]) -> None:
        status, body = 200, None
        async with self._slots:
            try:
                status, body = await self._local(str(m.get("m") or "POST"), str(m.get("p")), m.get("b"))
            except Refused as err:
                status, body = 403, {"error": str(err)}
            except (HomeAssistantError, ValueError) as err:
                status, body = 400, {"error": str(err) or type(err).__name__, "code": getattr(err, "code", None)}
            except asyncio.TimeoutError:
                status, body = 504, {"error": "EMS nie odpowiedział na czas"}
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("EMS chmura: polecenie %s", m.get("p"))
                status, body = 400, {"error": type(err).__name__}
        try:
            await self._send({"t": "res", "i": m.get("i"), "s": status, "b": body})
        except (ConnectionError, aiohttp.ClientError):
            pass

    async def _local(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        if path not in PI_PATHS:
            raise Refused("To można zrobić tylko w domu, w lokalnym panelu EMS")
        if path == "ws":
            self._check_ws(body)
            await self._check_backup(body)
        if self.pi:
            return await self._pi(method, path, body)
        if path == "ws":
            return 200, await self._ha_ws(body)
        if path == "status":
            return 200, self._ha_status()
        if path == "write":
            return 200, await self._ha_write(body)
        if path == "release":
            return 200, await self.install() if (body or {}).get("install") else {"found": self.view()["release"]}
        if path == "restart":
            await self.hass.services.async_call("homeassistant", "restart", {}, blocking=False)
            return 200, {"ok": True}
        raise Refused("W Home Assistant ustawisz to w jego ustawieniach")

    def _only_ours(self, data: Any, why: str) -> None:
        """Żadna encja spoza EMS nie może wejść do ustawień przez chmurę: potem dałoby się nią sterować."""
        from homeassistant.helpers import entity_registry as er
        seen, reg = self.visible(), er.async_get(self.hass).entities
        if any(i not in seen and (self.hass.states.get(i) is not None or i in reg) for i in every_id(data)):
            raise Refused(why)

    async def _check_backup(self, m: dict[str, Any]) -> None:
        """Kopia przychodzi spakowana, więc zaglądamy do środka przed przywróceniem."""
        data = m.get("service_data") or {}
        if self.pi or m.get("type") != "call_service" or m.get("domain") != DOMAIN or m.get("service") != "backup_restore":
            return
        from .backup import unpack

        def read() -> dict[str, Any]:
            try:
                return unpack(base64.b64decode(str(data.get("data") or ""), validate=True))["parts"]
            except (ValueError, TypeError, RecursionError) as err:
                raise ValueError("To nie jest kopia EMS albo plik jest uszkodzony") from err
        parts = await self.hass.async_add_executor_job(read)
        # historia i dzienniki niczego nie włączają; konfiguracji i urządzeń przez chmurę nie przywracamy wcale
        self._only_ours({k: v for k, v in parts.items() if k in (data.get("parts") or []) and k == "settings"},
                        "W kopii są urządzenia spoza EMS. Taką kopię przywrócisz tylko w domu.")

    def _check_ws(self, m: Any) -> None:
        """Granica zaufania: nawet przejęty serwer nie ruszy niczego poza EMS i falownikiem."""
        if not isinstance(m, dict):
            raise Refused("Złe polecenie")
        kind = m.get("type")
        if kind == "call_service":
            domain, service, data = m.get("domain"), str(m.get("service")), m.get("service_data") or {}
            if not isinstance(data, dict):
                raise Refused("Złe polecenie")
            if domain == DOMAIN:
                if service in LOCAL_ONLY:
                    raise Refused("Połączenie z chmurą zmienisz tylko w domu")
                if service.startswith("inverters_"):          # dodawanie falownika zdalnie: tylko adresy z sieci domowej, bez listy urządzeń Home Assistanta
                    if data.get("other"):
                        raise Refused("Falownik z innej integracji Home Assistanta dodasz tylko w domu")
                    m["service_data"] = {**data, "cloud": True}
                if service == "batteries":                     # bateria zdalnie: kabel, Bluetooth i drugi EMS; encje Home Assistanta tylko w domu
                    if not self.pi and data.get("src") == "ha":
                        raise Refused("Nowe urządzenia z Home Assistanta dodasz tylko w domu")
                    m["service_data"] = {**data, "cloud": True}
                parts = set(data.get("parts") or []) if service in ("backup_make", "backup_restore") else set()
                if "secrets" in parts:
                    raise Refused("Hasła zapiszesz i przywrócisz tylko w domu")
                if not self.pi:                       # inaczej przez listę urządzeń EMS dałoby się sięgnąć po bramę albo dowolny przełącznik w domu
                    if service in ("devices_discover", "fleet_discover"):
                        raise Refused("Nowe urządzenia z Home Assistanta dodasz tylko w domu")
                    if service == "backup_restore" and parts & {"config", "devices"}:
                        raise Refused("Konfigurację integracji i listę urządzeń przywrócisz tylko w domu")
                    self._only_ours(data, "Nowe urządzenia z Home Assistanta dodasz tylko w domu")
                return
            if domain == "weather" and service in ("get_forecasts", "get_forecast"):
                pass
            elif service not in CONTROL.get(domain, ()):
                raise Refused("Tego polecenia nie przyjmuję przez chmurę")
            target = {**data, **(m.get("target") or {})}
            ids = target.get("entity_id")
            ids = [ids] if isinstance(ids, str) else ids
            if not ids or not isinstance(ids, list) or set(target) & {"device_id", "area_id", "floor_id", "label_id"}:
                raise Refused("Polecenie musi wskazywać encję")
            if any(i not in self.visible() or i.split(".", 1)[0] != domain for i in ids):
                raise Refused("Ta encja nie należy do EMS")
            return
        if kind not in WS_KINDS and not re.fullmatch(r"bms_komp_dec/(pge|osd)_\w+", str(kind)):
            raise Refused("Tego polecenia nie przyjmuję przez chmurę")
        if str(kind).startswith("frontend/") and not str(m.get("key") or "").startswith("bms"):
            raise Refused("Tego polecenia nie przyjmuję przez chmurę")
        ids = m.get("entity_ids") or m.get("statistic_ids") or ([m["entity_id"]] if m.get("entity_id") else [])
        if any(not isinstance(i, str) or (":" not in i and i not in self.visible()) for i in ids):
            raise Refused("Ta encja nie należy do EMS")

    async def _pi(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        pi = self.pi
        async with async_get_clientsession(self.hass).request(method, f"http://127.0.0.1:{pi['port']}/api/{path}", json=body if method == "POST" else None,
                                                              headers={"X-Ems-Cloud": pi["token"]}, timeout=aiohttp.ClientTimeout(total=85)) as r:
            return r.status, await r.json(content_type=None)

    async def _ha_user(self):
        user = await self.hass.auth.async_get_user(self.cfg.get("user")) if self.cfg.get("user") else None
        if user is None or not user.is_active or not user.is_admin:
            raise Refused("Konto Home Assistanta, które połączyło chmurę, nie jest już administratorem. Połącz ponownie w domu.")
        return user

    async def _ha_ws(self, m: dict[str, Any]) -> dict[str, Any]:
        user = await self._ha_user()
        if m["type"] == "call_service":
            ctx = Context(user_id=user.id)
            res = await asyncio.wait_for(self.hass.services.async_call(m["domain"], m["service"], m.get("service_data") or {}, blocking=True, context=ctx,
                                                                      target=m.get("target"), return_response=bool(m.get("return_response"))), 85)
            return {"result": {"context": {"id": ctx.id}, "response": res}}
        from homeassistant.components.websocket_api.connection import ActiveConnection
        loop = asyncio.get_running_loop()
        answer: asyncio.Future = loop.create_future()

        def send(msg) -> None:
            data = json.loads(msg) if isinstance(msg, (bytes, bytearray, str)) else msg
            if not answer.done() and data.get("type") == "result":
                answer.set_result(data)

        # od 2026 roku Home Assistant wymaga też adresu klienta; starsze wersje go nie znają
        extra = {"remote": None} if "remote" in ActiveConnection.__init__.__code__.co_varnames else {}
        conn = ActiveConnection(_LOGGER, self.hass, send, user, SimpleNamespace(id="ems_chmura"), **extra)
        try:
            conn.async_handle({**m, "id": 1})
            data = await asyncio.wait_for(answer, 85)
        finally:
            conn.async_handle_close()
        if not data.get("success"):
            raise HomeAssistantError(str((data.get("error") or {}).get("message") or "Błąd polecenia"))
        return {"result": data.get("result")}

    def _ha_status(self) -> dict[str, Any]:
        def info(e):
            return None if e is None else {"state": getattr(e.state, "value", e.state), "error": getattr(e, "reason", None), "allow_write": bool((e.options or {}).get("allow_write")),
                                           "host": (e.options or {}).get("host"), "title": e.title}
        inv, first = self.inverters(), self.main_inverter()
        return {"version": VERSION, "ha": True, "inverter": info(first), "inverters": [info(e) for e in inv], "planner": info(self.planner()),
                "release": self.view()["release"]}

    async def _ha_write(self, body: Any) -> dict[str, Any]:
        """Zezwolenie na zapis do falownika podłączonego bezpośrednio. Falownikiem z innej integracji zarządza Home Assistant."""
        allow, inv = bool((body or {}).get("allow")), [e for e in [self.main_inverter()] if e is not None]     # dodatkowe falowniki są tylko do odczytu
        if not inv:
            raise ValueError("Falownik nie jest podłączony bezpośrednio przez EMS")
        if allow and (body or {}).get("confirm") is not True:
            raise ValueError("Potwierdź, że nic innego nie steruje tym falownikiem")
        for e in inv:
            if bool((e.options or {}).get("allow_write")) != allow:
                self.hass.config_entries.async_update_entry(e, options={**(e.options or {}), "allow_write": allow})
        rt = self.rt
        if rt is not None:
            rt.log.add("mode", f"Przez chmurę: zapis do falownika {'WŁĄCZONY' if allow else 'wyłączony'}", "warn" if allow else "ok")
        return {"ok": True}

    # ------------------------------------------------------------------ nowe wersje
    def newer(self, rel: dict[str, Any]) -> bool:
        if self.pi:
            return int(rel.get("build") or 0) > int(self.pi.get("build") or 0)
        from .selfupdate import ver
        return ver(rel.get("version")) > ver(VERSION)

    # ------------------------------------------------------------------ powiadomienia w aplikacji na telefonie
    def note(self, kind: str, group: str, title: str, text: str, crit: bool) -> None:
        """Powiadomienie EMS idzie do chmury, a stamtąd na telefon właściciela. Po awarii łączności dosyłamy tylko świeże."""
        if not self.cfg.get("owner"):
            return
        self._notes = [*self._notes, {"kind": kind[:40], "group": group, "title": str(title)[:200], "text": str(text)[:800], "crit": bool(crit), "ts": int(time.time())}][-20:]
        if self.online:
            self._spawn(self._send_notes())

    async def _send_notes(self) -> None:
        while self._notes and self.online:
            v = self._notes.pop(0)
            if time.time() - v["ts"] > 1800:
                continue
            try:
                await self._send({"t": "note", "v": v})
            except (aiohttp.ClientError, ConnectionError, RuntimeError):
                self._notes.insert(0, v)
                return

    async def _offer(self, rel: Any) -> None:
        self.release = rel if isinstance(rel, dict) and rel.get("kind") == ("pi" if self.pi else "ha") else None
        if not self.release or not self.newer(self.release) or self.cfg.get("told") == self.release.get("version"):
            return
        self.cfg["told"] = self.release.get("version")
        await self._save()
        rt = self.rt
        if rt is not None:
            await rt.monitor.notifier.send("update_available", f"⬆ EMS: nowa wersja {self.release['version']}", f"{str(self.release.get('notes') or '')[:400]}\n\nZainstalujesz ją w panelu: Ustawienia → Chmura.".strip())

    def source(self) -> dict[str, Any]:
        """Skąd wersja bez Home Assistanta pobiera wydanie."""
        return {"url": f"{self.cfg['url']}/agent/wydanie/ems.json", "headers": self._headers()} if self.cfg.get("owner") else {}

    async def install(self) -> dict[str, Any]:
        if not self.release or not self.newer(self.release):
            raise ValueError("Masz już najnowszą wersję")
        if self.pi:
            status, body = await self._pi("POST", "release", {"install": True, "cloud": True})
            if status != 200:
                raise ValueError(str((body or {}).get("error") or "Aktualizacja się nie udała"))
            return {"ok": True, "text": "Nowa wersja pobrana. EMS uruchamia się ponownie, odśwież za 2 minuty."}
        from . import selfupdate
        url = f"{self.cfg['url']}/agent/wydanie/{self.release['file']}"
        async with async_get_clientsession(self.hass).get(url, headers=self._headers(), timeout=aiohttp.ClientTimeout(total=600), allow_redirects=False) as r:
            if r.status != 200:
                raise ValueError(f"Serwer aktualizacji odpowiedział {r.status}")
            blob = bytearray()
            async for part in r.content.iter_chunked(65536):
                blob += part
                if len(blob) > selfupdate.MAX_ZIP:
                    raise ValueError("Paczka jest za duża")
        await selfupdate.stage(self.hass, dict(self.release), bytes(blob))
        rt = self.rt
        if rt is not None:
            rt.log.add("system", f"Nowa wersja {self.release['version']} sprawdzona i gotowa. Home Assistant uruchamia się ponownie.", "ok")

        async def _restart() -> None:
            await asyncio.sleep(2)
            await self.hass.services.async_call("homeassistant", "restart", {}, blocking=False)
        self._spawn(_restart())
        return {"ok": True, "text": f"Wersja {self.release['version']} jest gotowa. Home Assistant uruchamia się ponownie, wróć za 2–3 minuty."}


async def async_get_link(hass: HomeAssistant) -> CloudLink:
    """Jeden łącznik na cały program: przetrwa przeładowanie planera (np. po zmianie konfiguracji albo przywróceniu kopii)."""
    link = hass.data.get(DATA)
    if link is None:
        link = hass.data[DATA] = CloudLink(hass)
        await link.async_load()
        hass.bus.async_listen_once("homeassistant_stop", link.async_stop)
    return link
