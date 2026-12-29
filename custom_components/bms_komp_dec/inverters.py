"""Ekran „Falowniki”: wyszukiwanie, próbny odczyt, dodawanie, zmiana i usuwanie dodatkowych falowników.

Falownikiem z planera (głównym dla EMS) steruje reszta integracji. Pozostałe są tylko czytane: ich wpisy powstają zawsze z wyłączonym
zapisem, a próbny odczyt używa wyłącznie funkcji odczytu. Połączenie zapisujemy dopiero, gdy falownik odpowiedział („token” z próby)."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import secrets
import time
from types import SimpleNamespace
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from . import fleet as fl
from .const import (CONF_BATTERY_CAPACITY_KWH, CONF_BATTERY_POWER, CONF_BATTERY_TEMPERATURE, CONF_ENERGY_PV_TODAY, CONF_GRID_POWER, CONF_LOAD_POWER,
                    CONF_PV_POWER, CONF_SOC, DOMAIN)
from .direct import is_inverter_entry
from .helpers import reset_foreign

_LOGGER = logging.getLogger(__name__)
PROBE_S, READY_S, POLL_S, TOKEN_S = 60.0, 45.0, 0.5, 900.0
AUTO, HOST_RE = "auto", re.compile(r"[A-Za-z0-9]([A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?")
_RATED = ("_device_rated_power", "_rated_power", "_nominal_power")
_CABLE = {"missing": "Nie ma takiego portu. Sprawdź, czy kabel jest włożony.", "denied": "Brak uprawnień do portu kabla.",
          "busy": "Port kabla jest zajęty przez inny program."}


def _kw(v: float | None, unit: str) -> float | None:
    return None if v is None else v / 1000.0 if unit == "w" else v * 1000.0 if unit == "mw" else v


def reading(hass, eid: str) -> float | None:
    """Odczyt encji: moc w kW, energia w kWh, reszta bez zmian."""
    from .helpers import state_float
    v = state_float(hass, eid) if eid else None
    if v is None:
        return None
    unit = str((hass.states.get(eid).attributes or {}).get("unit_of_measurement") or "").strip().lower()
    return v / 1000.0 if unit in ("w", "wh") else v * 1000.0 if unit in ("mw", "mwh") else v


def main_entry(hass, cfg: dict[str, Any] | None = None):
    """Wpis falownika, którym steruje EMS: ten, do którego należą encje z ustawień planera; dodatkowych (extra) nigdy nie zwraca."""
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if is_inverter_entry(e)]
    if cfg:
        try:
            from homeassistant.helpers import entity_registry as er
            reg = er.async_get(hass)
            for key in (CONF_PV_POWER, CONF_SOC, CONF_GRID_POWER, CONF_LOAD_POWER):
                ent = reg.async_get(cfg.get(key)) if cfg.get(key) else None
                for e in entries:
                    if ent is not None and getattr(ent, "config_entry_id", None) == e.entry_id:
                        return e
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS falowniki: rejestr encji: %s", err)
    return next((e for e in entries if not (e.data or {}).get("extra")), None)


class Inverters:
    def __init__(self, rt) -> None:
        self.rt = rt
        self.hass = rt.hass
        self._probes: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._main: tuple[float, dict[str, Any] | None] = (0.0, None)

    # ------------------------------------------------------------------ falownik sterowany przez EMS
    def _records(self, entry_id: str | None = None, device_id: str | None = None) -> list[dict[str, Any]]:
        """Encje jednego falownika w postaci, którą rozumie fleet.discover."""
        from homeassistant.helpers import entity_registry as er
        out = []
        for ent in er.async_get(self.hass).entities.values():
            if getattr(ent, "disabled_by", None) or (entry_id and getattr(ent, "config_entry_id", None) != entry_id) or (device_id and ent.device_id != device_id):
                continue
            st = self.hass.states.get(ent.entity_id)
            unit = (st.attributes or {}).get("unit_of_measurement") if st is not None else None
            out.append({"eid": ent.entity_id, "device_id": "x", "device": "Falownik", "unit": str(unit or ""),
                        "name": getattr(ent, "original_name", None) or getattr(ent, "name", None) or ""})
        return out

    def main(self) -> dict[str, Any] | None:
        """Opis falownika z planera: encje z ustawień EMS, a temperatura, tryb i kod błędu z tego samego urządzenia."""
        at, spec = self._main
        now = time.monotonic()
        if spec is None or now - at > 60:
            spec = self._main_spec()
            self._main = (now, spec)
        if spec:
            spec["inverter"]["sign"] = spec["battery"]["sign"] = self.rt.battery_sign()["sign"]
        return spec

    def _main_spec(self) -> dict[str, Any] | None:
        rt, hass, cfg = self.rt, self.hass, self.rt.cfg
        pv, soc = str(cfg.get(CONF_PV_POWER) or ""), str(cfg.get(CONF_SOC) or "")
        if hass.states.get(pv) is None and hass.states.get(soc) is None:
            return None
        found, name, entry, label = {}, "Falownik", "", ""
        try:
            from homeassistant.helpers import device_registry as dr, entity_registry as er
            ent = er.async_get(hass).async_get(pv if hass.states.get(pv) is not None else soc)
            if ent is not None and ent.device_id:
                dev = dr.async_get(hass).async_get(ent.device_id)
                name = getattr(dev, "name_by_user", None) or getattr(dev, "name", None) or name
                label = str(getattr(dev, "manufacturer", None) or "")
                found = next(iter(fl.discover(self._records(device_id=ent.device_id), {}, own=True)["inverters"]), {})
            own = main_entry(hass, cfg)
            if own is not None and ent is not None and ent.config_entry_id == own.entry_id:
                entry, name = own.entry_id, own.title
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS falowniki: falownik główny: %s", err)
        ids = {"pv_eid": pv, "grid_eid": cfg.get(CONF_GRID_POWER), "load_eid": cfg.get(CONF_LOAD_POWER), "batt_eid": cfg.get(CONF_BATTERY_POWER),
               "day_eid": cfg.get(CONF_ENERGY_PV_TODAY), "temp_eid": found.get("temp_eid"), "mode_eid": rt.eid("work_mode"), "fault_eid": found.get("fault_eid")}
        ids = {k: str(v) if v and hass.states.get(str(v)) is not None else "" for k, v in ids.items()}
        try:
            cap = float(rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH) or 0.0)
        except (TypeError, ValueError):
            cap = 0.0
        return {"eids": {e for e in (*ids.values(), soc) if e},
                "inverter": {"name": "Falownik" if name in ("Inverter", "inverter") else name, "label": "" if label in ("Solarman", "Falownik") else label, "entry": entry, "kwp": 0, "sign": -1, **ids},
                "battery": {"name": "Bateria", "capacity_kwh": cap, "type": "LV", "soc_eid": soc, "power_eid": ids["batt_eid"], "sign": -1,
                            "temp_eid": str(cfg.get(CONF_BATTERY_TEMPERATURE) or "")}}

    # ------------------------------------------------------------------ krok 1: co jest w sieci
    @staticmethod
    def _key(o: dict[str, Any]) -> tuple[str, int, int]:
        """Co odróżnia połączenia: adres, port i numer Modbus (za jedną bramką może stać kilka falowników)."""
        return str(o.get("host") or ""), int(o.get("port") or 8899), int((o.get("additional_options") or {}).get("mb_slave_id") or 1)

    def _taken(self) -> dict[tuple[str, int, int], str]:
        return {self._key(e.options or {}): e.title for e in self.hass.config_entries.async_entries(DOMAIN) if is_inverter_entry(e)}

    async def scan(self, cloud: bool = False) -> dict[str, Any]:
        """Loggery w sieci, kable USB, lista marek i falowniki z innych integracji Home Assistanta. Niczego nie zapisuje."""
        from .direct.discovery import discover
        from .direct.maps import catalog
        from .direct.serialrtu import list_ports, port_key
        loop, found = asyncio.get_running_loop(), []
        taken = self._taken()
        hosts = {k[0]: t for k, t in taken.items()}
        try:
            async with asyncio.timeout(8):
                async for x in await discover(self.hass):
                    if x.get("ip") and x["ip"] not in {f["host"] for f in found}:
                        found.append({"host": x["ip"], "label": "Logger Solarman (Deye i pokrewne)", "serial": str(x.get("serial") or ""), "added": hosts.get(x["ip"], "")})
        except Exception as err:  # noqa: BLE001 — brak rozgłoszeń w sieci to nie błąd: adres można wpisać
            _LOGGER.debug("EMS falowniki: wyszukiwanie w sieci: %s", err)
        brands = await loop.run_in_executor(None, catalog)
        ports = await loop.run_in_executor(None, list_ports)
        used = {await loop.run_in_executor(None, port_key, h) for h in hosts if h.startswith("/")}
        others = []
        if not cloud:
            from .discover import async_fleet_discover
            cfg, _m = self.rt.fleet_cfg()
            res = await async_fleet_discover(self.hass, cfg)
            bats = {b["power_eid"]: b for b in res["batteries"]}
            others = [{"id": i["pv_eid"], "name": i["name"], "soc_eid": (bats.get(i.get("batt_eid")) or {}).get("soc_eid", "")} for i in res["inverters"]]
        return {"found": found, "others": others, "ports": [p for p in ports if port_key(p["path"]) not in used],
                "brands": [{k: b[k] for k in ("id", "label", "models", "guide", "notes", "port", "slave", "ask")} for b in {b["id"]: b for b in reversed(brands)}.values()][::-1],
                "free": fl.MAX_INVERTERS - len(self.rt.fleet_cfg()[0]["inverters"])}

    # ------------------------------------------------------------------ krok 2: próbny odczyt
    async def probe(self, data: dict[str, Any]) -> dict[str, Any]:
        """Łączy się z falownikiem, czyta i rozłącza. Zwraca odczyty do porównania z ekranem falownika i „token” do dodania."""
        if self._lock.locked():
            raise HomeAssistantError("Poprzednie sprawdzanie jeszcze trwa")
        async with self._lock:
            try:
                async with asyncio.timeout(PROBE_S):
                    got = await (self._probe_other(str(data["other"])) if data.get("other") else self._probe_net(data))
            except TimeoutError:
                raise HomeAssistantError("Falownik nie odpowiedział w minutę. Sprawdź adres i czy żaden inny program nie zajmuje połączenia.") from None
        cfg, _m = self.rt.fleet_cfg()
        v = got["values"]
        skip = str(data.get("replace") or "")
        grids = {i["id"]: reading(self.hass, i["grid_eid"]) for i in cfg["inverters"] if i["id"] != skip and not i["meter"]}
        same = fl.same_meter(v["grid"], grids)
        token = secrets.token_urlsafe(12)
        now = time.monotonic()
        self._probes = {k: p for k, p in self._probes.items() if now - p["at"] < TOKEN_S}
        self._probes[token] = {**got, "at": now, "same": same}
        return {"token": token, "label": got["label"], "values": v, "same_meter": same, "has_battery": v["soc"] is not None}

    def _host(self, data: dict[str, Any]) -> str:
        host = str(data.get("host") or "").strip()
        try:
            ip = ipaddress.ip_address(host)
            ok = ip.is_private and not ip.is_unspecified and not ip.is_multicast and not (data.get("cloud") and (ip.is_loopback or ip.is_link_local))
        except ValueError:
            ok = bool(HOST_RE.fullmatch(host)) and not data.get("cloud") and not re.fullmatch(r"[\d.]+", host)
        if not ok:
            raise HomeAssistantError("Wpisz adres IP falownika z domowej sieci, np. 192.168.1.50")
        return host

    async def _options(self, data: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Opcje wpisu falownika (zapis zawsze wyłączony) i nazwa marki."""
        from .direct import serialrtu as rtu
        from .direct.maps import catalog, identify
        loop = asyncio.get_running_loop()
        brands = {}
        for b in await loop.run_in_executor(None, catalog):
            brands.setdefault(b["id"], b)
        pick = str(data.get("brand") or AUTO)
        if pick != AUTO and pick not in brands:
            raise HomeAssistantError("Nieznana marka falownika")
        taken = self._taken()
        old = self._entry_of(str(data.get("replace") or ""))
        mine = self._key(old.options or {}) if old else None
        slave = _int(data.get("slave"), 1, 255)
        if cable := str(data.get("cable") or "").strip():
            if not rtu.valid_port(cable):
                raise HomeAssistantError("Wybierz kabel z listy")
            if any(h.startswith("/") and rtu.port_key(h) == rtu.port_key(cable) and (h, p, s) != mine for h, p, s in taken):
                raise HomeAssistantError("Ten kabel obsługuje już inny falownik. Na jednym kablu może być na razie jeden.")
            if mine and mine[0].startswith("/") and rtu.port_key(mine[0]) == rtu.port_key(cable):
                raise HomeAssistantError("Ten falownik już korzysta z tego kabla")
            try:
                found = await rtu.probe(cable, _int(data.get("baud"), 0, 1000000) or 0, slave or 1)
            except rtu.SerialPortError as err:
                raise HomeAssistantError(_CABLE.get(err.reason, "To urządzenie nie działa jako port szeregowy.")) from err
            except OSError as err:
                raise HomeAssistantError(f"Błąd kabla: {err}") from err
            if not found:
                raise HomeAssistantError("Falownik nie odpowiada na kablu. Sprawdź gniazdo RS485, zamień przewody A i B oraz sprawdź numer Modbus w falowniku.")
            b = brands.get(pick)
            return {"host": cable, "transport": rtu.TRANSPORT, "baud": found["baud"], "lookup_file": b["profile"] if b else "Auto", "allow_write": False,
                    "additional_options": {"mb_slave_id": found["slave"]}}, b["brand"] if b else ""
        host = self._host(data)
        b = brands.get(pick)
        if b is None:                                                           # rozpoznanie po rejestrze z nazwą modelu; bez niego: logger Solarman
            hit = await identify(host)
            b = brands.get(hit[0]["id"]) if hit else None
            if b is not None:
                b = next((x for x in await loop.run_in_executor(None, catalog) if x["id"] == hit[0]["id"] and x["profile"] == hit[0]["profile"]), b)
        opts = {"host": host, "port": _int(data.get("port"), 1, 65535) or (b["port"] if b else 8899), "transport": b["transport"] if b else "tcp",
                "lookup_file": b["profile"] if b else "Auto", "allow_write": False, "additional_options": {"mb_slave_id": slave or (b["slave"] if b else 1)}}
        if b and b["ask"] == "serials":
            from .direct.luxpower import serials
            try:
                serials(data.get("serials"))
            except ValueError as err:
                raise HomeAssistantError(str(err)) from None
            opts["serials"] = str(data["serials"]).strip()
        key = self._key(opts)
        if key in taken and key != mine:
            raise HomeAssistantError(f"Ten falownik jest już dodany jako „{taken[key]}”")
        return opts, b["brand"] if b else ""

    async def _probe_net(self, data: dict[str, Any]) -> dict[str, Any]:
        opts, brand = await self._options(data)
        from .direct.device import Device
        from .direct.maps import MapDevice, is_map
        from .direct.provider import ConfigurationProvider
        entry = SimpleNamespace(entry_id="proba", title=brand or "Falownik", options=opts, data={"kind": "inverter"})
        conf = ConfigurationProvider(self.hass, entry)
        dev = (MapDevice if is_map(conf.filename) else Device)(conf)
        try:
            await dev.setup()
            raw = await dev.get(0)
            items = dev.profile.parser.get_entity_descriptions()
            info = dev.profile.info or {}
        except TimeoutError:
            raise HomeAssistantError(self._silent(opts, brand)) from None
        except HomeAssistantError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.info("EMS falowniki: próba połączenia z %s: %s", opts["host"], err)
            raise HomeAssistantError(self._silent(opts, brand)) from err
        finally:
            await self._close(dev)
        ents, vals = [], {}
        for d in items:
            plat, key = str(d.get("platform") or "sensor"), str(d.get("key") or "")
            eid = f"{plat}.x_{key[: -len(plat) - 1] if key.endswith('_' + plat) else key}"
            got = (raw or {}).get(key)
            vals[eid] = got[0] if isinstance(got, tuple) else got
            ents.append({"eid": eid, "device_id": "x", "device": "x", "unit": str(d.get("unit_of_measurement") or d.get("uom") or "")})
        units = {e["eid"]: e["unit"].strip().lower() for e in ents}
        found = fl.discover(ents, {}, own=True)
        inv, bat = next(iter(found["inverters"]), None), next(iter(found["batteries"]), None)
        if inv is None or fl._num(vals.get(inv["pv_eid"])) is None:  # noqa: SLF001
            raise HomeAssistantError("Urządzenie odpowiada, ale nie podaje mocy paneli. Wybierz markę falownika z listy.")
        soc_eid = (bat or {}).get("soc_eid") or fl._pick(ents, fl._SOC_S, ("%",))  # noqa: SLF001

        def num(eid: str, power: bool = True) -> float | None:
            v = fl._num(vals.get(eid)) if eid else None  # noqa: SLF001
            return _kw(v, units.get(eid, "")) if power else v
        day = num(inv["day_eid"], False)
        values = {"pv": num(inv["pv_eid"]), "grid": num(inv["grid_eid"]), "load": num(inv["load_eid"]), "batt": num(inv["batt_eid"]), "soc": num(soc_eid, False),
                  "today": day / 1000.0 if day is not None and units.get(inv["day_eid"]) == "wh" else day, "temp": num(inv["temp_eid"], False)}
        rated = num(fl._pick(ents, _RATED, ("w", "kw")))  # noqa: SLF001
        name = brand or str(info.get("manufacturer") or "") or ("Deye" if "deye" in str(info.get("filename") or opts["lookup_file"]).lower() or opts["lookup_file"] == "Auto" else "Falownik")
        return self._result(values, f"{name} {rated:g} kW" if rated and 0.3 <= rated <= 500 else name, options=opts, entity=None)

    @staticmethod
    def _silent(opts: dict[str, Any], brand: str) -> str:
        if str(opts["host"]).startswith("/"):
            return "Falownik nie odpowiada na kablu"
        return (f"Falownik pod adresem {opts['host']} nie odpowiada na porcie {opts['port']}. Sprawdź adres"
                + (" i kroki z instrukcji." if brand else " albo wybierz markę z listy: zobaczysz instrukcję."))

    @staticmethod
    async def _close(dev) -> None:
        """Rozłącza i usuwa ślady próby (mapy zapisują liczniki dzienne pod id wpisu)."""
        store = getattr(dev, "_store", None)
        if store is not None:
            dev._store = None  # noqa: SLF001
        try:
            await dev.shutdown()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS falowniki: zamykanie próby: %s", err)
        try:
            if store is not None:
                await store.async_remove()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS falowniki: sprzątanie próby: %s", err)

    async def _probe_other(self, pv_eid: str) -> dict[str, Any]:
        """Falownik z innej integracji Home Assistanta: odczyty z jego encji."""
        from .discover import async_fleet_discover
        res = await async_fleet_discover(self.hass, self.rt.fleet_cfg()[0])
        inv = next((i for i in res["inverters"] if i["pv_eid"] == pv_eid), None)
        if inv is None:
            raise HomeAssistantError("Nie widzę już tego falownika w Home Assistant")
        bat = next((b for b in res["batteries"] if b["power_eid"] == inv["batt_eid"]), None)
        return self._result(self._values(inv, bat), inv["name"], options=None, entity=inv, battery=bat)

    def _values(self, inv: dict[str, Any], bat: dict[str, Any] | None) -> dict[str, float | None]:
        g = lambda eid: reading(self.hass, eid)  # noqa: E731
        return {"pv": g(inv["pv_eid"]), "grid": g(inv["grid_eid"]), "load": g(inv["load_eid"]), "batt": g(inv["batt_eid"]), "soc": g((bat or {}).get("soc_eid", "")),
                "today": g(inv["day_eid"]), "temp": g(inv["temp_eid"])}

    @staticmethod
    def _result(v: dict[str, float | None], label: str, **k: Any) -> dict[str, Any]:
        sign = fl.guess_sign(v["pv"], v["grid"], v["load"], v["batt"])
        v = {a: None if b is None else round(b, 2) for a, b in v.items()}
        return {"values": {**v, "charge": None if v["batt"] is None else round(v["batt"] * sign, 2)}, "label": label, "sign": sign, **k}

    # ------------------------------------------------------------------ krok 3–4: dodanie
    def _entry_of(self, iid: str):
        cfg, _m = self.rt.fleet_cfg()
        eid = next((i["entry"] for i in cfg["inverters"] if i["id"] == iid), "") if iid else ""
        return self.hass.config_entries.async_get_entry(eid) if eid else None

    def _name(self, raw: Any, cfg: dict[str, Any], skip: str = "") -> str:
        name = re.sub(r"\s+", " ", str(raw or "")).strip()[:40]
        if not re.search(r"\w", name):
            raise HomeAssistantError("Wpisz nazwę falownika")
        if re.match(r"\s*bms\b", name, re.I):                                   # encje zaczynające się od „bms_” należą do EMS
            raise HomeAssistantError("Nazwa nie może zaczynać się od „BMS”")
        if name.lower() in {i["name"].lower() for i in cfg["inverters"] if i["id"] != skip}:
            raise HomeAssistantError(f"Falownik o nazwie „{name}” już jest. Wybierz inną.")
        return name

    async def add(self, data: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            got = self._probes.get(str(data.get("token") or ""))
            if got is None or time.monotonic() - got["at"] > TOKEN_S:
                raise HomeAssistantError("Sprawdzenie falownika wygasło. Wróć do kroku 1.")
            cfg, _m = self.rt.fleet_cfg()
            if len(cfg["inverters"]) >= fl.MAX_INVERTERS:
                raise HomeAssistantError(f"Można dodać najwyżej {fl.MAX_INVERTERS} falowników")
            name = self._name(data.get("name"), cfg)
            ids = {i["id"] for i in cfg["inverters"]}
            battery, mate = str(data.get("battery") or ""), str(data.get("mate") or "")
            if battery not in fl.BATTERY or (battery == "shared" and mate not in ids):
                raise HomeAssistantError("Wybierz, jaką baterię ma falownik")
            entry = None
            if got["options"] is not None:
                entry = await self._create(name, got["options"])
                reset_foreign()                                                 # encje nowego falownika od razu poza zasięgiem sterowania
                try:
                    inv, bat = await self._ready(entry)
                except BaseException:
                    await self._forget(entry)                                   # bez porzuconego, niedziałającego wpisu
                    raise
            else:
                inv, bat = got["entity"], got.get("battery")
            iid = fl._free(ids, "f")  # noqa: SLF001
            if bat:
                bat = {**bat, "name": f"Bateria — {name}"[:40], "sign": got["sign"], "capacity_kwh": fl._num(data.get("capacity_kwh")) or self._capacity(entry)}  # noqa: SLF001
            cfg["inverters"].append({**{k: "" for k in fl._INV_EIDS}, **inv, "id": iid, "name": name, "label": got["label"], "cluster": "", "role": "single", "sign": got["sign"],  # noqa: SLF001
                                     "entry": entry.entry_id if entry else "", "kwp": _kwp(data.get("kwp")), "meter": ""})
            meter = str(data.get("meter") if data.get("meter") is not None else AUTO)
            if meter == AUTO:                                                   # praca równoległa: jeden licznik na przyłączu
                meter = got["same"] or (mate if battery == "shared" else "")
            if meter:                                                           # wskazujemy zawsze na falownik, który sam mierzy
                meter = next((i["meter"] or i["id"] for i in cfg["inverters"] if i["id"] == meter), "")
            cfg = fl.place(cfg, iid, battery, mate, iid if data.get("lead") == "new" else mate, meter, bat)
            if meter and next(i for i in cfg["inverters"] if i["id"] == iid)["role"] == "master":
                cfg = self._set_meter(cfg, meter, iid)                          # licznik podłącza się do falownika głównego
            self._probes.pop(str(data.get("token")), None)
            self.rt.fleet_set(cfg)
            self.rt.log.add("system", f"Dodano falownik „{name}” (tylko odczyt)", "ok")
            return {"id": iid, "name": name}

    async def _create(self, name: str, options: dict[str, Any]):
        ce = self.hass.config_entries
        if hasattr(ce, "flow"):
            res = await ce.flow.async_init(DOMAIN, context={"source": "import"}, data={"name": name, "options": {**options, "allow_write": False}, "extra": True})
            if res.get("type") != "create_entry" or res.get("result") is None:
                raise HomeAssistantError({"already_configured_device": "Ten falownik jest już dodany", "name_in_use": "Ta nazwa jest już zajęta"}.get(
                    str(res.get("reason")), "Home Assistant nie przyjął falownika"))
            return res["result"]
        from homeassistant.config_entries import ConfigEntry                    # wersja bez Home Assistanta
        entry = ConfigEntry(title=name, data={"kind": "inverter", "extra": True}, options={**options, "allow_write": False})
        await ce.async_add(entry)
        return entry

    async def _ready(self, entry) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """Czeka, aż encje nowego falownika mają wartości, i dobiera je do ról."""
        end = time.monotonic() + READY_S
        while True:
            cur = self.hass.config_entries.async_get_entry(entry.entry_id)
            if cur is None:
                raise HomeAssistantError("Falownik został w międzyczasie usunięty")
            res = fl.discover(self._records(entry_id=entry.entry_id), {}, own=True)
            inv, bat = next(iter(res["inverters"]), None), next(iter(res["batteries"]), None)
            if inv and reading(self.hass, inv["pv_eid"]) is not None:
                return inv, bat
            if time.monotonic() > end:
                recs = self._records(entry_id=entry.entry_id)
                _LOGGER.warning("EMS falowniki: „%s” bez odczytu PV po %d s (wpis: %s, encji: %d, z wartością: %d, encja PV: %s)", entry.title, READY_S,
                                getattr(cur.state, "value", cur.state), len(recs), sum(reading(self.hass, r["eid"]) is not None for r in recs), (inv or {}).get("pv_eid"))
                raise HomeAssistantError("Falownik odpowiedział przy próbie, ale teraz milczy. Spróbuj jeszcze raz za chwilę.")
            await asyncio.sleep(POLL_S)

    def _capacity(self, entry) -> float:
        if entry is None:
            return 0.0
        from .presets import detect_battery_capacity
        try:
            recs = [{"entity_id": r["eid"], "platform": "solarman", "translation_key": None, "name": r["name"], "device_id": "x", "unit": r["unit"]} for r in self._records(entry_id=entry.entry_id)]
            got = detect_battery_capacity(self.hass, recs)
            return round(float(got[0]), 1) if got else 0.0
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS falowniki: pojemność baterii: %s", err)
            return 0.0

    async def _forget(self, entry) -> None:
        try:
            await self.hass.config_entries.async_remove(entry.entry_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS falowniki: nie udało się usunąć wpisu „%s”: %s", entry.title, err)

    # ------------------------------------------------------------------ zmiana i usunięcie
    async def edit(self, data: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            cfg, main = self.rt.fleet_cfg()
            iid = str(data.get("id") or "")
            inv = next((i for i in cfg["inverters"] if i["id"] == iid), None)
            if inv is None:
                raise HomeAssistantError("Nie ma takiego falownika")
            if "name" in data:
                inv["name"] = self._name(data["name"], cfg, iid)
            if "kwp" in data:
                inv["kwp"] = _kwp(data["kwp"])
            if "capacity_kwh" in data:
                bats = [b for b in cfg["batteries"] if b["cluster"] == inv["cluster"]]
                if len(bats) == 1:
                    bats[0]["capacity_kwh"] = min(1000.0, max(0.0, fl._num(str(data["capacity_kwh"] or 0).replace(",", ".")) or 0.0))  # noqa: SLF001
            if "power_kw" in data:
                bats = [b for b in cfg["batteries"] if b["cluster"] == inv["cluster"]]
                for n, b in enumerate(bats):                                    # moc całego zestawu, zapisana przy pierwszej baterii
                    b["power_kw"] = 0.0 if n else _kwp(data["power_kw"])
            if data.get("token"):                                               # nowy adres: tylko po udanej próbie, zapis zostaje, jaki był (wyłączony)
                got, entry = self._probes.get(str(data["token"])), self._entry_of(iid)
                if iid == main:
                    raise HomeAssistantError("Adres falownika, którym steruje EMS, zmienisz w ustawieniach połączenia")
                if got is None or got["options"] is None or entry is None:
                    raise HomeAssistantError("Sprawdzenie falownika wygasło. Spróbuj jeszcze raz.")
                self._probes.pop(str(data["token"]), None)
                self.hass.config_entries.async_update_entry(entry, options=dict(got["options"]))
            if data.get("battery"):
                own = next((b for b in cfg["batteries"] if b["cluster"] == inv["cluster"]), None)
                alone = sum(1 for i in cfg["inverters"] if i["cluster"] == inv["cluster"]) == 1
                bat = None
                if data["battery"] == "own" and not alone:                      # odłącza się od wspólnej baterii: własny odczyt SOC z jego urządzenia
                    entry = self._entry_of(iid)
                    res = fl.discover(self._records(entry_id=entry.entry_id), {}, own=True)["batteries"] if entry else []
                    bat = {**res[0], "name": f"Bateria — {inv['name']}"[:40], "sign": inv["sign"], "capacity_kwh": 0.0} if res else None
                elif own is not None:
                    bat = {k: v for k, v in own.items() if k != "id"}
                try:
                    cfg = fl.place(cfg, iid, str(data["battery"]), str(data.get("mate") or ""), iid if data.get("lead") == "new" else str(data.get("mate") or ""), inv["meter"], bat)
                except ValueError as err:
                    raise HomeAssistantError(str(err)) from err
                inv = next(i for i in cfg["inverters"] if i["id"] == iid)
            if data.get("lead_id"):
                lead = next((i for i in cfg["inverters"] if i["id"] == str(data["lead_id"])), None)
                if lead is not None:
                    fl._roles(cfg, lead["cluster"], lead["id"])  # noqa: SLF001
            if "meter" in data:
                want = str(data["meter"] or "")
                cfg = self._set_meter(cfg, iid, want)
            self.rt.fleet_set(cfg)
            return {"id": iid}

    @staticmethod
    def _set_meter(cfg: dict[str, Any], iid: str, want: str) -> dict[str, Any]:
        inv = next(i for i in cfg["inverters"] if i["id"] == iid)
        owner = next((i["meter"] or i["id"] for i in cfg["inverters"] if i["id"] == want and i["id"] != iid), "")
        if owner == iid:                                                        # zamiana ról: tamten zaczyna mierzyć sam
            for i in cfg["inverters"]:
                if i["meter"] == iid and i["id"] != want:
                    i["meter"] = want
            next(i for i in cfg["inverters"] if i["id"] == want)["meter"] = ""
            owner = want
        elif owner:
            for i in cfg["inverters"]:
                if i["meter"] == iid:
                    i["meter"] = owner if i["id"] != owner else ""
        inv["meter"] = owner
        return fl.sanitize(cfg)

    async def remove(self, iid: str) -> dict[str, Any]:
        """Usuwa dodatkowy falownik z EMS (i jego wpis, jeśli dodał go EMS). W samym falowniku nic się nie zmienia."""
        async with self._lock:
            cfg, main = self.rt.fleet_cfg()
            inv = next((i for i in cfg["inverters"] if i["id"] == iid), None)
            if inv is None:
                raise HomeAssistantError("Nie ma takiego falownika")
            if iid == main:
                raise HomeAssistantError("Tym falownikiem steruje EMS, więc nie można go usunąć z listy")
            entry = self._entry_of(iid)
            self.rt.fleet_set(fl.drop(cfg, iid))
            if entry is not None and is_inverter_entry(entry):
                await self._forget(entry)
            self.rt.log.add("system", f"Usunięto falownik „{inv['name']}” z EMS", "ok")
            return {"ok": True}

    def connection(self, inv: dict[str, Any]) -> dict[str, Any]:
        """Skąd są dane falownika: połączenie EMS (adres, stan) albo inna integracja."""
        entry = self.hass.config_entries.async_get_entry(inv["entry"]) if inv.get("entry") else None
        if entry is None:
            return {"kind": "other"}
        o = entry.options or {}
        return {"kind": "cable" if str(o.get("host") or "").startswith("/") else "net", "host": str(o.get("host") or ""),
                "state": str(getattr(entry.state, "value", entry.state)), "write": bool(o.get("allow_write"))}


def _int(v: Any, lo: int, hi: int) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    if not lo <= n <= hi:
        raise HomeAssistantError("Sprawdź port i numer urządzenia")
    return n


def _kwp(v: Any) -> float:
    n = fl._num(str(v if v is not None else "").replace(",", "."))  # noqa: SLF001
    return round(min(1000.0, max(0.0, n)), 2) if n is not None else 0.0
