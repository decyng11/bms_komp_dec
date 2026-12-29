"""Powiadomienia i monitoring zdrowia instalacji.

Wysyła (persistent_notification + opcjonalnie usługa notify, np. aplikacja mobilna) tylko to, co wymaga
reakcji: niski SOC przy progu odcięcia, aktywny alarm/błąd falownika (z opisem kodu Fxx), dryf wartości po
zapisie parametru, brak cen RCE na jutro, utrata łączności z falownikiem. Każde zdarzenie ma własny
„cooldown”, a czasy ostatnich wysyłek są zapamiętywane (restart HA nie powtarza powiadomień).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import accuracy as acc
from . import inverter_ctl as ictl
from . import inbox
from . import nightdraw as nightdraw_mod
from . import autonomy as autonomy_mod
from . import tomorrowplan as tomorrowplan_mod
from . import pricewin as pricewin_mod
from . import sunny as sunny_mod
from . import sensorfault
from . import gridwatch
from . import pvwatch
from . import vtwatch
from . import outagelog
from . import blackbox
from . import phoneactions
from . import heatwatch
from . import notify_cfg as ncfg
from .const import CONF_BATTERY_TEMPERATURE, CONF_GRID_POWER, CONF_GRID_VOLTAGE_L1, CONF_GRID_VOLTAGE_L2, CONF_GRID_VOLTAGE_L3, CONF_PV_POWER, CONF_PV1_VOLTAGE, CONF_PV1_CURRENT, CONF_PV2_VOLTAGE, CONF_PV2_CURRENT, CONF_BATTERY_VOLTAGE, CONF_GRID_POWER_L1, CONF_GRID_POWER_L2, CONF_GRID_POWER_L3, CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH
from .helpers import state_float, switch_on
from .tariff import get_profile, next_offpeak_window

_LOGGER = logging.getLogger(__name__)

NOTIFY_ID_PREFIX = "bms_"
LOW_SOC_COOLDOWN_S = 6 * 3600
ALARM_COOLDOWN_S = 3600
RCE_COOLDOWN_S = 20 * 3600
COMM_COOLDOWN_S = 3 * 3600
COMM_LOSS_AFTER_S = 600
RCE_CHECK_FROM_HOUR = 18          # ceny na jutro bywają publikowane dopiero po południu
LOW_SOC_MIN_THRESHOLD = 12.0      # gdy nie znamy progu falownika: HARD_FLOOR (10) + 2

# Opisy kodów błędów hybryd NISKONAPIĘCIOWYCH Deye (SG01LP1 / SG03LP1 / SG04LP3 / SG05LP1) wg instrukcji producenta.
# W innych seriach znaczenia bywają inne (HP3: F42 = niezgodne wersje równoległe, F46 = zbyt niskie napięcie AC,
# F56 = zbyt niskie napięcie baterii 1; falowniki sieciowe: F29 = przełącznik obciążenia AC) — stąd FAULT_NOTE.
FAULT_NOTE = ("Opis kodu dotyczy hybryd niskonapięciowych Deye (SG01LP1/SG03LP1/SG04LP3/SG05LP1). W innych modelach "
              "(np. wysokonapięciowe HP3, falowniki sieciowe) znaczenie kodu bywa inne — sprawdź instrukcję swojego modelu.")
FAULT_NOTE_HV = ("Opis kodu dotyczy hybryd wysokonapięciowych Deye (HP3). W innym modelu znaczenie kodu bywa inne — sprawdź instrukcję "
                 "swojego modelu.")
FAULT_TEXT = {
    "F13": "Zmiana trybu pracy", "F18": "Nadprądowy błąd sprzętowy AC", "F20": "Nadprądowy błąd sprzętowy DC",
    "F23": "Przejściowy prąd upływu (GFCI)", "F24": "Błąd izolacji DC", "F26": "Niezbalansowana szyna DC",
    "F29": "Błąd magistrali równoległej CAN", "F35": "Brak sieci AC", "F41": "Zatrzymany system równoległy",
    "F42": "Zbyt niskie napięcie linii AC", "F46": "Błąd baterii zapasowej", "F47": "Zbyt wysoka częstotliwość AC",
    "F48": "Zbyt niska częstotliwość AC", "F56": "Zbyt niskie napięcie szyny DC (zwykle: rozładowana bateria)", "F63": "Błąd ARC (łuk elektryczny)",
    "F64": "Zbyt wysoka temperatura radiatora",
}

_ALARM_KEY_RE = re.compile(r"fault|alarm|warning|error|alert|protect|problem|status")
_ALARM_STRICT_RE = re.compile(r"fault|alarm|warn|error")
_OK_STATES = {
    "unknown", "unavailable", "", "0", "0.0", "off", "ok", "normal", "none", "no_fault", "no fault", "standby",
    "waiting", "on-grid", "on grid", "selling", "stand-by", "self-test", "running", "grid",
}


# Hybrydy WYSOKONAPIĘCIOWE (HP3, bateria ≥ 100 V): te trzy kody znaczą co innego niż w seriach niskonapięciowych.
# Opis „błąd baterii zapasowej” dla F46 jest tam fałszywy — nie pokazujemy go (ani FAULT_NOTE o LV).
FAULT_TEXT_HV = {"F42": "Niezgodne wersje oprogramowania w systemie równoległym", "F46": "Zbyt niskie napięcie AC",
                 "F56": "Zbyt niskie napięcie baterii 1"}


def fault_text(value: Any, hv: bool = False) -> str:
    codes = re.findall(r"F\d{2}", str(value), flags=re.IGNORECASE)
    out = []
    for c in codes:
        c = c.upper()
        txt = (FAULT_TEXT_HV.get(c) if hv else None) or FAULT_TEXT.get(c)
        out.append(f"{c}: {txt}" if txt else c)
    return "; ".join(out)


# Falowniki HV (Deye HP3 + bateria wysokonapięciowa): binarne „battery_N_alarm/fault” są włączone także przy zdrowym systemie
# (to flagi statusu BMS, nie błąd), więc nie są alarmem. Prawdziwy błąd HV zgłasza kod Fxx w czujniku błędu falownika.
_HV_BATT_FLAG_RE = re.compile(r"battery(_\d+)?_(alarm|fault)$")


def hv_ignored(key: str, hv: bool) -> bool:
    return bool(hv and _HV_BATT_FLAG_RE.search(key))


def detect_alarms(hass, prefix: str, hv: bool = False) -> list[dict[str, str]]:
    """Aktywne alarmy/błędy czujników falownika (te same reguły co zakładka Alarmy w Diagnostyce)."""
    found: list[dict[str, str]] = []
    pre = f"{prefix}_" if prefix else ""
    try:
        states = list(hass.states.async_all())
    except Exception:  # noqa: BLE001
        return found
    for st in states:
        eid = getattr(st, "entity_id", "")
        dom, _, obj = eid.partition(".")
        if dom not in ("sensor", "binary_sensor") or (pre and not obj.startswith(pre)):
            continue
        key = obj[len(pre):]
        if hv_ignored(key, hv):
            continue
        dc = str((getattr(st, "attributes", None) or {}).get("device_class") or "")
        if not (_ALARM_KEY_RE.search(key) or (dom == "binary_sensor" and re.search(r"problem|safety|tamper", dc))):
            continue
        v = str(st.state).strip().lower()
        if v in _OK_STATES:
            continue
        if re.search(r"status|state", key) and not _ALARM_STRICT_RE.search(key):
            continue
        name = (getattr(st, "attributes", None) or {}).get("friendly_name") or eid
        found.append({"entity_id": eid, "state": str(st.state), "name": str(name)})
    return found


class Notifier:
    def __init__(self, rt) -> None:
        self.rt = rt

    def _service(self) -> str | None:
        raw = ncfg.service(self.rt)
        if not raw:
            return None
        return raw.split(".", 1)[1] if raw.startswith("notify.") else raw

    def cfg(self) -> dict[str, Any]:
        """Ustawienia z konfiguratora (Ustawienia → Powiadomienia) nałożone na domyślne."""
        return ncfg.effective(self.rt.state.get("notify_cfg"))

    async def send(self, kind: str, title: str, message: str, *, key: str | None = None,
                   cooldown_s: float = 0.0, level: str = "warn", force: bool = False, short: str | None = None,
                   ask: dict[str, Any] | None = None) -> bool:
        """True, gdy powiadomienie faktycznie wysłano (nie wstrzymał go odstęp, konfigurator ani wyłącznik).

        Rodzaj z katalogu: włączenie, odstęp i kanał (telefon / tylko HA) z konfiguratora; w ciszy nocnej
        na telefon trafiają tylko rodzaje oznaczone „przez ciszę nocną”. force=True (wiadomość testowa) pomija limity.
        `ask` (patrz phoneactions.py) dodaje przyciski decyzji, gdy powiadomienia idą na aplikację Home Assistant."""
        rt = self.rt
        key = key or kind
        if kind in blackbox.TRIGGERS and level in ("warn", "error"):       # także gdy powiadomienie jest wyłączone albo wstrzymane odstępem
            try:
                rt.blackbox.trip(kind, title, message)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS czarna skrzynka: %s", err)
        cfg = self.cfg()
        kc = ncfg.kind(cfg, kind)
        if not force and not kc.get("on", True):
            rt.log.add("notify", f"{title} (nie wysłano — wyłączone w konfiguratorze): {message}", "info")
            return False
        if kind in ncfg.CATALOG:
            cooldown_s = float(kc.get("cooldown", 0)) * 60.0
        now = dt_util.now()
        now_ts = now.timestamp()
        sent = rt.state.setdefault("notified", {})
        last = sent.get(key)
        if not force and cooldown_s and isinstance(last, (int, float)) and now_ts - last < cooldown_s:
            return False
        sent[key] = now_ts
        if len(sent) > 60:                                   # pamiętamy tylko świeże wpisy
            for k in sorted(sent, key=lambda x: sent[x])[: len(sent) - 60]:
                sent.pop(k, None)
        rt._save_state()  # noqa: SLF001
        rt.log.add("notify", f"{title}: {message}", level)
        inbox.add(rt.state, kind, title, message, level, supersede=bool(cfg.get("auto_read", True)))
        if short:                                            # telefon i powiadomienie HA: jedna linia, pełna treść zostaje w skrzynce panelu
            message = f"{short}\nSzczegóły: panel → dzwonek"
        if not switch_on(rt.hass, "notifications_enabled", True):
            return False
        if not force and not ncfg.phone_allows(cfg, kind):
            return True        # poziom „na telefon” pomija ten rodzaj — zostaje w skrzynce panelu (dzwonek), bez telefonu i bez powiadomienia HA
        try:
            await rt.hass.services.async_call(
                "persistent_notification", "create",
                {"title": title, "message": message, "notification_id": f"{NOTIFY_ID_PREFIX}{kind}"})
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS: nie udało się utworzyć powiadomienia: %s", err)
        svc = self._service()
        loc = dt_util.as_local(now)
        quiet = not force and not kc.get("quiet_ok") and ncfg.in_quiet(cfg, loc.hour, loc.minute)
        if kc.get("phone", True) and not quiet:              # aplikacja z decspec.eu: te same zasady co telefon, także bez aplikacji Home Assistant
            link = (getattr(rt.hass, "data", None) or {}).get("bms_komp_dec_cloud")
            if link is not None:
                link.note(kind, ncfg.CATALOG[kind][0] if kind in ncfg.CATALOG else "", title, message, force or bool(kc.get("quiet_ok")))
        if svc and kc.get("phone", True) and not quiet:
            try:
                data = {"title": title, "message": message}
                if ask and phoneactions.supports(svc):
                    data["data"] = rt.phone_actions.payload(ask, f"{NOTIFY_ID_PREFIX}{key}", title)
                await rt.hass.services.async_call("notify", svc, data)
            except Exception as err:  # noqa: BLE001
                rt.log.add("notify", f"Usługa notify.{svc} nie zadziałała: {err}", "error")
        return True

    async def dismiss(self, kind: str) -> None:
        """Sytuacja minęła: zdejmuje powiadomienie z HA, a przy włączonym autoodczycie oznacza wpisy w skrzynce jako przeczytane."""
        await self._dismiss_persistent(kind)
        if self.cfg().get("auto_read", True) and inbox.resolve(self.rt.state, kind):
            self.rt._save_state()  # noqa: SLF001

    async def _dismiss_persistent(self, kind: str) -> None:
        try:
            await self.rt.hass.services.async_call(
                "persistent_notification", "dismiss", {"notification_id": f"{NOTIFY_ID_PREFIX}{kind}"})
        except Exception:  # noqa: BLE001
            pass


class Monitor:
    _rce_alarm = False
    _pt_retry = 0.0
    _hp_src = None
    _hp_src_at = 0.0

    def __init__(self, rt) -> None:
        self.rt = rt
        self.notifier = Notifier(rt)
        self._comm_since: datetime | None = None
        self._comm_notified = False

    async def tick(self, now: datetime) -> None:
        for name, chk in (("niski SOC", self._low_soc), ("alarmy", self._alarms),
                          ("ceny RCE", self._rce), ("łączność", self._comm),
                          ("SOC dnia", self._soc_track), ("bateria pełna", self._battery_full),
                          ("temperatura", self._battery_temp), ("sieć", self._grid_outage), ("fazy", self._phase_overload), ("pompa ciepła", self._heat_pump), ("napięcie sieci", self._grid_voltage), ("PV a prognoza", self._pv_under), ("stringi PV", self._pv_watch), ("napięcia i temperatury", self._vt_watch),
                          ("ładowanie z sieci stoi", self._grid_charge_stalled), 
                          ("pobór z sieci", self._high_import), ("ceny jutro", self._prices_tomorrow),
                          ("źródła danych", self._sources), ("zużycie", self._load_above),
                          ("nocny pobór", self._night_draw), ("PV jutro", self._weak_pv), ("plan na jutro", self._plan_tomorrow), ("ostrożność PV", self._pv_caution), ("cel miesięczny", self._bill_goal), ("słoneczny dzień", self._sunny_day), ("flota", self._fleet), ("czujniki", self._sensor_fault), ("plan a próg", self._plan_floor), ("trafność prognoz", self._accuracy), ("rozjazd prognoz", self._forecast_drift), ("zdrowie baterii", self._health),
                          ("podsumowania", self._summaries), ("autoodczyt", self._inbox_auto_read)):
            try:
                await chk(now)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("EMS monitor [%s]: %s", name, err, exc_info=True)

    # ----------------------------------------------------------- autoodczyt skrzynki
    async def _inbox_auto_read(self, now: datetime) -> None:
        """Informacje starsze niż AUTO_READ_INFO_H stają się „przeczytane” (i znikają z powiadomień HA); ostrzeżenia i błędy nie."""
        if not self.notifier.cfg().get("auto_read", True):
            return
        kinds = inbox.auto_read(self.rt.state, now.timestamp())
        if kinds:
            self.rt._save_state()  # noqa: SLF001
            for k in kinds:
                await self.notifier._dismiss_persistent(k)  # noqa: SLF001

    # ------------------------------------------------------------- niski SOC
    async def _low_soc(self, now: datetime) -> None:
        rt = self.rt
        soc = rt.soc()
        if soc is None:
            return
        try:
            fl = float(rt.inverter_floor()["hourly"][now.hour])
        except Exception:  # noqa: BLE001
            fl = 0.0
        thr = max(fl + 3.0, LOW_SOC_MIN_THRESHOLD) if fl > 0 else LOW_SOC_MIN_THRESHOLD
        st = rt.state
        if soc <= thr:
            cheap = ""
            try:
                w = next_offpeak_window(now)
                if w:
                    cheap = (f" Tanie okno trwa do {_day_phrase(w[1], now)}{w[1]:%H}:00." if w[2]
                             else (f" Najbliższe tanie okno: {_day_phrase(w[0], now, 'dziś ', nom=True)}{w[0]:%H}:00–{w[1]:%H}:00."
                                   if w[0].date() == w[1].date()
                                   else f" Najbliższe tanie okno: od {_day_phrase(w[0], now, 'dziś ', nom=True)}{w[0]:%H}:00 do {_day_phrase(w[1], now)}{w[1]:%H}:00."))
            except Exception:  # noqa: BLE001
                pass
            floor_txt = f"próg odcięcia falownika {fl:.0f}%" if fl > 0 else "bardzo niski poziom"
            sent = await self.notifier.send(
                "low_soc", "🔋 EMS: niski stan baterii",
                f"Bateria {soc:.0f}% ({floor_txt}). Poniżej progu falownik nie zasila domu z baterii i pobiera prąd z sieci.{cheap}",
                cooldown_s=LOW_SOC_COOLDOWN_S)
            st["low_soc_active"] = True
            if sent:
                rt._save_state()  # noqa: SLF001
        elif st.get("low_soc_active") and soc >= thr + 6.0:
            st["low_soc_active"] = False
            st.get("notified", {}).pop("low_soc", None)       # kolejny spadek zgłosimy od razu
            rt._save_state()  # noqa: SLF001
            await self.notifier.dismiss("low_soc")

    def _is_hv(self) -> bool:
        """Bateria wysokonapięciowa (≥ 100 V): wtedy kody błędów falownika czytamy wg tabeli HP3."""
        try:
            v = self.rt.coordinator.get_float_opt(CONF_BATTERY_VOLTAGE)
        except Exception:  # noqa: BLE001
            return False
        return v is not None and v >= 100.0

    def pv_voltage_threshold(self) -> float:
        """Próg ostrzeżenia o napięciu stringu. Domyślne 480 V zastępujemy wg typu falownika (limity PV z kart Deye:
        trójfazowe HV 1000 V, trójfazowe LV 800 V, jednofazowe 500 V). Własna wartość użytkownika ma pierwszeństwo."""
        thr = self._thr("pv_voltage_high") or 480.0
        if thr != 480.0:
            return thr
        st = self.rt.hass.states.get(f"sensor.{ictl.prefix_of(self.rt.eid('work_mode'))}_device")
        kind = str(getattr(st, "state", "") or "")
        if kind.startswith("HV 3-Phase"):
            return 950.0
        if kind.startswith("LV 3-Phase"):
            return 750.0
        return 950.0 if self._is_hv() else 480.0

    # ----------------------------------------------------------------- alarmy
    async def _alarms(self, now: datetime) -> None:
        rt = self.rt
        prefix = ictl.prefix_of(rt.eid("work_mode"))
        active = {a["entity_id"]: a for a in detect_alarms(rt.hass, prefix, self._is_hv())}
        known: dict[str, str] = rt.state.setdefault("alarms_active", {})
        changed = False
        for eid, a in active.items():
            if known.get(eid) == a["state"]:
                continue
            known[eid] = a["state"]
            changed = True
            hv = self._is_hv()
            txt = fault_text(a["state"], hv)
            body = f"{a['name']}: {a['state']}" + (f" — {txt}" if txt else "")
            await self.notifier.send(
                "alarm", "⚠ EMS: alarm falownika",
                body + ((f"\n{FAULT_NOTE_HV}" if hv else f"\n{FAULT_NOTE}") if txt else "") + "\nSzczegóły: Ustawienia → Alarmy.",
                key=f"alarm:{eid}:{a['state']}", cooldown_s=ALARM_COOLDOWN_S, level="error")
        for eid in [e for e in known if e not in active]:
            known.pop(eid, None)
            changed = True
            rt.log.add("notify", f"Alarm ustąpił: {eid}", "ok")
        if changed:
            if not known:
                await self.notifier.dismiss("alarm")
            rt._save_state()  # noqa: SLF001

    # -------------------------------------------------------------- ceny RCE
    async def _rce(self, now: datetime) -> None:
        if now.hour < RCE_CHECK_FROM_HOUR:
            return
        arrays = self.rt.optimizer._read_rce_arrays()  # noqa: SLF001
        tomorrow = (now + timedelta(days=1)).date()
        key = tomorrow.isoformat()
        arr = arrays.get(key) or []
        n = sum(1 for v in arr if isinstance(v, (int, float)))
        need = self._rce_hours(tomorrow)
        if n >= need:
            if self._rce_alarm:                       # ceny w końcu się pojawiły — zdejmujemy stare powiadomienie
                self._rce_alarm = False
                await self.notifier.dismiss("rce_missing")
                self.rt.log.add("notify", "Ceny RCE na jutro są już pełne", "ok")
            return
        sent = await self.notifier.send(
            "rce_missing", "💰 EMS: brak cen RCE na jutro",
            f"Po godz. {RCE_CHECK_FROM_HOUR}:00 nie ma pełnych cen RCE na jutro ({n}/{need} godzin). "
            "Plan sprzedaży z baterii na jutro będzie niepełny — sprawdź integrację z cenami RCE." + self._rce_detail(),
            key=f"rce_missing:{key}", cooldown_s=RCE_COOLDOWN_S)
        if sent:
            self._rce_alarm = True

    def _rce_hours(self, d) -> int:
        """Ile godzin cen ma kompletna doba: 24, a w dobie wiosennej zmiany czasu 23 (godziny 02:00 nie ma)."""
        fn = getattr(self.rt.optimizer, "rce_expected_hours", None)
        try:
            return int(fn(d)) if callable(fn) else 24
        except Exception:  # noqa: BLE001
            return 24

    def _rce_detail(self) -> str:
        """Co czytnik cen widział w encjach — żeby fałszywy alarm (inny format encji) dało się od razu zdiagnozować."""
        fn = getattr(self.rt.optimizer, "rce_report", None)
        if not callable(fn):
            return ""
        try:
            rep = fn()
        except Exception:  # noqa: BLE001
            return ""
        seen = rep.get("seen") or []
        if not seen:
            return " Nie znalazłem żadnej encji z cenami (sprawdzane m.in.: " + ", ".join((rep.get("checked") or [])[:3]) + ")."
        txt = " Odczyt encji: " + "; ".join(seen[:3]) + "."
        src = (rep.get("today") or {}).get("source")
        return txt + (f" Ceny na dziś czytam z {src}." if src else " Nie znalazłem też cen na dziś.")

    # ------------------------------------------------------------ łączność
    async def _comm(self, now: datetime) -> None:
        rt = self.rt
        lost = rt.soc() is None and rt.coordinator.get_float_opt(CONF_GRID_POWER) is None
        if lost:
            if self._comm_since is None:
                self._comm_since = now
            elif (now - self._comm_since).total_seconds() >= COMM_LOSS_AFTER_S:
                mins = int((now - self._comm_since).total_seconds() // 60)
                if await self.notifier.send(
                        "comm_loss", "📡 EMS: brak danych z falownika",
                        f"Od ok. {mins} min brak odczytu SOC i mocy sieci. Sprawdź logger Solarman i sieć Wi-Fi falownika.",
                        cooldown_s=COMM_COOLDOWN_S, level="error"):
                    self._comm_notified = True
        else:
            if self._comm_notified:
                rt.log.add("notify", "Łączność z falownikiem wróciła", "ok")
                await self.notifier.dismiss("comm_loss")
            self._comm_since = None
            self._comm_notified = False

    # ======================================================== rozszerzenia 0.8.1 (konfigurator powiadomień)
    def _thr(self, kind: str) -> float | None:
        return ncfg.threshold(self.notifier.cfg(), kind)

    def _once(self, tag: str, day_key: str) -> bool:
        """True za pierwszym razem dla (tag, dzień) — zdarzenia „raz na dobę” niezależnie od odstępu."""
        done = self.rt.state.setdefault("notify_once", {})
        if done.get(tag) == day_key:
            return False
        done[tag] = day_key
        if len(done) > 40:
            for k in list(done)[: len(done) - 40]:
                done.pop(k, None)
        return True

    async def _soc_track(self, now: datetime) -> None:
        """SOC min/max dnia (do podsumowania dziennego)."""
        soc = self.rt.soc()
        if soc is None:
            return
        day = dt_util.as_local(now).date().isoformat()
        st = self.rt.state.setdefault("soc_day", {})
        if st.get("date") != day:
            if st.get("date"):
                self.rt.state["soc_prev"] = dict(st)
            st.clear()
            st.update({"date": day, "min": soc, "max": soc})
        else:
            st["min"] = min(float(st.get("min", soc)), soc)
            st["max"] = max(float(st.get("max", soc)), soc)

    async def _battery_full(self, now: datetime) -> None:
        soc = self.rt.soc()
        if soc is None or soc < 99.5:
            return
        day = dt_util.as_local(now).date().isoformat()
        if self._once("battery_full", day):
            await self.notifier.send("battery_full", "🔋 EMS: bateria naładowana", f"SOC {soc:.0f}% — bateria jest pełna.",
                                     key=f"full:{day}", level="info")

    async def _battery_temp(self, now: datetime) -> None:
        t = self.rt.coordinator.get_float_opt(CONF_BATTERY_TEMPERATURE)
        if t is None:
            return
        st = self.rt.state.setdefault("temp_alarm", {})
        hi, lo = self._thr("battery_temp_high"), self._thr("battery_temp_low")
        if hi is not None:
            if t > hi and not st.get("hi"):
                st["hi"] = True
                await self.notifier.send("battery_temp_high", "🌡 EMS: wysoka temperatura baterii",
                                         f"Temperatura baterii {t:.1f} °C (próg {hi:.0f} °C).", level="error")
            elif t < hi - 3.0:
                st["hi"] = False
        if lo is not None:
            if t < lo and not st.get("lo"):
                st["lo"] = True
                await self.notifier.send("battery_temp_low", "🥶 EMS: niska temperatura baterii",
                                         f"Temperatura baterii {t:.1f} °C (próg {lo:.0f} °C). Ładowanie w niskiej temperaturze skraca życie ogniw.")
            elif t > lo + 3.0:
                st["lo"] = False

    async def _grid_voltage(self, now: datetime) -> None:
        """Średnia 10-min napięcia sieci i statystyki doby (gridwatch); ostrzeżenie raz na dobę przy zbliżaniu się do 253 V."""
        co = self.rt.coordinator
        volts = [co.get_float_opt(k) for k in (CONF_GRID_VOLTAGE_L1, CONF_GRID_VOLTAGE_L2, CONF_GRID_VOLTAGE_L3)]
        st = self.rt.state.setdefault("gridwatch", {})
        smp = gridwatch.sample(st, now.timestamp(), volts)
        if smp is None:
            return
        day = dt_util.as_local(now).date().isoformat()
        gridwatch.record(st, day, smp)
        thr = self._thr("grid_voltage_high") or gridwatch.WARN_V
        if smp["avg10"] >= thr and self._once("grid_voltage_high", day):
            d = st["days"][day]
            await self.notifier.send(
                "grid_voltage_high", "⚡ EMS: wysokie napięcie sieci",
                f"Napięcie sieci (średnia 10 min) {smp['avg10']:.0f} V, próg ostrzeżenia {thr:.0f} V. Falownik odłącza się przy ok. {gridwatch.LIMIT_V:.0f} V, "
                f"więc produkcja PV może być ucinana. Dziś maksimum {d['max10']:.0f} V.", level="info")

    async def _pv_under(self, now: datetime) -> None:
        """Produkcja PV przez kilka dób z rzędu wyraźnie poniżej prognozy po korekcie z historii."""
        loc = dt_util.as_local(now)
        if loc.hour < 9:
            return
        ins = getattr(self.rt, "insights", None)
        if ins is None or not hasattr(ins, "pv_caution_pairs"):
            return
        res = gridwatch.pv_shortfall(ins.pv_caution_pairs(loc.date()), loc.date())
        if res is None or not self._once("pv_under", loc.date().isoformat()):
            return
        txt = ", ".join(f"{r['date'][5:]} {r['actual']:.1f}/{r['forecast']:.1f} kWh" for r in reversed(res["days"]))
        await self.notifier.send(
            "pv_under", "☀️ EMS: PV poniżej prognozy od kilku dni",
            f"Produkcja to tylko {res['ratio'] * 100:.0f}% prognozy przez {len(res['days'])} doby z rzędu ({txt}). "
            f"Sprawdź, czy panele nie są przykryte śniegiem lub zabrudzone, czy nic ich nie zacienia i czy oba stringi pracują.", level="info")

    def _pv_expected_kw(self, loc: datetime) -> float | None:
        """Oczekiwana moc PV w bieżącej godzinie (kW) z prognozy godzinowej po korekcie z historii."""
        opt = self.rt.optimizer
        raw = opt._read_pv_hourly(0)  # noqa: SLF001
        if not raw or loc.hour >= len(raw) or not isinstance(raw[loc.hour], (int, float)):
            return None
        try:
            m = float(opt.pv_mults(0, raw)[loc.hour])
        except Exception:  # noqa: BLE001
            m = 1.0
        return float(raw[loc.hour]) * m

    async def _pv_watch(self, now: datetime) -> None:
        """Moc stringów PV1 i PV2, szczyt dnia, brak produkcji mimo słońca (pvwatch)."""
        rt = self.rt
        co = rt.coordinator
        loc = dt_util.as_local(now)
        iso = loc.date().isoformat()
        v1, i1 = co.get_float_opt(CONF_PV1_VOLTAGE), co.get_float_opt(CONF_PV1_CURRENT)
        v2, i2 = co.get_float_opt(CONF_PV2_VOLTAGE), co.get_float_opt(CONF_PV2_CURRENT)
        p1, p2 = pvwatch.string_w(v1, i1), pvwatch.string_w(v2, i2)
        total = co.get_float_opt(CONF_PV_POWER)
        st = rt.state.setdefault("pvwatch", {})
        ts = now.timestamp()
        last_dead = st.get("dead_ts")
        st["dead_ts"] = ts
        res = pvwatch.sample(st, ts, iso, p1, p2, total, v1, v2)
        if res["string_down"] and self._once("pv_string", f"{iso}:{res['string_down']}"):
            key = res["string_down"]
            name, other = ("PV1", "PV2") if key == "p1" else ("PV2", "PV1")
            po, pt = (p2, p1) if key == "p1" else (p1, p2)
            await self.notifier.send(
                "pv_string", f"☀️ EMS: string {name} nie produkuje",
                f"{name} daje {pt:.0f} W od {res['down_s'] / 60:.0f} min, a {other} {po:.0f} W. Ten string wcześniej produkował. "
                f"Sprawdź zacienienie lub śnieg na tej połaci, rozłącznik DC i złącza.", level="error")
        exp = None
        try:
            exp = self._pv_expected_kw(loc)
        except Exception:  # noqa: BLE001
            exp = None
        dead_s = pvwatch.dead_check(st, 0.0 if last_dead is None else ts - float(last_dead), exp, total, rt.soc())
        if dead_s >= pvwatch.DEAD_S and self._once("pv_dead", iso):
            await self.notifier.send(
                "pv_dead", "☀️ EMS: PV nie produkuje mimo słońca",
                f"Prognoza na tę godzinę to ok. {exp:.1f} kW, a PV daje {total or 0:.0f} W od {dead_s / 60:.0f} min (bateria nie jest pełna). "
                f"Sprawdź, czy panele nie są przykryte śniegiem, rozłącznik DC, falownik i komunikaty o błędach.", level="error")

    VT_DISCOVER_S = 600.0

    def _inverter_temps(self, now_ts: float) -> dict[str, str]:
        """{klucz kanału: entity_id} — czujniki temperatury falownika (poza baterią) znalezione po prefiksie encji falownika."""
        rt = self.rt
        cache = getattr(rt, "_vt_temps", None)
        if cache and now_ts - cache[0] < self.VT_DISCOVER_S:
            return cache[1]
        out: dict[str, str] = {}
        try:
            from .inverter_floor import _prefix
            prefix = _prefix(rt.hass)
            batt = str(rt.coordinator.config.get(CONF_BATTERY_TEMPERATURE, "") or "") if hasattr(rt.coordinator, "config") else ""
            for stt in rt.hass.states.async_all("sensor"):
                eid = stt.entity_id
                tail = eid.split(".", 1)[-1]
                if "temp" not in tail or eid == batt or "battery" in tail or not tail.startswith(prefix + "_"):
                    continue
                key, label = vtwatch.temp_label(eid, prefix)
                out[key] = eid
                rt._vt_labels = {**getattr(rt, "_vt_labels", {}), key: (label, "°C")}   # noqa: SLF001
        except Exception:  # noqa: BLE001
            out = {}
        rt._vt_temps = (now_ts, out)   # noqa: SLF001
        return out

    async def _vt_watch(self, now: datetime) -> None:
        """Napięcia i temperatury do karty „Napięcia i temperatury”; ostrzeżenia o gorącym falowniku i wysokim napięciu stringu."""
        rt = self.rt
        co = rt.coordinator
        loc = dt_util.as_local(now)
        iso = loc.date().isoformat()
        ts = now.timestamp()
        read = {
            "grid_l1": co.get_float_opt(CONF_GRID_VOLTAGE_L1), "grid_l2": co.get_float_opt(CONF_GRID_VOLTAGE_L2),
            "grid_l3": co.get_float_opt(CONF_GRID_VOLTAGE_L3), "batt_v": co.get_float_opt(CONF_BATTERY_VOLTAGE),
            "pv1_v": co.get_float_opt(CONF_PV1_VOLTAGE), "pv2_v": co.get_float_opt(CONF_PV2_VOLTAGE),
            "batt_t": co.get_float_opt(CONF_BATTERY_TEMPERATURE),
        }
        temps = self._inverter_temps(ts)
        for key, eid in temps.items():
            read[key] = state_float(rt.hass, eid)
        st = rt.state.setdefault("vtwatch", {})
        vtwatch.sample(st, iso, read)
        hot = [(k, read[k]) for k in temps if isinstance(read.get(k), (int, float))]
        thr = self._thr("inverter_temp_high") or 75.0
        worst = max(hot, key=lambda x: x[1], default=None)
        if worst and worst[1] >= thr and self._once("inverter_temp_high", iso):
            label = (getattr(rt, "_vt_labels", {}) or {}).get(worst[0], (worst[0], ""))[0]
            await self.notifier.send(
                "inverter_temp_high", "🌡 EMS: wysoka temperatura falownika",
                f"{label}: {worst[1]:.0f} °C (próg {thr:.0f} °C). Przy dalszym wzroście falownik zmniejsza moc, więc PV może dawać mniej. "
                f"Sprawdź wentylację i czy nic nie zasłania radiatora.", level="warn")
        vthr = self.pv_voltage_threshold()
        pvv = [(k, read[k]) for k in ("pv1_v", "pv2_v") if isinstance(read.get(k), (int, float))]
        w2 = max(pvv, key=lambda x: x[1], default=None)
        if w2 and w2[1] >= vthr and self._once("pv_voltage_high", iso):
            await self.notifier.send(
                "pv_voltage_high", "⚡ EMS: wysokie napięcie stringu PV",
                f"{'PV1' if w2[0] == 'pv1_v' else 'PV2'}: {w2[1]:.0f} V (próg {vthr:.0f} V). Zimą napięcie paneli rośnie, a po przekroczeniu limitu falownika "
                f"może się wyłączyć albo ulec uszkodzeniu. Sprawdź limit swojego falownika i liczbę paneli w stringu.", level="warn")

    def _cap_kwh(self) -> float:
        try:
            return float(self.rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
        except (TypeError, ValueError, AttributeError):
            return float(DEFAULT_BATTERY_CAPACITY_KWH)

    async def _grid_outage(self, now: datetime) -> None:
        """Zanik sieci: faza L1 rozstrzyga o trybie zaniku (jak dotąd), L2/L3 zgłaszane osobno i zapisywane w dzienniku."""
        co = self.rt.coordinator
        v = co.get_float_opt(CONF_GRID_VOLTAGE_L1)
        if v is None:
            return
        thr = self._thr("grid_outage") or 100.0
        volts = {"L1": v, "L2": co.get_float_opt(CONF_GRID_VOLTAGE_L2), "L3": co.get_float_opt(CONF_GRID_VOLTAGE_L3)}
        seen = self.rt.state.setdefault("phases_seen", {})
        for ph, x in volts.items():
            if x is not None and x >= thr + 60.0:
                seen[ph] = True
        # L2/L3 liczą się dopiero, gdy choć raz miały napięcie (instalacja jednofazowa pokazuje tam 0 V)
        others = [ph for ph in ("L2", "L3") if seen.get(ph) and volts[ph] is not None]
        gone = [ph for ph in others if volts[ph] < thr]
        st = self.rt.state.setdefault("grid_outage", {})
        if v < thr:
            self._phase_end(now)                 # częściowy zanik przeszedł w brak L1 — dalej prowadzi go wpis poniżej
            full = len(gone) == len(others)
            if st.get("since") is None:
                st["since"] = now.timestamp()
                st["soc0"] = self.rt.soc()
            elif not st.get("notified") and now.timestamp() - float(st["since"]) >= 60:
                st["notified"] = True
                outagelog.open_entry(self.rt.state, st["since"], ["L1"] + gone, full, st.get("soc0"))
                self.rt._save_state()  # noqa: SLF001
                await self._outage_alert(v, full, [ph for ph in others if ph not in gone])
            elif st.get("notified"):
                outagelog.add_phases(self.rt.state, st["since"], ["L1"] + gone, full)
            return
        if v < thr + 60.0:
            return
        if st.get("since") is not None:
            was = st.get("notified")
            mins = int((now.timestamp() - float(st["since"])) // 60)
            if was:
                outagelog.close_entry(self.rt.state, st["since"], now.timestamp(), self.rt.soc(), self._cap_kwh())
            st.clear()
            if was:
                self.rt._save_state()  # noqa: SLF001
                await self.notifier.send("grid_outage", "⚡ EMS: sieć wróciła", f"Napięcie sieci L1 {v:.0f} V. Przerwa trwała ok. {mins} min.",
                                         key="grid_up", level="info")
        await self._phase_loss(now, volts, gone, thr)

    async def _outage_alert(self, v: float, full: bool, up: list[str]) -> None:
        if not full:
            await self.notifier.send("grid_outage", "⚡ EMS: zanik fazy L1",
                                     f"Napięcie sieci L1 {v:.0f} V, a {', '.join(up)} mają napięcie. EMS traktuje to jak zanik sieci.",
                                     key="grid_down", level="error")
            return
        soc = self.rt.soc()
        try:
            top = ", ".join(f"{nm} {p / 1000:.1f} kW" for nm, p in self.rt.devices.top_now())
        except Exception:  # noqa: BLE001
            top = ""
        try:
            au = self.rt.autonomy()
            top_l = self.rt.devices.top_now()
        except Exception:  # noqa: BLE001
            au, top_l = None, []
        left = (f" Bateria wystarczy na ok. {au['text']} (przy poborze {au['load_w']} W, bez PV)." + autonomy_mod.extend_hint(au, top_l)) if au else ""
        await self.notifier.send("grid_outage", "⚡ EMS: zanik sieci",
                                 f"Napięcie sieci L1 {v:.0f} V — dom zasilany z baterii" + (f" (SOC {soc:.0f}%)." if soc is not None else ".")
                                 + left + (f" Teraz najwięcej pobierają: {top}." if top else ""),
                                 key="grid_down", level="error")

    def _phase_end(self, now: datetime) -> None:
        st = self.rt.state.setdefault("phase_loss", {})
        if st.get("notified"):
            outagelog.close_entry(self.rt.state, st["since"], now.timestamp(), self.rt.soc(), self._cap_kwh())
        st.clear()

    async def _phase_loss(self, now: datetime, volts: dict, gone: list[str], thr: float) -> None:
        """Brak L2 lub L3 przy działającej L1: sam komunikat i wpis w dzienniku, bez wyłączania urządzeń."""
        st = self.rt.state.setdefault("phase_loss", {})
        if st.get("since") is None:
            if gone:
                st.update(since=now.timestamp(), soc0=self.rt.soc(), phases=", ".join(gone))
            return
        had = str(st.get("phases") or "").split(", ")
        if not gone:
            if not all(volts.get(p) is not None and volts[p] >= thr + 60.0 for p in had):
                return
            was = st.get("notified")
            mins = int((now.timestamp() - float(st["since"])) // 60)
            self._phase_end(now)
            if was:
                self.rt._save_state()  # noqa: SLF001
                title = f"⚡ EMS: faza {had[0]} wróciła" if len(had) == 1 else f"⚡ EMS: fazy {', '.join(had)} wróciły"
                await self.notifier.send("grid_outage", title, f"Przerwa trwała ok. {mins} min.", key="phase_up", level="info")
            return
        phases = [p for p in ("L2", "L3") if p in had or p in gone]
        st["phases"] = ", ".join(phases)
        if st.get("notified"):
            outagelog.add_phases(self.rt.state, st["since"], phases, False)
        elif now.timestamp() - float(st["since"]) >= 60:
            st["notified"] = True
            outagelog.open_entry(self.rt.state, st["since"], phases, False, st.get("soc0"))
            self.rt._save_state()  # noqa: SLF001
            what = f"fazy {st['phases']}" if len(phases) == 1 else f"faz {st['phases']}"
            await self.notifier.send("grid_outage", f"⚡ EMS: zanik {what}",
                                     f"Brak napięcia na: {st['phases']}. L1 ma napięcie ({volts['L1']:.0f} V). Urządzenia trójfazowe mogą nie działać poprawnie.",
                                     key="phase_down", level="warn")

    async def _phase_overload(self, now: datetime) -> None:
        """Jedna faza bierze z sieci więcej niż próg przez 3 min — zanim zadziała zabezpieczenie przedlicznikowe."""
        if not ncfg.kind(self.notifier.cfg(), "phase_overload").get("on"):
            return
        co = self.rt.coordinator
        thr = (self._thr("phase_overload") or 5.5) * 1000.0
        watts = {ph: co.get_float_opt(k) for ph, k in (("L1", CONF_GRID_POWER_L1), ("L2", CONF_GRID_POWER_L2), ("L3", CONF_GRID_POWER_L3))}
        over = [ph for ph, p in watts.items() if p is not None and p > thr]
        st = self.rt.state.setdefault("phase_overload", {})
        if not over:
            # po wysłaniu czekamy na wyraźny spadek, żeby pobór wahający się wokół progu nie dawał serii komunikatów
            if not st.get("sent") or max((p for p in watts.values() if p is not None), default=0.0) < 0.9 * thr:
                st.clear()
            return
        if st.get("since") is None:
            st["since"] = now.timestamp()
        elif not st.get("sent") and now.timestamp() - float(st["since"]) >= 180:
            st["sent"] = True
            kw = lambda w: f"{w / 1000.0:.1f}".replace(".", ",") + " kW"  # noqa: E731
            try:
                top = ", ".join(f"{nm} {kw(p)}" for nm, p in self.rt.devices.top_now())
            except Exception:  # noqa: BLE001
                top = ""
            what = " i ".join(f"{ph} {kw(watts[ph])}" for ph in over)
            await self.notifier.send("phase_overload", "🔌 EMS: przeciążona faza",
                                     f"Od 3 min z sieci płynie: {what} (próg {kw(thr)}). Wyłącz na chwilę jedno z dużych urządzeń, bo może zadziałać zabezpieczenie."
                                     + (f" Teraz najwięcej pobierają: {top}." if top else ""))

    async def _heat_pump(self, now: datetime) -> None:
        """Grzałka i nadmierne zużycie pompy ciepła (heatwatch) — tylko informacja."""
        if not ncfg.kind(self.notifier.cfg(), "heat_pump_watch").get("on"):
            return
        ts = now.timestamp()
        if self._hp_src is None or not 0 <= ts - self._hp_src_at < 600:      # przeszukiwanie encji nie co 30 s
            self._hp_src, self._hp_src_at = heatwatch.sources(self.rt.hass, self.rt.devices.devices), ts
        pct = self._thr("heat_pump_watch") or 35.0
        msgs = heatwatch.step(self.rt.state, self.rt.hass, self._hp_src, now, pct)
        for key, title, text in msgs:
            await self.notifier.send("heat_pump_watch", title, text, key=key)

    async def _high_import(self, now: datetime) -> None:
        if not ncfg.kind(self.notifier.cfg(), "high_import").get("on"):
            return
        p = self.rt.coordinator.get_float_opt(CONF_GRID_POWER)
        thr = (self._thr("high_import") or 7.0) * 1000.0
        st = self.rt.state.setdefault("high_import", {})
        if p is not None and p > thr:
            if st.get("since") is None:
                st["since"] = now.timestamp()
            elif now.timestamp() - float(st["since"]) >= 300 and not st.get("sent"):
                st["sent"] = True
                await self.notifier.send("high_import", "🔌 EMS: duży pobór z sieci",
                                         f"Od 5 min pobór z sieci {p / 1000.0:.1f} kW (próg {thr / 1000.0:.1f} kW).")
        else:
            st.clear()

    async def _grid_charge_stalled(self, now: datetime) -> None:
        """Okno ładowania z sieci trwa (TOU wyłączony), SOC jest poniżej celu planu, a bateria nie ładuje się od 5 min.

        Typowa przyczyna: własny próg startu ładowania w falowniku („Battery Grid Charging Start”) jest niższy niż
        bieżący SOC albo prąd ładowania z sieci wynosi 0 — falownik wtedy nie ładuje, mimo że EMS włączył okno."""
        rt = self.rt
        st = rt.state.setdefault("gc_stall", {})
        tgt = rt.grid_target(now)
        soc = rt.soc()
        if not isinstance(tgt, (int, float)) or soc is None or not rt.grid_charging_on() or not rt.in_grid_charge_window(now) or soc >= float(tgt) - 1.0:
            st.clear()
            return
        bp = (rt.coordinator.data or {}).get("battery_power")
        try:
            charging_w = float(bp) * int(rt.battery_sign()["sign"]) if bp is not None else None
        except (TypeError, ValueError):
            charging_w = None
        if charging_w is None or charging_w > 150.0:
            st.clear()
            return
        ts = now.timestamp()
        since = st.setdefault("since", ts)
        if ts - since < 300 or st.get("sent"):
            return
        st["sent"] = True
        from .gridlimit import grid_charge_current_eid, grid_charge_start_soc_eid
        from .helpers import state_float
        start_eid, cur_eid = grid_charge_start_soc_eid(rt.hass, rt.cfg), grid_charge_current_eid(rt.hass, rt.cfg)
        start_soc = state_float(rt.hass, start_eid) if start_eid else None
        cur_a = state_float(rt.hass, cur_eid) if cur_eid else None
        hints = []
        if start_soc is not None:
            hints.append(f"próg startu ładowania z sieci w falowniku: {start_soc:.0f}% (SOC {soc:.0f}% jest {'wyżej' if soc >= start_soc else 'niżej'})")
        if cur_a is not None:
            hints.append(f"prąd ładowania z sieci: {cur_a:.0f} A")
        await self.notifier.send(
            "grid_charge_stalled", "🔌 EMS: okno ładowania trwa, a bateria się nie ładuje",
            f"SOC {soc:.0f}%, plan zakładał ~{float(tgt):.0f}%, a bateria nie przyjmuje energii od 5 min. "
            + ("; ".join(hints) + ". " if hints else "")
            + "Falownik ładuje z sieci tylko poniżej własnego progu startu SOC — podnieś go (Ustawienia → Ładowanie z sieci) "
              "i sprawdź, czy prąd ładowania z sieci nie jest 0.", key="gc_stall", level="warn")

    def _plan_props(self) -> dict:
        try:
            return (self.rt.plan() or {}).get("proposals") or {}
        except Exception:  # noqa: BLE001
            return {}

    async def _prices_tomorrow(self, now: datetime) -> None:
        if now.hour < 14:
            return
        tomorrow = (now + timedelta(days=1)).date()
        key = tomorrow.isoformat()
        arr = (self.rt.optimizer._read_rce_arrays() or {}).get(key) or []  # noqa: SLF001
        vals = [(h, float(v)) for h, v in enumerate(arr) if isinstance(v, (int, float))]
        if len(vals) < self._rce_hours(tomorrow):
            return
        lo = self._thr("rce_negative")
        low = [h for h, v in vals if lo is not None and v <= lo]
        if low and self._once("rce_negative", key):
            spans = _spans(low)
            mn = min(v for _h, v in vals)
            await self.notifier.send("rce_negative", "📉 EMS: niskie ceny RCE jutro",
                                     f"Jutro cena sprzedaży ≤ {lo:.2f} zł/kWh w godzinach {spans} (najniżej {mn:.2f} zł/kWh). "
                                     "W tych godzinach lepiej ładować baterię niż eksportować do sieci.", key=f"rce_neg:{key}", level="info")
        try:       # ujemna cena ZAKUPU (sprzedawca płaci za pobór): dobry czas na pralkę, bojler, ładowanie auta
            bneg = pricewin_mod.negative_hours(self.rt.optimizer.buy_hourly_for(tomorrow))
        except Exception:  # noqa: BLE001
            bneg = []
        if bneg and self._once("buy_negative", key):
            await self.notifier.send("rce_negative", "💸 EMS: ujemna cena zakupu jutro",
                                     f"Jutro cena ZAKUPU prądu jest poniżej zera w godzinach {pricewin_mod.spans(bneg)} — sprzedawca dopłaca do poboru. "
                                     "To najlepszy czas na pralkę, zmywarkę, bojler albo ładowanie auta.", key=f"buy_neg:{key}", level="info")
        hi = self._thr("rce_high")
        top_h, top_v = max(vals, key=lambda x: x[1])
        if hi is not None and top_v >= hi and self._once("rce_high", key):
            props = self._plan_props()
            sale = [f"{p.get('proposed')}" for k, p in props.items() if k.startswith("bateria_sprzedaz_start") and p.get("proposed") and not p.get("skip")]
            plan_txt = f" Plan sprzedaży z baterii: start {', '.join(sale)}." if sale else " Plan nie przewiduje sprzedaży z baterii."
            await self.notifier.send("rce_high", "📈 EMS: wysoka cena sprzedaży jutro",
                                     f"Jutro o {top_h:02d}:00 cena RCE {top_v:.2f} zł/kWh (próg {hi:.2f}).{plan_txt}", key=f"rce_high:{key}", level="info")

    async def _sources(self, now: datetime) -> None:
        opt = self.rt.optimizer
        today = dt_util.as_local(now).date()
        if now.hour >= 18:
            try:
                pv1 = opt._read_pv_hourly(1)  # noqa: SLF001
            except Exception:  # noqa: BLE001
                pv1 = None
            if pv1 is None and self._once("pv_forecast_missing", today.isoformat()):
                await self.notifier.send("pv_forecast_missing", "☀️ EMS: brak prognozy PV",
                                         "Brak godzinowej prognozy PV na jutro (Solcast / Forecast.Solar). Plan liczy tak, jakby jutro nie było słońca. "
                                         "Sprawdź integrację prognozy i encje prognozy w konfiguracji EMS.")
        if now.hour >= 6 and get_profile().mode == "dynamic":
            try:
                have = opt.buy_hourly_for(today)
            except Exception:  # noqa: BLE001
                have = None
            if not have and self._once("buy_prices_missing", today.isoformat()):
                await self.notifier.send("buy_prices_missing", "💸 EMS: brak cen zakupu",
                                         "Tryb taryfy „dynamiczna”, a encja ceny zakupu nie podaje dziś cen godzinowych. "
                                         "Planer używa okien z konfiguracji. Sprawdź integrację cen (np. Pstryk).")

    async def _load_above(self, now: datetime) -> None:
        if now.hour < 12:
            return
        lf = (self.rt.coordinator.data or {}).get("load_forecast") or {}
        days = lf.get("days") or []
        today = next((d for d in days if isinstance(d, dict) and d.get("label") == "Dziś"), None)
        if not today:
            return
        fc, nc = today.get("forecast"), today.get("nowcast")
        thr = self._thr("load_above") or 30.0
        if isinstance(fc, (int, float)) and isinstance(nc, (int, float)) and fc > 0.5 and nc > fc * (1 + thr / 100.0):
            day = dt_util.as_local(now).date().isoformat()
            if self._once("load_above", day):
                await self.notifier.send("load_above", "🏠 EMS: zużycie dziś wyższe niż zwykle",
                                         f"Przy obecnym tempie dom zużyje dziś ok. {nc:.1f} kWh, a prognoza dnia to {fc:.1f} kWh "
                                         f"(+{(nc / fc - 1) * 100:.0f}%). Bateria może nie wystarczyć do rana.")

    async def _night_draw(self, now: datetime) -> None:
        """Rano (5:00–12:00, raz na dobę): średni pobór domu w nocy wyraźnie wyższy niż zwykle."""
        loc = dt_util.as_local(now)
        if not 5 <= loc.hour < 12 or not ncfg.kind(self.notifier.cfg(), "night_draw").get("on"):
            return
        day = loc.date().isoformat()
        done = self.rt.state.setdefault("notify_once", {})
        if done.get("night_draw") == day:
            return
        ins = self.rt.insights
        res = nightdraw_mod.evaluate(ins.load_day(loc.date()), ins.load_history(loc.date()), loc.date(),
                                     self._thr("night_draw") or nightdraw_mod.DEFAULT_RATIO)
        if res is None:
            if ins.load_day(loc.date())[4] is not None:        # godzina 4:00 zamknięta — ocena zrobiona, nie powtarzamy co minutę
                self._once("night_draw", day)
            return
        self._once("night_draw", day)
        # nocna praca urządzenia, które EMS sam włączył (np. auto w najtańszych godzinach), nie jest usterką
        planned = 0.0
        for d in self.rt.devices.devices:
            rec = (self.rt.state.get("dev_ctl") or {}).get(d["id"]) or {}
            if d.get("switch_eid") and d.get("ctl_mode", "off") != "off" and float(rec.get("on_s") or 0.0) > 600.0:
                planned += float(d.get("ctl_power_w") or 0.0)
        if planned and res["extra_w"] <= planned * 1.3:
            self.rt.log.add("notify", f"Nocny pobór {res['avg_w']:.0f} W (zwykle {res['base_w']:.0f} W) — tłumaczą go urządzenia włączone przez EMS", "info")
            return
        try:
            top = self.rt.devices.top_now()
        except Exception:  # noqa: BLE001
            top = []
        _nm = nightdraw_mod.message(res, top)
        await self.notifier.send("night_draw", "🌙 EMS: nocny pobór wyższy niż zwykle", _nm, level="info", short=short_of(_nm))

    async def _accuracy(self, now: datetime) -> None:
        """Rano zapamiętuje prognozę dnia (zużycie, PV), wieczorem (od 23:00) porównuje ją z faktem i dopisuje wpis
        do historii trafności (pokazywanej na karcie). Raz na dobę, niezależnie od restartów w ciągu dnia."""
        local = dt_util.as_local(now)
        day = local.date().isoformat()
        st = self.rt.state
        data = self.rt.coordinator.data or {}
        fc = st.get("accuracy_fc") or {}
        if local.hour >= 5 and fc.get("date") != day:
            lf = data.get("load_forecast") or {}
            today = next((d for d in (lf.get("days") or []) if isinstance(d, dict) and d.get("label") == "Dziś"), None)
            load_fc = today.get("forecast") if today else None
            try:
                pv_fc = self.rt.optimizer._read_pv_forecast_kwh("pv_forecast_today", "")  # noqa: SLF001
            except Exception:  # noqa: BLE001
                pv_fc = None
            st["accuracy_fc"] = fc = {"date": day, "load": load_fc if isinstance(load_fc, (int, float)) else None,
                                      "pv": pv_fc if isinstance(pv_fc, (int, float)) else None}
        if local.hour >= 23 and fc.get("date") == day and st.get("accuracy_done") != day:
            st["accuracy_done"] = day
            st["accuracy"] = acc.add_day(st.get("accuracy") or [], day, fc.get("load"), data.get("energy_load_today"),
                                         fc.get("pv"), data.get("energy_pv_today"))
            self.rt._save_state()  # noqa: SLF001

    PLAN_FLOOR_HORIZON_H = 16

    async def _plan_floor(self, now: datetime) -> None:
        """Plan 24 h przewiduje, że bateria dojdzie do progu odcięcia falownika w ciągu najbliższych godzin — nawet po
        zaplanowanym ładowaniu z sieci. Wtedy dom pobierałby prąd z sieci po cenie ze szczytu; warto zareagować wcześniej."""
        plan = self.rt.plan() or {}
        cur = plan.get("curve") or {}
        soc, fl = cur.get("soc") or [], cur.get("floor") or []
        if plan.get("error") or not soc or len(fl) != len(soc):
            return
        try:
            start = datetime.fromisoformat(str(cur.get("start")))
        except (TypeError, ValueError):
            return
        soc_now = self.rt.soc()
        if soc_now is not None and fl[0] and soc_now <= float(fl[0]) + 3.0:
            return                                        # już przy progu — to zgłasza „Niski stan baterii”
        idx = next((i for i, (s, f) in enumerate(zip(soc, fl))
                    if isinstance(s, (int, float)) and isinstance(f, (int, float)) and f > 0 and s <= f + 0.5), None)
        if idx is None:
            return
        hit = start + timedelta(hours=idx)
        local_now = dt_util.as_local(now)
        if (dt_util.as_local(hit) - local_now).total_seconds() > self.PLAN_FLOOR_HORIZON_H * 3600:
            return
        hit_l = dt_util.as_local(hit)
        day = "dziś" if hit_l.date() == local_now.date() else ("jutro" if (hit_l.date() - local_now.date()).days == 1 else hit_l.strftime("%d.%m"))
        props = self._plan_props()
        st, sp = props.get("start_grid_charge") or {}, props.get("stop_grid_charge") or {}
        if st.get("proposed") and not st.get("skip"):
            gc = f"Zaplanowane ładowanie z sieci ({st.get('proposed')}–{sp.get('proposed') or '?'}) nie wystarcza."
        else:
            why = str(st.get("reason") or "").replace("Pomiń — ", "").strip()
            gc = "Plan nie przewiduje ładowania z sieci" + (f": {why[:200]}" if why else ".")
        await self.notifier.send("plan_floor", "📉 EMS: plan zakłada zejście do progu baterii",
                                 f"Wg planu bateria dojdzie do progu odcięcia falownika ({float(fl[idx]):.0f}%) {day} ok. {hit_l:%H}:00; "
                                 f"od tej chwili dom pobierałby prąd z sieci. {gc} Sprawdź plan na karcie albo ustaw ładowanie ręcznie.",
                                 key="plan_floor")

    async def _weak_pv(self, now: datetime) -> None:
        if now.hour < 17:
            return
        try:
            pv = self.rt.optimizer._read_pv_forecast_kwh("pv_forecast_tomorrow", "")  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pv = None
        thr = self._thr("weak_pv") or 3.0
        if pv is None or pv >= thr:
            return
        day = dt_util.as_local(now).date().isoformat()
        if not self._once("weak_pv", day):
            return
        props = self._plan_props()
        st, sp = props.get("start_grid_charge") or {}, props.get("stop_grid_charge") or {}
        if st.get("proposed") and not st.get("skip"):
            gc = f" Plan: ładowanie z sieci {st.get('proposed')}–{sp.get('proposed') or '?'}."
        else:
            gc = " Plan nie przewiduje ładowania z sieci."
        await self.notifier.send("weak_pv", "☁️ EMS: słaba prognoza PV na jutro",
                                 f"Prognoza PV na jutro {pv:.1f} kWh (próg {thr:.1f} kWh).{gc}", level="info")

    PLAN_TOMORROW_FROM = (16, 30)       # nie wcześniej niż o 16:30 (ceny RCE na jutro ukazują się po południu)
    PLAN_TOMORROW_UNTIL_H = 23          # po 23:00 już nie wysyłamy (to nie jest „plan na jutro”, tylko spóźniona wiadomość)
    PLAN_TOMORROW_RETRY_S = 600.0       # nieudane przeliczenie planu ponawiamy co 10 minut, nie co tick

    async def _plan_tomorrow(self, now: datetime) -> None:
        """Po opublikowaniu cen na jutro: jedno krótkie zdanie z planu (ładowanie, sprzedaż, zysk, PV). Raz na dobę;
        plan jest przeliczany na świeżo, żeby zawierał ceny z jutra, a nie sprzed publikacji."""
        loc = dt_util.as_local(now)
        if (loc.hour, loc.minute) < self.PLAN_TOMORROW_FROM or loc.hour >= self.PLAN_TOMORROW_UNTIL_H:
            return
        if not ncfg.kind(self.notifier.cfg(), "plan_tomorrow").get("on"):
            return
        tomorrow = (loc + timedelta(days=1)).date()
        key = tomorrow.isoformat()
        if (self.rt.state.get("notify_once") or {}).get("plan_tomorrow") == key:
            return
        arr = (self.rt.optimizer._read_rce_arrays() or {}).get(key) or []  # noqa: SLF001
        if sum(1 for v in arr if isinstance(v, (int, float))) < self._rce_hours(tomorrow):
            return                                          # ceny jeszcze niepełne — spróbujemy przy następnym ticku
        ts = now.timestamp()
        if ts < self._pt_retry:
            return
        plan = await self.rt.refresh_plan(force=True)
        if not plan or plan.get("error") or not plan.get("proposals"):
            self._pt_retry = ts + self.PLAN_TOMORROW_RETRY_S
            return
        try:
            pv = self.rt.optimizer._read_pv_forecast_kwh("pv_forecast_tomorrow", "")  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pv = None
        info = tomorrowplan_mod.summarize(plan.get("proposals"), pv)
        try:       # taryfa dynamiczna: najtańsze i najdroższe godziny zakupu jutro (okno dla pralki, zmywarki, bojlera)
            if get_profile().mode == "dynamic":
                info["windows"] = pricewin_mod.windows_text(self.rt.optimizer.buy_hourly_for(tomorrow))
        except Exception:  # noqa: BLE001
            pass
        self._once("plan_tomorrow", key)
        _pm = tomorrowplan_mod.message(info)
        await self.notifier.send("plan_tomorrow", f"🗓 EMS: plan na jutro ({tomorrow:%d.%m})", _pm, level="info", short=short_of(_pm))

    async def _pv_caution(self, now: datetime) -> None:
        """Rano: jeśli oceny dobowe wskazują stale zawyżoną (albo zaniżoną) prognozę PV, powiadamia o propozycji zmiany ostrożności.
        Raz na tydzień dla tej samej propozycji; zmiany i tak nie robi — zatwierdza ją użytkownik w panelu."""
        loc = dt_util.as_local(now)
        if loc.hour < 9 or not ncfg.kind(self.notifier.cfg(), "pv_caution").get("on"):
            return
        prop = self.rt.pv_caution().get("proposal")
        if not prop:
            return
        iso = loc.isocalendar()
        if not self._once("pv_caution", f"{iso[0]}-W{iso[1]:02d}:{prop['dir']}:{prop['to']:.0f}"):
            return
        await self.notifier.send("pv_caution", "☀️ EMS: propozycja zmiany ostrożności prognozy PV",
                                 prop["text"] + " Zatwierdzisz to w panelu: Ustawienia → EMS → Porady do ustawień.", level="info",
                                 ask={"act": "pv_caution", "yes": "Zmień", "no": "Zostaw"})

    async def _bill_goal(self, now: datetime) -> None:
        """Rano: gdy ustawiono cel miesięczny i prognoza go przekracza (albo jest blisko), jedno ostrzeżenie na miesiąc i stan celu."""
        loc = dt_util.as_local(now)
        if loc.hour < 9 or not ncfg.kind(self.notifier.cfg(), "bill_goal").get("on"):
            return
        g = (self.rt.bill() or {}).get("goal")
        if not g or g.get("status") == "ok":
            return
        if not self._once("bill_goal", f"{loc:%Y-%m}:{g['status']}"):
            return
        await self.notifier.send("bill_goal", "💸 EMS: cel miesięczny", g["text"] + " Szacunek z bilansu z siecią, bez opłat stałych.", level="info")

    async def _fleet(self, now: datetime) -> None:
        """Flota: alarmy z fleet.evaluate; jedno powiadomienie na dobę dla danego zestawu alarmów."""
        if not (self.rt.state.get("fleet") or {}).get("inverters") and not (self.rt.state.get("fleet") or {}).get("batteries"):
            return
        if not ncfg.kind(self.notifier.cfg(), "fleet_alert").get("on"):
            return
        try:
            issues = self.rt.fleet_get().get("issues") or []
        except Exception:  # noqa: BLE001
            return
        if not issues:
            return
        loc = dt_util.as_local(now)
        token = f"{loc.date().isoformat()}:" + ",".join(sorted(i["id"] for i in issues))
        if not self._once("fleet", token):
            return
        await self.notifier.send("fleet_alert", "🏭 EMS: falowniki — alarm", "\n".join("• " + i["text"] for i in issues[:8]), level="warn")

    @staticmethod
    def drift_text(days: list, last: int = 5, need: int = 4, tol: float = 0.25) -> str | None:
        """Z ostatnich `last` dób z danymi: ile razy prognoza PV / zużycia domu była o >tol za wysoka lub za niska (zawsze w tę samą stronę)."""
        msgs = []
        for fc, act, name in (("pv_fc", "pv_act", "PV"), ("load_fc", "load_act", "zużycia domu")):
            rat = []
            for r in days:
                f, a = r.get(fc), r.get(act)
                if isinstance(f, (int, float)) and isinstance(a, (int, float)) and a > 0.5 and f > 0.5:
                    rat.append(f / a)
            rat = rat[-last:]
            if len(rat) < need:
                continue
            hi = sum(1 for x in rat if x > 1 + tol)
            lo = sum(1 for x in rat if x < 1 - tol)
            if hi >= need:
                msgs.append(f"prognoza {name} była za wysoka w {hi} z {len(rat)} ostatnich dób")
            elif lo >= need:
                msgs.append(f"prognoza {name} była za niska w {lo} z {len(rat)} ostatnich dób")
        j = "; ".join(msgs)
        return j[0].upper() + j[1:] + "." if msgs else None

    async def _forecast_drift(self, now: datetime) -> None:
        """Rano: prognozy PV / domu stale rozjechane z rzeczywistością (o >25% w tę samą stronę w co najmniej 4 z 5 dób). Raz na tydzień."""
        loc = dt_util.as_local(now)
        if loc.hour < 9 or not ncfg.kind(self.notifier.cfg(), "forecast_drift").get("on"):
            return
        ac = self.rt.insights.accuracy(getattr(self.rt.coordinator, "load_forecast", None), loc.date(), 7)
        txt = self.drift_text(ac.get("days") or [])
        if not txt:
            return
        iso = loc.isocalendar()
        if not self._once("forecast_drift", f"{iso[0]}-W{iso[1]:02d}"):
            return
        await self.notifier.send("forecast_drift", "📉 EMS: prognozy stale się rozjeżdżają", txt + " Plan na to się dostosowuje, ale sprawdź w panelu: Ustawienia → Analizy i narzędzia → Trafność prognoz.", level="info")

    async def _sunny_day(self, now: datetime) -> None:
        """Wieczorem, po kilku pochmurnych dobach: jutro ma być słonecznie (sunny.py). Raz na dobę."""
        loc = dt_util.as_local(now)
        if loc.hour < 17 or not ncfg.kind(self.notifier.cfg(), "sunny_day").get("on"):
            return
        try:
            daily = {k: v.get("pv") for k, v in self.rt.insights.counters.items() if isinstance(v, dict)}
            fc = self.rt.optimizer._read_pv_forecast_kwh("pv_forecast_tomorrow", "")  # noqa: SLF001
        except Exception:  # noqa: BLE001
            return
        res = sunny_mod.evaluate(daily, fc, loc.date())
        if not res or not self._once("sunny_day", loc.date().isoformat()):
            return
        await self.notifier.send("sunny_day", "☀️ EMS: jutro słonecznie", res["text"], level="info")

    async def _sensor_fault(self, now: datetime) -> None:
        """PV = 0 w słoneczny dzień albo SOC „zamarznięty” przy przepływie mocy (sensorfault.py); plan przestaje ufać korekcie PV na żywo."""
        rt = self.rt
        loc = dt_util.as_local(now)
        data = rt.coordinator.data or {}

        def num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        try:
            fc = rt.optimizer._read_pv_forecast_kwh("pv_forecast_today", "")  # noqa: SLF001
        except Exception:  # noqa: BLE001
            fc = None
        st = getattr(rt, "_sf_state", None)
        if st is None:
            st = rt._sf_state = sensorfault.new_state()  # noqa: SLF001
        faults = sensorfault.update(st, now.timestamp(), loc.hour, num(data.get("pv_power")), rt.soc(), num(data.get("battery_power")),
                                    num(fc))
        rt.sensor_faults = faults
        rt.insights.pv_live_off = sensorfault.pv_untrusted(faults)
        for f in faults:
            await self.notifier.send("sensor_fault", "⚠ EMS: podejrzany czujnik", f["text"], key=f"sf:{f['kind']}", level="warn")

    async def _health(self, now: datetime) -> None:
        if now.hour != 12:
            return
        try:
            from .const import CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH
            cap = float(self.rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
            s = self.rt.stats.summary(cap)
        except Exception:  # noqa: BLE001
            return
        trend = s.get("eff_trend_pp")
        thr = self._thr("battery_health") or 3.0
        if isinstance(trend, (int, float)) and trend <= -thr:
            await self.notifier.send("battery_health", "🔋 EMS: spadek sprawności baterii",
                                     f"Sprawność cyklu z 30 dni {s.get('eff_30d')}% wobec {s.get('eff_90d')}% z 90 dni ({trend:+.1f} pkt). "
                                     "To orientacyjny wskaźnik — sprawdź, czy nie zmieniło się coś w instalacji.", key="health")

    # --------------------------------------------------------- podsumowania
    async def _summaries(self, now: datetime) -> None:
        cfg = self.notifier.cfg()
        sch = cfg["sched"]
        loc = dt_util.as_local(now)
        hm = loc.strftime("%H:%M")
        sent = self.rt.state.setdefault("summary_sent", {})
        today = loc.date()
        if (not ncfg.kind(cfg, "summary_daily").get("on") and hm >= sch["daily"]["time"]
                and sent.get("daily_off_logged") != today.isoformat()):
            sent["daily_off_logged"] = today.isoformat()
            self.rt.log.add("notify", "Podsumowanie dnia jest wyłączone w konfiguratorze powiadomień (Ustawienia → Powiadomienia) — nie wysłano.", "info")
        if ncfg.kind(cfg, "summary_daily").get("on") and hm >= sch["daily"]["time"] and sent.get("daily") != today.isoformat():
            sent["daily"] = today.isoformat()
            self.rt._save_state()  # noqa: SLF001
            await self.notifier.send("summary_daily", f"📅 EMS: podsumowanie dnia {today:%d.%m}", self._summary_body("day", today), level="info",
                                     short=self._summary_short("day", today))
        if (ncfg.kind(cfg, "summary_weekly").get("on") and loc.weekday() == sch["weekly"]["weekday"]
                and hm >= sch["weekly"]["time"] and sent.get("weekly") != today.isoformat()):
            sent["weekly"] = today.isoformat()
            self.rt._save_state()  # noqa: SLF001
            await self.notifier.send("summary_weekly", "🗓 EMS: podsumowanie tygodnia", self._summary_body("week", today), level="info",
                                     short=self._summary_short("week", today))

    def _summary_short(self, kind: str, day) -> str | None:
        """Jedna linia na telefon: bilans, PV i zużycie domu (dla dnia także SOC min–max). Błąd liczenia → None (idzie pełna treść)."""
        try:
            from . import report as report_mod
            rt = self.rt
            start = day - timedelta(days=6) if kind == "week" else day
            t = report_mod.period_totals(rt.ledger, rt.stats, start, day)
            if not t.get("days"):
                return None
            parts = [f"Bilans {t['net']:+.2f} zł".replace(".", ",")]
            for lab, k in (("PV", "pv_kwh"), ("Dom", "load_kwh")):
                if isinstance(t.get(k), (int, float)):
                    parts.append(f"{lab} {t[k]:.1f} kWh".replace(".", ","))
            sd = rt.state.get("soc_day") or {}
            if kind == "day" and sd.get("date") == day.isoformat():
                parts.append(f"SOC {float(sd['min']):.0f}–{float(sd['max']):.0f}%")
            return " · ".join(parts)
        except Exception:  # noqa: BLE001
            return None

    def _summary_body(self, kind: str, day) -> str:
        """Treść podsumowania; błąd w liczeniu nie może zgubić całej wiadomości (znacznik „wysłano” jest już ustawiony)."""
        try:
            text = self.rt.summary_text(kind, day)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS: podsumowanie (%s) — błąd liczenia: %s", kind, err, exc_info=True)
            self.rt.log.add("notify", f"Podsumowanie ({kind}): nie udało się policzyć szczegółów — {err}", "error")
            return f"Nie udało się policzyć szczegółów podsumowania ({err}). Sprawdź dziennik EMS."
        return text or "Brak danych do podsumowania za ten okres."


def short_of(message: str) -> str | None:
    """Pierwsza linia albo pierwsze zdanie długiego komunikatu; krótkie zostają bez skracania (None)."""
    m = str(message or "").strip()
    if "\n" in m:
        return m.split("\n", 1)[0].strip()
    if len(m) > 150:
        for x in re.finditer(r"(?<!\bok)(?<!\bnp)(?<!\btj)(?<!\bśr)(?<!\bszac)(?<!\bca)[.!?](?:\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9])|$)", m):
            if 12 <= x.start() <= 160:
                return m[: x.start() + 1]
    return None


_DNI_DOP = ("poniedziałku", "wtorku", "środy", "czwartku", "piątku", "soboty", "niedzieli")
_DNI_MIA = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")


def _day_phrase(t: datetime, now: datetime, today: str = "", nom: bool = False) -> str:
    """„” dla dzisiaj (albo today), „jutra ” / „jutro ”, a dalej nazwa dnia — żeby „do 06:00” nie wyglądało jak godzina z przeszłości."""
    off = (dt_util.as_local(t).date() - dt_util.as_local(now).date()).days
    if off <= 0:
        return today
    if off == 1:
        return "jutro " if nom else "jutra "
    d = dt_util.as_local(t).weekday()
    return (_DNI_MIA[d] if nom else _DNI_DOP[d]) + " "


def _pl(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def _spans(hours: list[int]) -> str:
    """[1,2,3,7] → „01–04, 07–08”."""
    out: list[str] = []
    start = prev = None
    for h in sorted(hours):
        if start is None:
            start = prev = h
        elif h == prev + 1:
            prev = h
        else:
            out.append(f"{start:02d}–{prev + 1:02d}")
            start = prev = h
    if start is not None:
        out.append(f"{start:02d}–{prev + 1:02d}")
    return ", ".join(out)
