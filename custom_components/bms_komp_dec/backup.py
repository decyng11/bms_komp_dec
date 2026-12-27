"""Kopia całego systemu EMS do jednego pliku, z wyborem zawartości, i przywracanie wybranych części.

Plik to spakowany JSON z sumą kontrolną. Historia pochodzi z plików zapisu EMS (nie z bazy Home Assistanta). Hasła są osobną częścią i bez
zaznaczenia nie trafiają do pliku. Przywracanie: najpierw podgląd, potem tylko zaznaczone części; ustawienia falownika przechodzą przez te
same ograniczenia co przycisk „Przywróć” (invwatch.py), a dodany falownik ma zawsze wyłączony zapis."""
from __future__ import annotations

import base64
import binascii
import gzip
import hashlib
import json
import logging
import zlib
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DOMAIN, TIMES, VERSION
from .direct import is_inverter_entry
from .helpers import STORES, entry_settings, find_eid, state_str

_LOGGER = logging.getLogger(__name__)

FORMAT = "ems-komp-dec-kopia"
SCHEMA = 1
MAX_PACKED = 3_000_000            # websocket Home Assistanta przyjmuje do 4 MB, a base64 dokłada 1/3
MAX_JSON = 60_000_000
SECRET_STORES = ("bms_komp_dec_pge", "bms_komp_dec_osd")
SECRET_WORDS = ("password", "passwd", "haslo", "token", "api_key", "secret", "pstryk_key")

# część: (nazwa, opis, domyślnie zaznaczona, pliki zapisu, klucze stanu)
PARTS: dict[str, tuple] = {
    "settings": ("Ustawienia EMS", "Przełączniki, progi, godziny, profile, reguły tygodniowe, powiadomienia.", True, (),
                 ("energybill_cfg", "fleet", "warranty", "voice", "outage_watch", "profile_plan")),
    "config": ("Konfiguracja integracji", "Przypisane encje, taryfa, bateria, sposób połączenia z falownikiem.", True, (), ()),
    "energy": ("Historia energii i pieniędzy", "Zyski, rachunki, statystyki baterii, sprzedaż dzień po dniu.", True,
               ("bms_komp_dec_ledger", "bms_komp_dec_battery_stats", "bms_komp_dec_billhours", "bms_komp_dec_pgenet"),
               ("deeds", "arb_proof", "sale_plan", "sale_actual", "hold_stats", "week_results", "invoices", "pstryk_months", "day_reviews")),
    "learning": ("Nauka i prognozy", "Zużycie domu, produkcja godzina po godzinie, mapa cieni, ceny taryfy.", True,
                 ("bms_komp_dec_load_history", "bms_komp_dec_insights", "bms_komp_dec_solar", "bms_komp_dec_g12w_prices"),
                 ("charge_learn", "daylearn", "accuracy", "accuracy_fc", "plan_snaps", "pvwatch", "gridwatch", "vtwatch", "hp_days",
                  "normal_charge_current", "battery_sign_votes")),
    "devices": ("Urządzenia", "Lista urządzeń, ich zużycie i cykle, baterie BMS, dane z Diagnostyki.", True, ("bms_komp_dec_devices", "bms_komp_dec_diag", "bms_komp_dec_batteries"), ()),
    "journal": ("Dzienniki", "Decyzje EMS, zmiany ustawień, zaniki prądu, powiadomienia, czarna skrzynka.", True,
                ("bms_komp_dec_decision_log", "bms_komp_dec_blackbox"),
                ("settings_log", "settings_log_seq", "outage_log", "inbox", "inbox_seq", "gc_report", "fleet_log")),
    "inverter": ("Ustawienia falownika", "Programy Time of Use, tryb pracy, prądy i progi SOC. Bez zabezpieczeń sieci i napięć baterii.", True, (), ()),
    "secrets": ("Hasła i klucze", "Logowanie do PGE i operatora, klucze cen. Zapisane otwartym tekstem: pilnuj takiego pliku.", False, SECRET_STORES, ()),
}
STATE_STORE = "bms_komp_dec_runtime"


def is_secret(key: str) -> bool:
    k = key.lower()
    return any(w in k for w in SECRET_WORDS)


def _digest(parts: dict) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def pack(parts: dict[str, Any], made: str) -> bytes:
    raw = json.dumps({"format": FORMAT, "schema": SCHEMA, "version": VERSION, "made_at": made, "parts": parts, "sha256": _digest(parts)},
                     ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(raw, 9)


def unpack(blob: bytes) -> dict[str, Any]:
    """Sprawdza i rozpakowuje plik; ValueError z polskim opisem."""
    if len(blob) > MAX_PACKED:
        raise ValueError("Plik jest za duży na kopię EMS")
    try:
        d = zlib.decompressobj(31)
        raw = d.decompress(blob, MAX_JSON)
        if d.unconsumed_tail or not d.eof:
            raise ValueError("Plik jest niepełny albo za duży")
        data = json.loads(raw)
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise ValueError("To nie jest kopia EMS albo plik jest uszkodzony") from err
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("parts"), dict):
        raise ValueError("To nie jest kopia EMS komp-dec")
    if data.get("schema") != SCHEMA:
        raise ValueError("Kopia pochodzi z nowszej wersji EMS. Najpierw zaktualizuj integrację.")
    if data.get("sha256") != _digest(data["parts"]):
        raise ValueError("Suma kontrolna się nie zgadza: plik jest uszkodzony albo zmieniony")
    return data


class Backup:
    def __init__(self, rt) -> None:
        self.rt = rt

    # ------------------------------------------------------------------ tworzenie
    def _entries(self) -> tuple[Any, list]:
        entries = list(self.rt.hass.config_entries.async_entries(DOMAIN))
        return next((e for e in entries if not is_inverter_entry(e)), None), [e for e in entries if is_inverter_entry(e)]

    def _times(self) -> dict[str, str]:
        out = {}
        for key, _name in TIMES:
            v = state_str(self.rt.hass, find_eid(self.rt.hass, "time", key))
            if v and len(v) >= 5 and v[2] == ":":
                out[key] = v[:5]
        return out

    async def _stores(self, keys: tuple[str, ...]) -> dict[str, Any]:
        out = {}
        for key in keys:
            store = STORES.get(key)
            if store is None:
                continue
            data = await store.async_current()
            if data is not None:
                if key == "bms_komp_dec_batteries" and isinstance(data, dict):      # PIN do Bluetooth nie trafia do kopii
                    data = {**data, "list": [{k: v for k, v in b.items() if k != "pin"} for b in data.get("list") or [] if isinstance(b, dict)]}
                out[key] = {"v": store.version, "data": data}
        return out

    async def _part(self, name: str) -> Any:
        rt = self.rt
        stores, keys = PARTS[name][3], PARTS[name][4]
        planner, inverters = self._entries()
        if name == "inverter":
            return rt.inv_watch.snapshot()
        if name == "config":
            cfg = entry_settings(planner) if planner is not None else {}
            return {"planner": {k: v for k, v in cfg.items() if not is_secret(k)},
                    "inverters": [{"name": e.title, "options": dict(e.options or {}), **({"extra": True} if (e.data or {}).get("extra") else {})} for e in inverters]}
        if name == "secrets":
            from homeassistant.helpers.storage import Store
            cfg = entry_settings(planner) if planner is not None else {}
            saved = {k: await Store(rt.hass, 1, k, private=True).async_load() for k in stores}
            return {"stores": {k: v for k, v in saved.items() if v}, "config": {k: v for k, v in cfg.items() if is_secret(k) and v}}
        out: dict[str, Any] = {"state": {k: rt.state[k] for k in keys if rt.state.get(k) not in (None, {}, [])}}
        if stores:
            out["stores"] = await self._stores(stores)
        if name == "settings":
            out["file"] = rt.settings_export()
            out["times"] = self._times()
        return out

    def parts_view(self) -> list[dict[str, Any]]:
        return [{"key": k, "name": p[0], "desc": p[1], "on": p[2]} for k, p in PARTS.items()]

    async def make(self, wanted: list[str], quiet: bool = False) -> dict[str, Any]:
        names = [k for k in PARTS if k in wanted]
        if not names:
            raise ValueError("Zaznacz przynajmniej jedną część kopii")
        now = dt_util.now()
        parts = {n: await self._part(n) for n in names}
        parts = json.loads(json.dumps(parts, default=str))             # odcina żywe obiekty: dalej pracuje wątek roboczy
        blob = await self.rt.hass.async_add_executor_job(pack, parts, now.isoformat(timespec="seconds"))
        if len(blob) > MAX_PACKED:
            raise ValueError("Kopia jest za duża dla przeglądarki. Odznacz część „Nauka i prognozy” albo „Dzienniki”.")
        if not quiet:                                                  # codzienna kopia do chmury nie zaśmieca dziennika
            self.rt.state["backup_last"] = now.isoformat(timespec="seconds")
            self.rt._save_state()  # noqa: SLF001
            self.rt.log.add("system", f"Utworzono kopię systemu ({len(blob) // 1024 + 1} kB): " + ", ".join(PARTS[n][0] for n in names), "ok")
        return {"name": f"ems-kopia-{now:%Y-%m-%d-%H%M}.ems", "size": len(blob), "data": base64.b64encode(blob).decode()}

    # ------------------------------------------------------------------ przywracanie
    async def _read(self, data: Any) -> dict[str, Any]:
        try:
            blob = base64.b64decode(str(data or ""), validate=True)
        except (binascii.Error, ValueError) as err:
            raise ValueError("Plik nie dotarł w całości. Wybierz go jeszcze raz.") from err
        return await self.rt.hass.async_add_executor_job(unpack, blob)

    @staticmethod
    def _days(part: dict) -> int:
        n = 0
        for item in ((part or {}).get("stores") or {}).values():
            d = item.get("data") if isinstance(item, dict) else None
            days = d.get("days") if isinstance(d, dict) else None
            n = max(n, len(days) if isinstance(days, (dict, list)) else 0)
        return n

    async def check(self, data: Any) -> dict[str, Any]:
        """Co jest w pliku i co by się zmieniło. Niczego nie zapisuje."""
        doc = await self._read(data)
        out = []
        for name in PARTS:
            part = doc["parts"].get(name)
            if part is None:
                continue
            info = ""
            if name == "settings":
                try:
                    pl = await self.rt.settings_import((part or {}).get("file"), False)
                    now = self._times()
                    n = len(pl["changes"]) + sum(1 for k, v in (part.get("times") or {}).items() if now.get(k) != v)
                    info = f"zmian: {n}" if n else "takie same jak teraz"
                except ValueError as err:
                    info = str(err)
            elif name in ("energy", "learning"):
                info = f"dni w pliku: {self._days(part)}; zastąpi obecną historię"
            elif name in ("devices", "journal"):
                info = "zastąpi obecne dane"
            elif name == "inverter":
                diff = self._inverter_diff(part)
                info = f"zmian: {len(diff)}" if diff else "takie same jak teraz"
            elif name == "config":
                planner, inverters = self._entries()
                have = {str((e.options or {}).get("host", "")) for e in inverters}
                new = [i for i in part.get("inverters") or [] if isinstance(i, dict) and str((i.get("options") or {}).get("host", "")) not in have]
                info = f"falowniki do dodania: {len(new)}" if new else "zastąpi przypisane encje i taryfę"
            elif name == "secrets":
                info = "zastąpi zapisane logowania"
            out.append({"key": name, "name": PARTS[name][0], "info": info, "on": name in ("settings", "energy", "learning", "devices", "journal")})
        return {"version": doc.get("version"), "made_at": doc.get("made_at"), "parts": out,
                "inverter": [{"name": self.rt.inv_watch.name(e), "now": a, "to": b} for e, a, b in self._inverter_diff(doc["parts"].get("inverter"))][:40]}

    def _inverter_diff(self, part: Any) -> list[tuple[str, Any, Any]]:
        now = self.rt.inv_watch.snapshot()
        return [(e, now[e], v) for e, v in (part or {}).items() if e in now and now[e] != v and self.rt.inv_watch.why_not(e, v) is None] if isinstance(part, dict) else []

    async def restore(self, data: Any, wanted: list[str]) -> dict[str, Any]:
        doc = await self._read(data)
        names = [n for n in PARTS if n in wanted and n in doc["parts"]]
        if not names:
            raise ValueError("Zaznacz przynajmniej jedną część do przywrócenia")
        rt, done, notes = self.rt, [], []
        frozen, stores = [], {}
        if "inverter" in names:                                    # pierwsze: gdy falownik odmówi, reszta i tak się wykona
            try:
                res = await rt.inv_watch.apply({e: v for e, _a, v in self._inverter_diff(doc["parts"]["inverter"])}, "Ustawienia falownika z kopii")
                done.append(f"ustawienia falownika ({len(res['done'])})")
                notes += [f"falownik nie przyjął: {x}" for x in res["failed"]]
            except ValueError as err:
                notes.append(str(err))
        if "settings" in names:
            part = doc["parts"]["settings"] or {}
            try:
                res = await rt.settings_import(part.get("file"), True)
                notes += [f"nie ustawiono: {k}" for k in res["failed"]]
                from .automation import apply_times
                now = self._times()
                times = {k: v for k, v in (part.get("times") or {}).items() if k in now and now[k] != v}
                _n, bad = await apply_times(rt.hass, times)
                notes += bad
                done.append("ustawienia EMS")
            except ValueError as err:
                notes.append(f"ustawienia: {err}")
        state = {}
        for n in names:
            part = doc["parts"][n]
            if not isinstance(part, dict):
                continue
            allowed = PARTS[n][4]
            state.update({k: v for k, v in (part.get("state") or {}).items() if k in allowed})
            if n in ("inverter", "config", "secrets"):
                continue
            for key, item in (part.get("stores") or {}).items():
                store = STORES.get(key)
                if key not in PARTS[n][3] or store is None or not isinstance(item, dict):
                    continue
                if item.get("v") != store.version:
                    notes.append(f"{PARTS[n][0]}: inny układ danych ({key}), pominięto")
                    continue
                stores[key] = item.get("data")
            if n != "settings":
                done.append(PARTS[n][0].lower())
        # od tej chwili stare obiekty nie mogą już nic dopisać, a nowe wczytają dane z plików po przeładowaniu
        for key, payload in stores.items():
            await STORES[key].async_replace(payload)
            frozen.append(key)
        if state:
            rt.state.update(state)
        rt.log.add("system", "Przywrócono z kopii: " + (", ".join(done) or "nic"), "warn" if notes else "ok")
        planner, inverters = self._entries()
        config = await self._restore_config(doc["parts"].get("config") if "config" in names else None,
                                            doc["parts"].get("secrets") if "secrets" in names else None, planner, inverters, done, notes)
        reload_ = planner is not None and (bool(stores) or bool(state) or config is not None or "secrets" in names)
        if reload_:
            await STORES[STATE_STORE].async_replace(dict(rt.state))
        else:
            rt._save_state()  # noqa: SLF001
        return {"done": done, "notes": notes, "reload": reload_, "entry": getattr(planner, "entry_id", None) if reload_ else None, "options": config}

    async def _restore_config(self, part: Any, secrets: Any, planner, inverters, done: list[str], notes: list[str]) -> dict | None:
        """Nowe opcje planera (albo None) i dodanie brakujących falowników. Zapis do falownika zostaje wyłączony."""
        hass, cfg = self.rt.hass, None
        base = entry_settings(planner) if planner is not None else {}
        if isinstance(part, dict):
            have = {str((e.options or {}).get("host", "")) for e in inverters}
            titles = {e.title for e in inverters}
            for inv in part.get("inverters") or []:
                opts = inv.get("options") if isinstance(inv, dict) else None
                if not isinstance(opts, dict) or not opts.get("host") or str(opts["host"]) in have or inv.get("name") in titles:
                    continue
                try:
                    res = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "import"},
                                                                    data={"name": inv.get("name"), "options": {**opts, "allow_write": False}, "extra": bool(inv.get("extra"))})
                    ok = res.get("type") == "create_entry"
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("EMS kopia: dodanie falownika: %s", err)
                    ok = False
                (done if ok else notes).append(f"falownik „{inv.get('name')}” " + ("(zapis wyłączony)" if ok else "trzeba dodać ręcznie"))
            new = part.get("planner")
            if isinstance(new, dict) and new and planner is not None:
                cfg = {**{k: v for k, v in new.items() if not is_secret(k)}, **{k: v for k, v in base.items() if is_secret(k)}}
                gone = [v for k, v in cfg.items() if isinstance(v, str) and v.count(".") == 1 and v.split(".")[0] in ("sensor", "number", "select", "switch") and hass.states.get(v) is None]
                if gone:
                    notes.append(f"encje z kopii, których tu nie ma: {len(gone)} (np. {gone[0]}); sprawdź je w konfiguracji integracji")
                done.append("konfiguracja integracji")
        if isinstance(secrets, dict):
            from homeassistant.helpers.storage import Store
            for key, val in (secrets.get("stores") or {}).items():
                if key in SECRET_STORES and isinstance(val, dict):
                    await Store(hass, 1, key, private=True).async_save(val)
            extra = {k: v for k, v in (secrets.get("config") or {}).items() if is_secret(k)}
            if extra:
                cfg = {**(cfg if cfg is not None else base), **extra}
            done.append("hasła i klucze")
        return cfg

    async def finish(self, res: dict[str, Any]) -> None:
        """Przeładowanie integracji po przywróceniu (osobno, żeby panel zdążył dostać odpowiedź)."""
        hass = self.rt.hass
        entry = hass.config_entries.async_get_entry(res["entry"]) if res.get("entry") else None
        if entry is None:
            return
        try:
            if res.get("options") is not None and res["options"] != entry_settings(entry):
                hass.config_entries.async_update_entry(entry, options=res["options"])       # zmiana opcji sama przeładowuje wpis
            else:
                await hass.config_entries.async_reload(entry.entry_id)
        except HomeAssistantError as err:
            _LOGGER.error("EMS kopia: przeładowanie: %s", err)
