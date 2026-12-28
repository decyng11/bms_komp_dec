"""Ustawienia falownika pod obserwacją: kto je zmienił poza Home Assistantem, nowe oprogramowanie falownika i przywracanie wartości.

Każde wywołanie usługi HA (EMS, panel, automatyzacja, użytkownik) na encji falownika oznacza „nasz” zapis. Gdy wartość zmienia się bez
takiego wywołania i utrzyma się 3 minuty, zmienił ją ktoś poza HA: ekran falownika, aplikacja producenta, serwis albo drugi sterownik.
EMS wtedy tylko powiadamia i pyta; sam niczego nie zapisuje.

Przywracać można wyłącznie zwykłe ustawienia pracy (programy Time of Use, prądy, SOC, tryb pracy). Napięcia baterii, zabezpieczenia sieci,
typ BMS i włącznik falownika pokazujemy, ale ich nie ruszamy. Nie przywracamy też stanów, które uruchamiają sprzedaż albo ładowanie z sieci
poza planem (np. „Selling First”), ani prądu ładowania 0 A."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from . import inverter_ctl as ictl
from .const import CONF_SOC

_LOGGER = logging.getLogger(__name__)

EVENT_CALL_SERVICE = "call_service"
DOMAINS = ("number", "select", "switch", "time")
BAD = ("unknown", "unavailable", "none", "")
OWN_S = 600.0              # tyle po zapisie z HA zmianę tej encji uznajemy za własną (odczyt z falownika bywa co 5 min)
SETTLE_S = 180.0           # zmiana musi się utrzymać, żeby nie zgłaszać pojedynczego błędnego odczytu
KEEP_DAYS = 7.0            # bez decyzji po tylu dniach nowa wartość staje się obowiązującą
HIST_MAX = 60
FW_SETTLE_S = 600.0

# ustawienia, które wolno przywrócić jednym przyciskiem (końcówka nazwy encji)
SAFE = re.compile(
    r"(?:^|_)(?:program_[1-6]_(?:time|power|soc|charging)|work_mode|energy_pattern|time_of_use|export_surplus(?:_power)?|zero_export_power"
    r"|(?:battery_)?max_(?:dis)?charging_current|battery_grid_charging(?:_current|_start)?|battery_(?:shutdown|restart|low)_soc"
    r"|grid_peak_shaving|grid_max_(?:export|import)_power)$")
FIRMWARE = re.compile(r"(?:^|_)(?:(?:control|communication)_board_firmware_version|mcu(?:_board)?_version|protocol_version|firmware_version)$")
# pomiary, które starsze profile falownika wystawiają jako pole do edycji: zmieniają się same, więc to nie jest czyjaś ingerencja
MEASURED = re.compile(r"(?:^|_)power_factor$")
# polskie nazwy ustawień dla falownika podłączonego bezpośrednio (profil nadaje angielskie); własna nazwa użytkownika ma pierwszeństwo
NAMES = {
    "work_mode": "Tryb pracy", "energy_pattern": "Pierwszeństwo energii", "time_of_use": "Harmonogram Time of Use",
    "export_surplus": "Sprzedaż nadwyżki", "export_surplus_power": "Moc sprzedaży nadwyżki", "zero_export_power": "Moc przy zerowym eksporcie",
    "battery_max_charging_current": "Maks. prąd ładowania baterii", "battery_max_discharging_current": "Maks. prąd rozładowania baterii",
    "max_charging_current": "Maks. prąd ładowania baterii", "max_discharging_current": "Maks. prąd rozładowania baterii",
    "battery_grid_charging": "Ładowanie baterii z sieci", "battery_grid_charging_current": "Prąd ładowania baterii z sieci",
    "battery_grid_charging_start": "Start ładowania z sieci (SOC)", "battery_shutdown_soc": "SOC wyłączenia baterii",
    "battery_restart_soc": "SOC ponownego startu baterii", "battery_low_soc": "Niski SOC baterii", "grid_peak_shaving": "Ograniczanie poboru z sieci",
    "grid_max_export_power": "Maks. moc oddawana do sieci", "grid_max_import_power": "Maks. moc pobierana z sieci",
}
_PROGRAM = {"time": "Godzina programu", "power": "Moc programu", "soc": "SOC programu", "charging": "Ładowanie w programie"}
_BATTERY_PACK = re.compile(r"battery_\d+_")


def norm(value: Any) -> str | None:
    """Wartość do porównań: 5 = 5.0, 06:00:00 = 06:00; None = brak odczytu."""
    s = str(value if value is not None else "").strip()
    if s.lower() in BAD:
        return None
    if re.fullmatch(r"\d\d:\d\d:\d\d", s):
        return s[:5]
    try:
        return f"{float(s):g}"
    except ValueError:
        return s


class InverterWatch:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._own: dict[str, float] = {}
        self._eids: tuple[float, list[str], list[str]] | None = None
        self._started: float | None = None

    # ------------------------------------------------------------------ encje
    def _anchor(self) -> str | None:
        for eid in (self.rt.eid("work_mode"), self.rt.cfg.get(CONF_SOC)):
            if eid and self.rt.hass.states.get(eid) is not None:
                return eid
        return None

    def entities(self) -> tuple[list[str], list[str]]:
        """(ustawienia, wersje oprogramowania) falownika, którym steruje EMS. Lista odświeżana co 10 minut."""
        now = dt_util.now().timestamp()
        if self._eids and now - self._eids[0] < 600:
            return self._eids[1], self._eids[2]
        hass, settings, fw = self.rt.hass, [], []
        anchor = self._anchor()
        if anchor:
            ids: set[str] = set()
            try:
                from homeassistant.helpers import entity_registry as er
                reg = er.async_get(hass)
                base = reg.async_get(anchor)
                if base is not None and getattr(base, "config_entry_id", None):
                    ids = {e.entity_id for e in reg.entities.values() if getattr(e, "config_entry_id", None) == base.config_entry_id}
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: rejestr encji falownika: %s", err)
            if not ids:
                pre = ictl.prefix_of(self.rt.eid("work_mode"))
                ids = {e for e in hass.states.async_entity_ids() if e.split(".", 1)[1].startswith(pre + "_")}
            for eid in sorted(ids):
                dom, obj = eid.split(".", 1)
                if dom in DOMAINS and not obj.startswith("bms_") and not MEASURED.search(obj):
                    settings.append(eid)
                elif dom == "sensor" and FIRMWARE.search(obj) and not _BATTERY_PACK.search(obj):
                    fw.append(eid)
        self._eids = (now, settings, fw)
        return settings, fw

    def _st(self) -> dict[str, Any]:
        st = self.rt.state.get("inv_watch")
        if not isinstance(st, dict):
            st = self.rt.state["inv_watch"] = {}
        for k, t in (("vals", dict), ("open", dict), ("fw", dict), ("hist", list)):
            if not isinstance(st.get(k), t):
                st[k] = t()
        return st

    def name(self, eid: str) -> str:
        st = self.rt.hass.states.get(eid)
        full = str((getattr(st, "attributes", None) or {}).get("friendly_name") or eid.split(".", 1)[1].replace("_", " "))
        obj = eid.split(".", 1)[1]
        for key in sorted(NAMES, key=len, reverse=True):
            if (obj == key or obj.endswith("_" + key)) and full.lower().replace(" ", "_").endswith(key):
                return NAMES[key]
        if (m := re.search(r"(?:^|_)program_([1-6])_(time|power|soc|charging)$", obj)) and re.search(r"program \d \w+$", full, re.I):
            return f"{_PROGRAM[m[2]]} {m[1]}"
        return re.sub(r"^(Inverter|Falownik)\s+", "", full)

    def why_not(self, eid: str, value: Any) -> str | None:
        """Powód, dla którego EMS nie przywróci tej wartości; None = można."""
        obj, v = eid.split(".", 1)[1], norm(value)
        if v is None:
            return "poprzednia wartość nieznana"
        if not SAFE.search(obj):
            return "zabezpieczenia i parametry baterii ustawia się na falowniku"
        hass = self.rt.hass
        if eid == self.rt.eid("work_mode") and ictl.matches_option(hass, eid, v, "export"):
            return "sprzedaż włącza tylko plan EMS"
        if eid == self.rt.eid("tou_select") and ictl.matches_option(hass, eid, v, "tou_off"):
            return "ładowanie z sieci włącza tylko plan EMS"
        if eid == self.rt.eid("charge_current") and v == "0":
            return "prąd 0 A zablokowałby ładowanie baterii"
        return None

    # ------------------------------------------------------------------ śledzenie
    def start(self) -> Callable[[], None]:
        @callback
        def _on(event) -> None:
            data = event.data or {}
            if data.get("domain") not in DOMAINS:
                return
            ids = (data.get("service_data") or {}).get("entity_id") or []
            now = dt_util.now().timestamp()
            for eid in [ids] if isinstance(ids, str) else ids:
                self._own[str(eid)] = now

        return self.rt.hass.bus.async_listen(EVENT_CALL_SERVICE, _on)

    def _log(self, st: dict, ts: float, eid: str, a: Any, b: Any, what: str) -> None:
        st["hist"].append({"ts": round(ts), "eid": eid, "name": self.name(eid), "from": a, "to": b, "what": what})
        del st["hist"][:-HIST_MAX]

    async def tick(self, now: datetime) -> None:
        ts, st = now.timestamp(), self._st()
        settings, fw_eids = self.entities()
        if not settings and not fw_eids:
            return
        fresh = self._started is None
        if fresh:
            self._started = ts
        roles = {self.rt.eid(r) for r in ictl.ROLE_CONF}
        changed = False
        for eid in settings:
            state = self.rt.hass.states.get(eid)
            cur = norm(state.state if state is not None else None)
            if cur is None:
                continue
            base, rec = st["vals"].get(eid), st["open"].get(eid)
            own = ts - self._own.get(eid, 0.0) <= OWN_S
            asked = rec is not None and rec.get("to") == cur        # pytanie czeka, a wartość ta sama: nieudany zapis ani restart go nie kasują
            if base is None or ((own or (fresh and eid in roles)) and not asked):   # encje sterowane przez EMS: po restarcie nie wiadomo, czy to nie jego zapis
                if base != cur or rec:
                    st["vals"][eid] = cur
                    st["open"].pop(eid, None)
                    changed = True
            elif cur == base:
                if rec:                                             # wróciło samo (albo ktoś przywrócił na falowniku)
                    st["open"].pop(eid, None)
                    changed = True
            elif rec is None or rec.get("to") != cur:
                st["open"][eid] = {"from": base, "to": cur, "ts": ts}
                changed = True
            elif ts - float(rec.get("ts") or ts) > KEEP_DAYS * 86400:
                st["vals"][eid] = cur
                st["open"].pop(eid, None)
                changed = True
        for eid in [e for e in st["open"] if e not in settings]:
            st["open"].pop(eid, None)
            changed = True
        new_fw = self._firmware(st, fw_eids, ts)
        ready = [e for e, r in st["open"].items() if ts - float(r["ts"]) >= SETTLE_S]
        news = [e for e in ready if not st["open"][e].get("told")]
        calm = all(ts - float(r["ts"]) >= SETTLE_S for r in st["open"].values())     # ktoś jeszcze zmienia: jedna wiadomość na koniec
        if new_fw or (news and calm):
            for e in news:
                r = st["open"][e]
                r["told"] = True
                self._log(st, float(r["ts"]), e, r["from"], r["to"], "zmiana poza EMS")
            await self._tell(st, ready, new_fw)
            changed = True
        if changed:
            self.rt._save_state()  # noqa: SLF001

    def _firmware(self, st: dict, eids: list[str], ts: float) -> list[tuple[str, str, str]]:
        out = []
        for eid in eids:
            state = self.rt.hass.states.get(eid)
            cur = norm(state.state if state is not None else None)
            if cur is None or cur in ("0", "0.0.0"):
                continue
            rec = st["fw"].get(eid)
            if not isinstance(rec, dict) or rec.get("v") is None:
                st["fw"][eid] = {"v": cur}
            elif rec["v"] == cur:
                rec.pop("new", None)
                rec.pop("ts", None)
            elif rec.get("new") != cur:
                rec.update({"new": cur, "ts": ts})
            elif ts - float(rec.get("ts") or ts) >= FW_SETTLE_S:
                out.append((self.name(eid), rec["v"], cur))
                self._log(st, ts, eid, rec["v"], cur, "nowe oprogramowanie")
                st["fw"][eid] = {"v": cur}
        return out

    def _control_check(self) -> str:
        """Czy encje, którymi steruje EMS, nadal istnieją i mają potrzebne opcje (sam odczyt)."""
        hass, bad = self.rt.hass, []
        for role, kinds in (("work_mode", ("zero", "export")), ("tou_select", ("tou_on", "tou_off")), ("charge_current", ()), ("export_surplus", ())):
            eid = self.rt.eid(role)
            state = hass.states.get(eid)
            if state is None or norm(state.state) is None or any(ictl.pick_option(hass, eid, k) is None for k in kinds):
                bad.append(self.name(eid) if state is not None else eid)
        return ("Uwaga, sterowanie może nie działać: " + ", ".join(bad) + "." if bad
                else "Ustawienia, którymi steruje EMS, są czytelne. Zapis sprawdzisz w Diagnostyce: „Test sterowania”.")

    @staticmethod
    def _line(name: str, a: Any, b: Any) -> str:
        return f"• {name}: {a} → {b}"

    async def _tell(self, st: dict, ready: list[str], new_fw: list[tuple[str, str, str]]) -> None:
        lines = [self._line(self.name(e), st["open"][e]["from"], st["open"][e]["to"]) for e in ready]
        shown = lines[:12] + ([f"… i {len(lines) - 12} innych"] if len(lines) > 12 else [])
        can = [e for e in ready if self.why_not(e, st["open"][e]["from"]) is None]
        parts = []
        if new_fw:
            parts += ["Wersja oprogramowania falownika się zmieniła:"] + [self._line(*f) for f in new_fw] + [self._control_check()]
        if shown:
            parts += ["Zmienione ustawienia (nie przez EMS):"] + shown
            if can:
                n = len(ready) - len(can)
                parts.append("Przywrócić poprzednie wartości? Wybierz w panelu EMS albo przyciskiem w tym powiadomieniu." + (f" Pozycji, których EMS nie przywróci sam: {n}." if n else ""))
            else:
                parts.append("Tych ustawień EMS sam nie przywraca. Sprawdź je na falowniku.")
        await self.rt.monitor.notifier.send(
            "inverter_firmware" if new_fw else "inverter_changed",
            "🔧 EMS: nowe oprogramowanie falownika" if new_fw else "🔧 EMS: ktoś zmienił ustawienia falownika",
            "\n".join(parts), level="warn", key="inverter_changed",
            ask={"act": "inverter", "yes": "Przywróć", "no": "Zostaw"} if can else None)

    # ------------------------------------------------------------------ decyzja użytkownika
    def pending(self) -> list[dict[str, Any]]:
        out = []
        for eid, r in self._st()["open"].items():
            if r.get("told"):
                out.append({"eid": eid, "name": self.name(eid), "from": r["from"], "to": r["to"], "ts": round(float(r["ts"])),
                            "why_not": self.why_not(eid, r["from"])})
        return sorted(out, key=lambda x: (x["why_not"] is not None, x["name"]))

    def banner(self) -> dict[str, Any] | None:
        """Skrót dla banera panelu (atrybut sensora)."""
        p = self.pending()
        if not p:
            return None
        return {"n": len(p), "can": sum(1 for x in p if not x["why_not"]), "items": [{k: x[k] for k in ("name", "from", "to")} for x in p[:4]]}

    def view(self) -> dict[str, Any]:
        st = self._st()
        settings, fw = self.entities()
        return {"pending": self.pending(), "history": list(reversed(st["hist"])), "watched": len(settings),
                "firmware": [{"name": self.name(e), "version": (st["fw"].get(e) or {}).get("v")} for e in fw if st["fw"].get(e)]}

    async def write(self, eid: str, value: Any) -> None:
        dom, hass = eid.split(".", 1)[0], self.rt.hass
        if dom == "switch":
            await hass.services.async_call("switch", "turn_on" if str(value) == "on" else "turn_off", {"entity_id": eid}, blocking=True)
            return
        if dom == "number":
            value = ictl.clamp_to_entity(hass, eid, float(value))
        elif dom == "time":
            value = str(value) if len(str(value)) == 8 else f"{value}:00"
        self._own[eid] = dt_util.now().timestamp()       # także tam, gdzie HA nie zgłasza wywołań usług
        await self.rt._call(dom, eid, value)  # noqa: SLF001

    async def apply(self, values: dict[str, Any], why: str) -> dict[str, Any]:
        """Zapisuje wartości (tylko dozwolone i różniące się od obecnych). Zwraca {done, failed, skipped} z nazwami."""
        out: dict[str, list[str]] = {"done": [], "failed": [], "skipped": []}
        if self.rt.brand_test_mode():
            raise ValueError("Włączony jest tryb próbny marki: EMS nic nie zapisuje do falownika")
        known = set(self.entities()[0])
        for eid, val in values.items():
            state = self.rt.hass.states.get(eid)
            reason = self.why_not(eid, val) if eid in known else "nie ma takiego ustawienia"
            if state is None or norm(state.state) is None:
                reason = reason or "falownik nie odpowiada"
            if reason:
                out["skipped"].append(f"{self.name(eid)} ({reason})")
                continue
            if norm(state.state) == norm(val):
                continue
            try:
                await self.write(eid, val)
                out["done"].append(self.name(eid))
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("EMS: przywracanie %s: %s", eid, err)
                out["failed"].append(f"{self.name(eid)} ({err})")
        self.rt.log.add("command", f"{why}: zapisano {len(out['done'])}" + (f", nieudane: {'; '.join(out['failed'])}" if out["failed"] else ""),
                        "error" if out["failed"] else "ok")
        return out

    async def decide(self, restore: bool) -> str:
        st = self._st()
        items = {e: r for e, r in st["open"].items() if r.get("told")}
        if not items:
            return "Nie ma już nic do przywrócenia."
        text = "Zostawiono nowe ustawienia falownika."
        if restore:
            res = await self.apply({e: r["from"] for e, r in items.items() if self.why_not(e, r["from"]) is None}, "Przywrócono ustawienia falownika")
            if res["failed"]:
                names = ", ".join(x.split(" (", 1)[0] for x in res["failed"][:3])
                why = res["failed"][0].split(" (", 1)[1][:-1].rstrip(". ")
                text = (f"Przywrócono: {len(res['done'])}. " if res["done"] else "") + f"Nie udało się przywrócić: {names}. {why}."
            else:
                text = f"Przywrócono ustawienia falownika: {len(res['done'])}."
            failed = {e for e in items if any(f.startswith(self.name(e) + " (") for f in res["failed"])}
        else:
            failed = set()
        now = dt_util.now().timestamp()
        for e, r in items.items():
            if e in failed:
                continue                                   # zostaje w banerze, można ponowić
            back = restore and self.why_not(e, r["from"]) is None
            st["vals"][e] = r["from"] if back else r["to"]
            st["open"].pop(e, None)
            self._log(st, now, e, r["to"] if back else r["from"], r["from"] if back else r["to"], "przywrócono" if back else "zostawiono")
        self.rt._save_state()  # noqa: SLF001
        for kind in ("inverter_changed", "inverter_firmware"):
            await self.rt.monitor.notifier.dismiss(kind)
        return text

    # ------------------------------------------------------------------ kopia
    def snapshot(self) -> dict[str, str]:
        """Bieżące wartości ustawień, które EMS potrafi przywrócić (do kopii systemu)."""
        out = {}
        for eid in self.entities()[0]:
            state = self.rt.hass.states.get(eid)
            v = norm(state.state if state is not None else None)
            if v is not None and SAFE.search(eid.split(".", 1)[1]):
                out[eid] = v
        return out
