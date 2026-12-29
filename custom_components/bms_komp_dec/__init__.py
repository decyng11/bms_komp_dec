"""DecSpec EMS integration."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.util import dt as dt_util

from .automation import async_auto_apply, async_daily_suggest, async_enable_sets, async_undo_auto_apply, apply_times
from . import fleet as fleet_mod
from .const import DOMAIN, PLATFORMS, SCHEDULER_DEFAULTS, VERSION
from .coordinator import BmsCoordinator
from .direct import async_setup_inverter_entry, async_unload_inverter_entry, is_inverter_entry
from .health import health_check
from .helpers import UID_PREFIX, entry_settings, flush_stores, number_value, switch_on
from . import inbox
from . import outagelog
from . import notify_cfg as ncfg
from . import devices as devmod
from . import pge_ws
from . import voice
from .access import is_admin_context
from .osdlink import async_forget as async_forget_osd
from .pgelink import async_forget as async_forget_pge
from .runtime import SCHEDULE_RULES, BmsRuntime
from .scheduler import ScheduleOptimizer
from .tariff import make_profile, profile_from_config, set_profile

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).parent / "frontend"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)  # konfiguracja tylko z interfejsu
_JS_URL = f"/{DOMAIN}/bms-panel.js"
_VENDOR_FILES = ("chart.umd.min.js", "chartjs-adapter-date-fns.bundle.min.js")
# moduły karty ładowane na żądanie przez bms-panel.js (Diagnostyka, dodatki: plan 24 h / raport / kreator, Energia)
_MODULE_FILES = ("bms-diag.js", "bms-extras.js", "bms-devices.js", "bms-energy.js", "bms-more.js", "bms-bat.js")
_SERVICES = (
    "test_schedule", "suggest_schedule", "apply_schedule_times", "undo_auto_apply", "auto_apply_now",
    "watch_write", "watch_status", "watch_clear", "health_check", "monthly_report", "get_plan",
    "diag_store_get_all", "diag_store_set", "diag_store_delete",
    "notify_settings_get", "notify_settings_set", "notify_test", "inbox_action", "log_clear", "devices_get", "devices_set", "devices_discover", "insights_get", "pv_chart_get", "self_test", "diagnostic_report",
    "override_set", "override_clear", "week_rule_set", "week_rule_delete", "plan_pause_set", "plan_pause_clear", "quick_set", "quick_clear", "analysis_get", "analysis_set", "control_test", "settings_log_get",
    "profiles_get", "profile_apply", "profile_revert", "profile_save", "profile_delete", "profile_schedule", "profile_schedule_clear", "pv_caution_apply", "pv_caution_revert", "pv_caution_dismiss", "advice_apply", "advice_revert", "settings_export", "settings_import",
    "grid_outage_test", "expand_estimate", "fleet_get", "fleet_set", "fleet_discover", "inverters_scan", "inverters_probe", "inverters_add", "inverters_edit", "inverters_remove", "inverters_trial", "batteries", "energybill_get", "energybill_set", "energybill_reading", "energybill_backfill", "energybill_invoice", "forecast_scorecard",
    "outage_watch_get", "outage_watch_set", "outage_decision", "inverter_watch_get", "inverter_watch_decide", "solar_sense_get", "solar_sense_set", "backup_info", "backup_make", "backup_check", "backup_restore", "blackbox_get", "blackbox_action", "records_get", "cloud_get", "cloud_pair", "cloud_unpair", "cloud_update", "outage_log_get", "day_history_get", "energy_dash_get", "warranty_set", "voice_set",
)
_SUGGEST_HOUR = 16   # RCE na jutro jest publikowane po południu — wcześniej propozycja bazowała na starych danych


# --------------------------------------------------------------- helpers
def _get_coordinator(hass: HomeAssistant) -> BmsCoordinator | None:
    for value in (hass.data.get(DOMAIN) or {}).values():
        if isinstance(value, BmsCoordinator):
            return value
    return None


def _get_runtime(hass: HomeAssistant) -> BmsRuntime | None:
    coordinator = _get_coordinator(hass)
    return getattr(coordinator, "runtime", None) if coordinator else None


def _get_optimizer(hass: HomeAssistant) -> ScheduleOptimizer | None:
    for key, value in (hass.data.get(DOMAIN) or {}).items():
        if isinstance(value, ScheduleOptimizer):
            return value
    return None


_REMOVED_KEYS = ("storm_mode", "storm_mode_hours")        # encje usuniętych funkcji (tryb burzowy) — sprzątane przy starcie


def _cleanup_legacy_entities(hass: HomeAssistant) -> None:
    ent_reg = er.async_get(hass)
    removed = 0
    # falowniki dodane bezpośrednio mają tę samą platformę (DOMAIN), ale ich encje nie należą do EMS — nie ruszać
    direct_ids = {e.entry_id for e in hass.config_entries.async_entries(DOMAIN) if is_inverter_entry(e)}
    for entity in list(ent_reg.entities.values()):
        if entity.platform != DOMAIN:
            continue
        if str(entity.unique_id).startswith(UID_PREFIX) and str(entity.unique_id)[len(UID_PREFIX):] not in _REMOVED_KEYS:
            continue
        if getattr(entity, "config_entry_id", None) in direct_ids:
            continue
        try:
            ent_reg.async_remove(entity.entity_id)
            removed += 1
        except Exception:  # noqa: BLE001
            pass
    if removed:
        _LOGGER.warning("EMS: usunięto %d starych encji", removed)


# --------------------------------------------------------------- frontend
async def _async_register_frontend(hass: HomeAssistant) -> None:
    flag = f"{DOMAIN}_frontend_registered"
    if hass.data.get(flag):
        return
    hass.data[flag] = True   # ustawiane od razu — blokuje podwójną rejestrację przy wyścigu async_setup/entry
    js_path = _FRONTEND_DIR / "bms-panel.js"
    try:
        mtime = int((await hass.async_add_executor_job(js_path.stat)).st_mtime)
    except Exception:  # noqa: BLE001
        _LOGGER.warning("EMS: brak pliku %s", js_path)
        mtime = 0
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(_JS_URL, str(js_path), cache_headers=False)]
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS: rejestracja %s nie powiodła się: %s", _JS_URL, err)
    for fname in _MODULE_FILES:
        mpath = _FRONTEND_DIR / fname
        try:
            if not await hass.async_add_executor_job(mpath.is_file):
                _LOGGER.warning("EMS: brak pliku modułu karty %s — odpowiednia zakładka nie będzie działać", fname)
                continue
            await hass.http.async_register_static_paths(
                [StaticPathConfig(f"/{DOMAIN}/{fname}", str(mpath), cache_headers=False)]
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS: rejestracja modułu %s nie powiodła się: %s", fname, err)
    # Chart.js z kopii dostarczonej z integracją (frontend/vendor) — panel nie pobiera niczego z internetu
    for fname in _VENDOR_FILES:
        vpath = _FRONTEND_DIR / "vendor" / fname
        try:
            if not await hass.async_add_executor_job(vpath.is_file):
                continue
            await hass.http.async_register_static_paths(
                [StaticPathConfig(f"/{DOMAIN}/vendor/{fname}", str(vpath), cache_headers=True)]
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: lokalny plik %s niedostępny: %s", fname, err)
    url = f"{_JS_URL}?v={VERSION}.{mtime}"
    add_extra_js_url(hass, url)
    if hass.is_running:
        await _async_ensure_lovelace_resource(hass, url)
    else:
        async def _on_started(_event) -> None:
            await _async_ensure_lovelace_resource(hass, url)

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started)


def _is_bms_card_url(url: Any) -> bool:
    """Czy adres wygląda na plik karty EMS (np. stara ręczna kopia /local/bms-panel-final.js)."""
    path = str(url or "").split("?")[0].lower()
    return "bms-panel" in path or "bms_panel" in path


async def _async_ensure_lovelace_resource(hass: HomeAssistant, url: str) -> None:
    """Rejestruje kartę jako zasób dashboardu (typ module), jeśli dashboardy są w trybie storage.

    Zasoby są ładowane PRZED renderem widoków, więc karta nie trafia na moment, gdy
    'bms-panel-card' jeszcze nie jest zdefiniowany (losowy 'Błąd konfiguracji' po starcie).
    W trybie YAML lub przy innej wersji HA zostaje add_extra_js_url.

    Adres zasobu niesie numer wersji — tylko dzięki temu przeglądarka, aplikacja i ewentualny proxy (np. Cloudflare)
    nie podają starej kopii pliku. Dlatego nieudana aktualizacja i drugi, stary egzemplarz karty są zgłaszane
    jako OSTRZEŻENIA w logu (wcześniej błędy były wyciszone)."""
    try:
        ll = hass.data.get("lovelace")
        resources = getattr(ll, "resources", None)
        if resources is None and isinstance(ll, dict):
            resources = ll.get("resources")
        if resources is None or not hasattr(resources, "async_create_item"):
            _LOGGER.info("EMS: zasoby dashboardu nie są w trybie storage (YAML?) — karta ładuje się przez add_extra_js_url; "
                         "jeśli zasób dodałeś ręcznie, ustaw w nim adres %s", url)
            return
        if not getattr(resources, "loaded", True):
            await resources.async_load()
            resources.loaded = True
        items = [it for it in resources.async_items() if isinstance(it, dict)]
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS: nie udało się odczytać zasobów dashboardu: %s", err, exc_info=True)
        return

    ours = [it for it in items if str(it.get("url", "")).split("?")[0] == _JS_URL]
    # drugi, stary egzemplarz karty: kto załaduje się pierwszy, ten definiuje kartę, a reszta jest po cichu ignorowana
    for it in items:
        other = str(it.get("url", ""))
        if other.split("?")[0] != _JS_URL and _is_bms_card_url(other):
            _LOGGER.warning(
                "EMS: na liście zasobów dashboardu jest jeszcze jeden egzemplarz karty: %s. Jeśli to stary plik, może "
                "przesłaniać nową wersję (pierwszy załadowany wygrywa, kolejne są ignorowane). Usuń go: Ustawienia → "
                "Pulpity → ⋮ → Zasoby.", other)
    for dup in ours[1:]:
        _LOGGER.warning("EMS: zasób karty %s występuje na liście więcej niż raz — zostaw jeden wpis.", dup.get("url"))

    try:
        if ours:
            item = ours[0]
            old = item.get("url")
            if old != url:
                await resources.async_update_item(item["id"], {"res_type": "module", "url": url})
                _LOGGER.info("EMS: zaktualizowano zasób dashboardu %s → %s", old, url)
            return
        await resources.async_create_item({"res_type": "module", "url": url})
        _LOGGER.info("EMS: dodano zasób dashboardu %s", url)
    except Exception as err:  # noqa: BLE001
        current = ours[0].get("url") if ours else "(brak wpisu)"
        _LOGGER.warning(
            "EMS: nie udało się ustawić zasobu dashboardu na %s (obecnie: %s): %s. Przeglądarka może dostawać starą kopię "
            "karty — ustaw adres ręcznie: Ustawienia → Pulpity → ⋮ → Zasoby.", url, current, err, exc_info=True)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    await _async_register_frontend(hass)
    return True


# ------------------------------------------------------------------ services
async def _require_admin(hass: HomeAssistant, call: ServiceCall) -> None:
    """Usługi z danymi Diagnostyki / kontroli zapisu: tylko administrator (automatyzacje i skrypty — bez użytkownika — przechodzą)."""
    uid = call.context.user_id
    if uid is None:
        return
    user = await hass.auth.async_get_user(uid)
    if user is None or not user.is_admin:
        raise Unauthorized(context=call.context, permission="admin")


def _year_month(year: Any, month: Any) -> tuple[int | None, int | None]:
    """Rok i miesiąc z wywołania usługi: oba albo żadne; poza 2000–2100 / 1–12 → czytelny błąd zamiast wyjątku z kalendarza."""
    if year in (None, "") and month in (None, ""):
        return None, None
    try:
        y, m = int(year), int(month)
    except (TypeError, ValueError, OverflowError) as err:
        raise HomeAssistantError("rok i miesiąc muszą być liczbami całkowitymi (podaj oba albo żadnego)") from err
    if not (2000 <= y <= 2100 and 1 <= m <= 12):
        raise HomeAssistantError("rok musi być z zakresu 2000–2100, a miesiąc 1–12")
    return y, m


def _bounded_int(value: Any, default: int, lo: int, hi: int) -> int:
    """Liczba całkowita z wywołania usługi w zakresie lo–hi; śmieci (tekst, NaN, inf, lista) → wartość domyślna."""
    try:
        if isinstance(value, bool) or value is None or value == "":
            return default
        v = float(value)
        if v != v or v in (float("inf"), float("-inf")):
            return default
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError, OverflowError):
        return default


def _as_bool(value: Any) -> bool | None:
    """None = nie podano; napisy „false”/„0”/„off”/„nie” to fałsz (samo bool(\"false\") dałoby prawdę)."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "off", "no", "nie", "n")
    return bool(value)


def _need_runtime(hass: HomeAssistant) -> BmsRuntime:
    rt = _get_runtime(hass)
    if rt is None:
        raise HomeAssistantError("DecSpec EMS nie jest jeszcze uruchomiony")
    return rt


def _register_services(hass: HomeAssistant) -> None:
    async def handle_test(call):
        await _require_admin(hass, call)
        runtime = _get_runtime(hass)
        if runtime is None:
            return {"error": "runtime not ready"}
        return await runtime.process_rules(dt_util.now(), dry_run=True)

    async def handle_suggest(call):
        opt = _get_optimizer(hass)
        if not opt:
            return {"error": "optimizer not ready"}
        return await opt.suggest()

    async def handle_apply(call):
        await _require_admin(hass, call)           # zapis godzin sterujących falownikiem — tylko administrator
        times = call.data.get("times") or {}
        applied, skipped = await apply_times(hass, times)
        runtime = _get_runtime(hass)
        enabled: list[str] = []
        if runtime and applied:
            runtime.log.add("schedule", f"Ręcznie zastosowano {applied} godzin(y) z propozycji", "ok")
            enabled = await async_enable_sets(runtime, hass, set(times))
        return {"applied": applied, "skipped": skipped, "enabled_sets": enabled}

    async def handle_undo(call):
        await _require_admin(hass, call)
        runtime = _get_runtime(hass)
        if runtime is None:
            return {"error": "runtime not ready"}
        return await async_undo_auto_apply(runtime, hass)

    async def handle_auto_now(call):
        await _require_admin(hass, call)
        runtime, opt = _get_runtime(hass), _get_optimizer(hass)
        if runtime is None or opt is None:
            return {"error": "not ready"}
        result = await opt.suggest()
        if result.get("error"):
            return {"error": result["error"]}
        return await async_auto_apply(runtime, hass, result, dry_run=_as_bool(call.data.get("dry_run")))

    # --- kontrola wartości po zapisie (zamiast sprawdzania tylko przy otwartej karcie)
    async def handle_watch_write(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            item = rt.watch.add(
                call.data.get("entity_id"), call.data.get("expected"), call.data.get("label"),
                call.data.get("tolerance"), call.data.get("previous"), call.data.get("source") or "karta")
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {"item": item}

    async def handle_watch_status(call):
        await _require_admin(hass, call)
        return {"items": _need_runtime(hass).watch.list()}

    async def handle_watch_clear(call):
        await _require_admin(hass, call)
        return {"cleared": _need_runtime(hass).watch.clear(call.data.get("id"))}

    async def handle_health(call):
        await _require_admin(hass, call)
        return health_check(_need_runtime(hass))

    async def handle_report(call):
        rt = _need_runtime(hass)
        year, month = _year_month(call.data.get("year"), call.data.get("month"))
        return rt.monthly_report(year, month)

    async def handle_fleet_get(call):
        rt = _need_runtime(hass)
        res = rt.fleet_get()
        res["compare"] = await rt.fleet_compare(dt_util.now())
        try:
            await _require_admin(hass, call)
            res["connections"] = {i["id"]: rt.inverters.connection(i) for i in res["config"]["inverters"]}      # adresy tylko dla administratora
        except Unauthorized:
            pass
        return res

    async def handle_inverters_scan(call):
        await _require_admin(hass, call)
        return await _need_runtime(hass).inverters.scan(cloud=bool(call.data.get("cloud")))

    async def handle_inverters_probe(call):
        await _require_admin(hass, call)
        return await _need_runtime(hass).inverters.probe(dict(call.data))

    async def handle_inverters_add(call):
        await _require_admin(hass, call)
        return await _need_runtime(hass).inverters.add(dict(call.data))

    async def handle_inverters_edit(call):
        await _require_admin(hass, call)
        return await _need_runtime(hass).inverters.edit(dict(call.data))

    async def handle_inverters_remove(call):
        await _require_admin(hass, call)
        return await _need_runtime(hass).inverters.remove(str(call.data.get("id") or ""))

    async def handle_inverters_trial(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            rt.fleet_trial.set(dict(call.data))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {"ok": True}

    async def handle_batteries(call):
        data = dict(call.data)
        if data.get("op", "live") not in ("live", "history"):
            await _require_admin(hass, call)
        try:
            return await _need_runtime(hass).batteries.op(data)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_fleet_discover(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from .discover import async_fleet_discover
        return await async_fleet_discover(hass, rt.fleet_cfg()[0])

    async def handle_fleet_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        cfg = rt.fleet_set(call.data.get("fleet"))
        rt.log.add("system", f"Zapisano konfigurację floty (zestawy: {len(cfg['clusters'])}, falowniki: {len(cfg['inverters'])}, baterie: {len(cfg['batteries'])})", "ok")
        return rt.fleet_get()

    async def handle_outage_test(call):
        rt = _need_runtime(hass)
        return rt.grid_outage_test()

    async def handle_expand(call):
        rt = _need_runtime(hass)
        return rt.expand_estimate({k: call.data.get(k) for k in ("batt_kwh", "batt_cost_per_kwh", "pv_kwp", "pv_now_kwp", "pv_cost_per_kwp", "days")})

    async def handle_plan(call):
        rt = _need_runtime(hass)
        plan = await rt.refresh_plan(force=_as_bool(call.data.get("force")) is True)   # zakładka Zysk woła to dla każdego widza
        return {"plan": plan}

    # --- magazyn Diagnostyki w HA (dziennik zmian, kopie, profile) — tylko administrator
    async def handle_diag_get_all(call):
        await _require_admin(hass, call)
        return {"data": _need_runtime(hass).diag_store.get_all()}

    async def handle_diag_set(call):
        await _require_admin(hass, call)
        try:
            return _need_runtime(hass).diag_store.set(str(call.data.get("key") or ""), call.data.get("value"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_diag_delete(call):
        await _require_admin(hass, call)
        return {"deleted": _need_runtime(hass).diag_store.delete(str(call.data.get("key") or ""))}

    # --- konfigurator powiadomień (Diagnostyka → Powiadomienia) — tylko administrator
    async def handle_notify_get(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        return {"settings": rt.monitor.notifier.cfg(), "catalog": ncfg.catalog_payload(), "cooldowns": list(ncfg.COOLDOWNS),
                "groups": list(ncfg.GROUPS), "notify_service": ncfg.service(rt),
                "option_service": rt.cfg.get("notify_service") or None, "services": ncfg.phone_services(hass),
                "enabled": switch_on(hass, "notifications_enabled", True)}

    async def handle_notify_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        raw = call.data.get("settings")
        if not isinstance(raw, dict):
            raise HomeAssistantError("settings: oczekiwano obiektu z ustawieniami powiadomień")
        old = rt.monitor.notifier.cfg().get("notify_service", "")
        phone = (raw["notify_service"] or "") if "notify_service" in raw else old      # brak pola (starsza karta) = bez zmian
        if phone and phone != old and phone not in ncfg.phone_services(hass):
            raise HomeAssistantError("Wybrana usługa powiadomień nie istnieje w Home Assistant.")
        eff = ncfg.effective({**raw, "notify_service": phone})
        rt.state["notify_cfg"] = eff
        rt._save_state()  # noqa: SLF001
        on = sum(1 for k in eff["kinds"].values() if k.get("on"))
        rt.log.add("notify", f"Zmieniono ustawienia powiadomień (włączone: {on} z {len(eff['kinds'])})", "ok")
        return {"settings": eff}

    async def handle_inbox(call):
        rt = _need_runtime(hass)
        if str(call.data.get("action") or "") == "reject":
            await _require_admin(hass, call)       # odrzucenie propozycji planera; czytanie i usuwanie powiadomień — każdy
        try:
            res = inbox.act(rt.state, str(call.data.get("action") or ""), ident=call.data.get("id"),
                            key=call.data.get("key"), proposed=call.data.get("proposed"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        act = call.data.get("action")
        if act == "reject":
            rt.log.add("schedule", f"Odrzucono propozycję {call.data.get('key')} → {call.data.get('proposed')}", "info")
        rt._save_state()  # noqa: SLF001
        return res

    async def handle_notify_test(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        svc = ncfg.service(rt)
        await rt.monitor.notifier.send("test", "✅ EMS: powiadomienie testowe",
                                       "Jeśli to widzisz na telefonie, powiadomienia działają.", key=f"test:{dt_util.now().timestamp()}",
                                       level="info", force=True)
        return {"notify_service": svc, "phone": bool(svc), "enabled": switch_on(hass, "notifications_enabled", True)}

    # --- urządzenia (zakładka „Urządzenia”): odczyt dla każdego, zapis tylko administrator
    async def handle_devices_get(call):
        rt = _need_runtime(hass)
        dm = rt.devices
        lf = getattr(rt.coordinator, "load_forecast", None)
        house = dict(getattr(lf, "days", {}) or {})
        out = {"categories": devmod.category_payload(), "groups": list(devmod.GROUPS), "drivers": list(devmod.DRIVERS),
               "devices": dm.devices, "live": dm.live(), "summary": dm.summary(house),
               "flex_plan": dm.flex_plan((rt.plan() or {}).get("curve")),
               "unknown": dm.unknown_load(getattr(lf, "profiles", {}) or {}, house) if lf else None,
               "forecast_split": ((rt.coordinator.data or {}).get("load_forecast") or {}).get("forecast_split"),
               "house_daily": {k: round(v, 2) for k, v in house.items()},
               "max_devices": devmod.MAX_DEVICES, "control": rt.dev_ctl.status()}
        if _as_bool(call.data.get("history")):
            out["history"] = dm.history()
        return out

    async def handle_devices_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        items = call.data.get("devices")
        if not isinstance(items, list):
            raise HomeAssistantError("devices: oczekiwano listy urządzeń")
        saved = rt.devices.set_devices(items)
        rt.devices.state.pop("split_cache", None)
        rt.log.add("devices", f"Zapisano listę urządzeń ({len(saved)})", "ok")
        dropped = len([x for x in items if isinstance(x, dict)]) - len(saved)
        return {"devices": saved, "dropped": max(0, dropped)}

    # --- oszczędności i trafność prognoz (Zysk, Analizy i narzędzia): odczyt dla każdego
    async def handle_insights_get(call):
        rt = _need_runtime(hass)
        lf = getattr(rt.coordinator, "load_forecast", None)
        from .review import tally
        reviews = rt.day_reviews(14)
        return {"savings": rt.insights.savings(), "accuracy": rt.insights.accuracy(lf),
                "reviews": reviews, "reviews_tally": tally(reviews), "arb_proof": rt.arb_proof(14),
                "pv_caution": rt.pv_caution(), "bill": rt.bill(), "deeds": rt.deeds_summary(), "advice": rt.advice(), "advice_done": rt.advice_done(), "plan_story": rt.plan_story(), "wear_view": rt.wear_view(), "grid_watch": rt.grid_watch(), "pv_watch": rt.pv_watch(), "vt_watch": rt.vt_watch(), "yoy": rt.yoy_view(), "price_views": rt.price_views(),
                "pv_correction_on": switch_on(hass, "pv_forecast_correction", True), "cost_forecast": rt.cost_forecast(),
                "wear_cost": round(float(rt.optimizer.wear_cost()), 4) if hasattr(rt.optimizer, "wear_cost") else 0.0}

    async def handle_pv_chart_get(call):
        rt = _need_runtime(hass)
        return rt.pv_chart(str(call.data.get("mode") or "day"), call.data.get("date"), _bounded_int(call.data.get("days"), 7, 2, 90))

    async def handle_self_test(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from .selftest import run as selftest_run
        return await selftest_run(rt)

    async def handle_diagnostic_report(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from .diagnostics import async_build_report
        return await async_build_report(rt)

    async def handle_override_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        kind = str(call.data.get("kind") or "")
        now = dt_util.now()
        try:
            if call.data.get("start") or call.data.get("end"):
                st = dt_util.parse_datetime(str(call.data.get("start"))) if call.data.get("start") else now
                en = dt_util.parse_datetime(str(call.data.get("end")))
                if st is None or en is None:
                    raise ValueError("nieprawidłowy czas (oczekiwano RRRR-MM-DDTGG:MM)")
                st, en = dt_util.as_local(st).timestamp(), dt_util.as_local(en).timestamp()
            else:
                hours = float(call.data.get("hours") or 0)
                if hours <= 0:
                    raise ValueError("podaj liczbę godzin (hours) albo start i end")
                st, en = now.timestamp(), now.timestamp() + hours * 3600
            tgt = call.data.get("target")
            tgt = None if tgt in (None, "") else float(tgt)
            until = kind == "charge" and tgt is not None and bool(call.data.get("until_target"))
            if until and (mins := rt.charge_minutes(tgt)):          # duża bateria: limit czasu nie może uciąć ładowania przed celem
                en = max(en, st + min(47.0, mins / 60.0 * 1.3 + 1) * 3600)
            items = rt.override_add(kind, st, en, tgt, until_target=until)
        except (ValueError, TypeError) as err:
            raise HomeAssistantError(f"Nadpisanie: {err}") from err
        await rt.override_tick(now)
        return {"overrides": [dict(o, text=rt.override_text(o)) for o in items]}

    async def handle_week_rule_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        raw = {k: call.data.get(k) for k in ("id", "kind", "days", "start", "end", "target") if call.data.get(k) is not None}
        raw["on"] = bool(call.data.get("enabled", True))
        try:
            res = rt.week_rule_set(raw)
        except ValueError as err:
            raise HomeAssistantError(f"Reguła: {err}") from err
        await rt.override_tick(dt_util.now())
        return res

    async def handle_week_rule_delete(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        res = rt.week_rule_delete(str(call.data.get("id") or ""))
        await rt.override_tick(dt_util.now())
        return res

    # --- profile pracy: podgląd dla każdego, zastosowanie i cofnięcie tylko administrator
    async def handle_profiles_get(call):
        return _need_runtime(hass).profile_view()

    async def handle_profile_apply(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.apply_profile(str(call.data.get("id") or ""))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, **rt.profile_view()}

    async def handle_profile_revert(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.revert_profile()
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, **rt.profile_view()}

    # --- własne profile i profil z datami: tylko administrator
    async def handle_profile_save(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = rt.profile_save(call.data.get("name"), call.data.get("icon"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, **rt.profile_view()}

    async def handle_profile_delete(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = rt.profile_delete(call.data.get("id"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, **rt.profile_view()}

    async def handle_profile_schedule(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = rt.profile_schedule(call.data.get("id"), call.data.get("from"), call.data.get("to"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        await rt.profile_plan_tick(dt_util.now())           # plan zaczynający się dziś włącza się od razu, bez czekania na tick
        return {**res, **rt.profile_view()}

    async def handle_profile_schedule_clear(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.profile_schedule_clear()
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, **rt.profile_view()}

    # --- autokorekta ostrożności prognozy PV: propozycja widoczna dla każdego, zatwierdzenie / cofnięcie / uciszenie tylko administrator
    async def handle_pv_caution_apply(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.pv_caution_apply()
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, "pv_caution": rt.pv_caution()}

    async def handle_pv_caution_revert(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.pv_caution_revert()
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, "pv_caution": rt.pv_caution()}

    async def handle_log_clear(call):
        """Czyszczenie dziennika decyzji: `only` = "problems" (tylko ostrzeżenia i błędy) albo "all"."""
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        only = str(call.data.get("only") or "all")
        n = rt.log.clear(("warn", "error") if only == "problems" else None)
        return {"removed": n}

    async def handle_pv_caution_dismiss(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        res = rt.pv_caution_dismiss()
        return {**res, "pv_caution": rt.pv_caution()}

    async def handle_settings_export(call):
        await _require_admin(hass, call)
        return _need_runtime(hass).settings_export()

    async def handle_settings_import(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return await rt.settings_import(call.data.get("data"), bool(call.data.get("apply", False)))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_advice_apply(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.advice_apply(str(call.data.get("id") or ""))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, "advice": rt.advice(), "advice_done": rt.advice_done()}

    async def handle_advice_revert(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.advice_revert(str(call.data.get("id") or ""))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {**res, "advice": rt.advice(), "advice_done": rt.advice_done()}

    async def handle_override_clear(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        items = rt.override_remove(call.data.get("id") or None)
        await rt.override_tick(dt_util.now())
        return {"overrides": items}

    async def handle_plan_pause_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return rt.plan_pause_set(float(call.data.get("hours") or 0))
        except (ValueError, TypeError) as err:
            raise HomeAssistantError(f"Ignoruj plan: {err}") from err

    async def handle_plan_pause_clear(call):
        await _require_admin(hass, call)
        return _need_runtime(hass).plan_pause_clear()

    async def handle_quick_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return await rt.quick_set(str(call.data.get("kind") or ""), float(call.data.get("hours") or 0))
        except (ValueError, TypeError) as err:
            raise HomeAssistantError(f"Szybka akcja: {err}") from err

    async def handle_quick_clear(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return await rt.quick_clear(str(call.data.get("kind") or ""))
        except ValueError as err:
            raise HomeAssistantError(f"Szybka akcja: {err}") from err

    async def handle_analysis_get(call):
        rt = _need_runtime(hass)
        return rt.analysis_payload()

    async def handle_analysis_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        data = {k: call.data.get(k) for k in ("g11", "zone", "dyn_markup", "invest_pv", "invest_batt", "batt_zl_kwh") if k in call.data}
        rt.analysis_set(data)
        return rt.analysis_payload()

    async def handle_day_history_get(call):
        return _need_runtime(hass).day_history(call.data.get("date"))

    async def handle_energy_dash_get(call):
        return _need_runtime(hass).energy_dash(call.data.get("start"), call.data.get("end"), bool(call.data.get("series")))

    async def handle_outage_log_get(call):
        rt = _need_runtime(hass)
        active = tuple((rt.state.get(k) or {}).get("since") for k in ("grid_outage", "phase_loss"))
        return {"items": outagelog.view(rt.state, active)}

    async def handle_outage_watch_get(call):
        rt = _need_runtime(hass)
        return rt.outage_watch.view(dt_util.now())

    async def handle_outage_watch_set(call):
        await _require_admin(hass, call)           # włączenie wysyła lokalizację domu do geoportalu i operatora
        rt = _need_runtime(hass)
        data = {k: call.data[k] for k in ("enabled", "operator", "address") if k in call.data}
        if not data or not isinstance(data.get("enabled", True), bool) \
                or not all(isinstance(data.get(k, ""), str) for k in ("operator", "address")):
            raise HomeAssistantError("Wyłączenia: podaj enabled (tak/nie), operator albo address")
        try:
            rt.outage_watch.set_config(**data)
        except ValueError as err:
            raise HomeAssistantError(f"Wyłączenia: {err}") from err
        await rt.outage_watch.tick(dt_util.now())
        return rt.outage_watch.view(dt_util.now())

    async def handle_outage_decision(call):
        await _require_admin(hass, call)           # zgoda uruchamia ładowanie z sieci i blokadę sprzedaży
        rt = _need_runtime(hass)
        approve = call.data.get("approve")
        if not isinstance(approve, bool):
            raise HomeAssistantError("Wyłączenia: approve musi być tak/nie")
        try:
            rt.outage_watch.decide(str(call.data.get("key") or ""), approve)
        except ValueError as err:
            raise HomeAssistantError(f"Wyłączenia: {err}") from err
        await rt.outage_watch.tick(dt_util.now(), wait=False)
        return rt.outage_watch.view(dt_util.now())

    async def handle_inverter_watch_get(call):
        await _require_admin(hass, call)
        return _need_runtime(hass).inv_watch.view()

    async def handle_inverter_watch_decide(call):
        await _require_admin(hass, call)           # „Przywróć” zapisuje do falownika
        rt = _need_runtime(hass)
        restore = call.data.get("restore")
        if not isinstance(restore, bool):
            raise HomeAssistantError("restore musi być tak/nie")
        try:
            text = await rt.inv_watch.decide(restore)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return {"text": text, **rt.inv_watch.view()}

    async def handle_solar_get(call):
        return _need_runtime(hass).solar.view()

    async def handle_solar_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        if _as_bool(call.data.get("reset_map")):
            rt.solar.reset_map()
            rt.log.add("mode", "Mapa cieni: nauka od początku", "ok")
        data = {k: call.data[k] for k in ("radar", "shade_plan", "radar_plan", "tilt", "azimuth") if k in call.data}
        if data:
            rt.solar.set_cfg(data)
            rt._plan_ts = 0.0  # noqa: SLF001
            rt.log.add("mode", "Mapa cieni i radar chmur: zmieniono ustawienia", "ok")
            await rt.solar.tick(dt_util.now())
        return rt.solar.view()

    async def handle_backup_info(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        return {"parts": rt.backup.parts_view(), "last": rt.state.get("backup_last")}

    def _backup_parts(call) -> list[str]:
        parts = call.data.get("parts")
        if not isinstance(parts, list) or not all(isinstance(p, str) for p in parts):
            raise HomeAssistantError("parts: oczekiwano listy części kopii")
        return parts

    async def handle_backup_make(call):
        await _require_admin(hass, call)
        try:
            return await _need_runtime(hass).backup.make(_backup_parts(call))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_backup_check(call):
        await _require_admin(hass, call)
        try:
            return await _need_runtime(hass).backup.check(call.data.get("data"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_backup_restore(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            res = await rt.backup.restore(call.data.get("data"), _backup_parts(call))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        if res["reload"]:
            async def _finish() -> None:
                await asyncio.sleep(1)             # odpowiedź zdąży dojść do panelu, zanim integracja się przeładuje
                await rt.backup.finish(res)
            hass.async_create_task(_finish())
        return {k: res[k] for k in ("done", "notes", "reload")}

    async def handle_blackbox_get(call):
        await _require_admin(hass, call)
        return {"items": _need_runtime(hass).blackbox.view()}

    async def handle_blackbox_action(call):
        """action: save (zapisz teraz), export (plik dla serwisu), delete."""
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        act = call.data.get("action")
        if act == "save":
            rt.blackbox.trip("manual", "Zapis na żądanie", "Uruchomiony z panelu", manual=True)
        elif act == "delete":
            rt.blackbox.delete(call.data.get("id"))
        elif act == "export":
            try:
                return rt.blackbox.export(call.data.get("id"))
            except ValueError as err:
                raise HomeAssistantError(str(err)) from err
        else:
            raise HomeAssistantError("action: save, export albo delete")
        return {"items": rt.blackbox.view()}

    async def handle_cloud_get(call):
        await _require_admin(hass, call)
        from .cloud import async_get_link
        return (await async_get_link(hass)).view()

    async def _cloud(call, do):
        await _require_admin(hass, call)
        from .cloud import async_get_link
        try:
            return await do(await async_get_link(hass))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_cloud_pair(call):             # na zewnątrz nic nie wychodzi, dopóki ktoś nie wpisze kodu na swoim koncie
        return await _cloud(call, lambda link: link.pair(call.data.get("url"), call.data.get("name"), call.context.user_id))

    async def handle_cloud_unpair(call):
        return await _cloud(call, lambda link: link.unpair())

    async def handle_cloud_update(call):
        return await _cloud(call, lambda link: link.install())

    async def handle_records_get(call):
        return _need_runtime(hass).records()

    async def handle_warranty_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        data = {k: call.data[k] for k in ("since", "years", "cycles", "mwh") if k in call.data}
        if not data or not isinstance(data.get("since", ""), str):
            raise HomeAssistantError("Gwarancja: podaj since (data), years, cycles albo mwh")
        try:
            rt.warranty_set(data)
        except ValueError as err:
            raise HomeAssistantError(f"Gwarancja: {err}") from err
        return rt.warranty_view(dt_util.now())

    async def handle_voice_set(call):
        await _require_admin(hass, call)           # tworzy plik w katalogu konfiguracji Home Assistanta
        rt = _need_runtime(hass)
        enabled = call.data.get("enabled")
        if not isinstance(enabled, bool):
            raise HomeAssistantError("Pytania głosowe: enabled musi być tak/nie")
        return await rt.voice_set(enabled)

    async def handle_energybill_get(call):
        rt = _need_runtime(hass)
        res = rt.energybill_payload()
        if not await is_admin_context(hass, call.context):
            # dane z konta PGE i operatora (kwota, termin, licznik, pobrane faktury) tylko dla administratora
            res["pge"] = res["osd"] = None
            res["months"] = rt.energybill_months(dt_util.now(), meter=False)
            res["invoices"] = [i for i in res.get("invoices") or [] if i.get("src") != "pge"]
        try:
            res["compare"] = await rt.energybill_compare(res)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Rachunek: porównanie liczników: %s", err)
            res["compare"] = None
        return res

    async def handle_forecast_scorecard(call):
        rt = _need_runtime(hass)
        return rt.forecast_scorecard()

    async def handle_energybill_backfill(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return await rt.energybill_backfill(int(call.data.get("days") or 365))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(f"Rachunek: import historii nie powiódł się: {err}") from err

    async def handle_energybill_set(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        cfg = call.data.get("config")
        if not isinstance(cfg, dict):
            cfg = {k: v for k, v in call.data.items()}
        if not cfg:
            raise HomeAssistantError("Rachunek: brak ustawień (config)")
        return rt.energybill_set(cfg)

    async def handle_energybill_reading(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        try:
            return rt.energybill_reading(str(call.data.get("date") or ""), bool(call.data.get("remove", False)))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_energybill_invoice(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        data = {k: call.data.get(k) for k in ("from", "to", "import_kwh", "export_kwh")}
        try:
            return rt.energybill_invoice(data, bool(call.data.get("remove", False)))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_control_test(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from .ctltest import start as ctl_start
        return await ctl_start(rt)

    async def handle_settings_log_get(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from . import settings_log as sl
        return {"items": sl.items(rt.state, _bounded_int(call.data.get("limit"), 100, 1, 500))}

    async def handle_devices_discover(call):
        await _require_admin(hass, call)
        rt = _need_runtime(hass)
        from .discover import async_discover
        return await async_discover(hass, dict(rt.cfg or {}), list(rt.devices.devices))

    for name, handler, resp in (
        ("devices_get", handle_devices_get, SupportsResponse.ONLY),
        ("devices_discover", handle_devices_discover, SupportsResponse.ONLY),
        ("insights_get", handle_insights_get, SupportsResponse.ONLY),
        ("pv_chart_get", handle_pv_chart_get, SupportsResponse.ONLY),
        ("self_test", handle_self_test, SupportsResponse.ONLY),
        ("diagnostic_report", handle_diagnostic_report, SupportsResponse.ONLY),
        ("override_set", handle_override_set, SupportsResponse.OPTIONAL),
        ("override_clear", handle_override_clear, SupportsResponse.OPTIONAL),
        ("week_rule_set", handle_week_rule_set, SupportsResponse.OPTIONAL),
        ("week_rule_delete", handle_week_rule_delete, SupportsResponse.OPTIONAL),
        ("plan_pause_set", handle_plan_pause_set, SupportsResponse.OPTIONAL),
        ("plan_pause_clear", handle_plan_pause_clear, SupportsResponse.OPTIONAL),
        ("quick_set", handle_quick_set, SupportsResponse.OPTIONAL),
        ("quick_clear", handle_quick_clear, SupportsResponse.OPTIONAL),
        ("analysis_get", handle_analysis_get, SupportsResponse.ONLY),
        ("analysis_set", handle_analysis_set, SupportsResponse.OPTIONAL),
        ("outage_log_get", handle_outage_log_get, SupportsResponse.ONLY),
        ("day_history_get", handle_day_history_get, SupportsResponse.ONLY),
        ("energy_dash_get", handle_energy_dash_get, SupportsResponse.ONLY),
        ("outage_watch_get", handle_outage_watch_get, SupportsResponse.ONLY),
        ("outage_watch_set", handle_outage_watch_set, SupportsResponse.OPTIONAL),
        ("warranty_set", handle_warranty_set, SupportsResponse.OPTIONAL),
        ("voice_set", handle_voice_set, SupportsResponse.OPTIONAL),
        ("outage_decision", handle_outage_decision, SupportsResponse.OPTIONAL),
        ("solar_sense_get", handle_solar_get, SupportsResponse.ONLY),
        ("solar_sense_set", handle_solar_set, SupportsResponse.OPTIONAL),
        ("backup_info", handle_backup_info, SupportsResponse.ONLY),
        ("backup_make", handle_backup_make, SupportsResponse.ONLY),
        ("backup_check", handle_backup_check, SupportsResponse.ONLY),
        ("backup_restore", handle_backup_restore, SupportsResponse.OPTIONAL),
        ("blackbox_get", handle_blackbox_get, SupportsResponse.ONLY),
        ("blackbox_action", handle_blackbox_action, SupportsResponse.OPTIONAL),
        ("records_get", handle_records_get, SupportsResponse.ONLY),
        ("cloud_get", handle_cloud_get, SupportsResponse.ONLY),
        ("cloud_pair", handle_cloud_pair, SupportsResponse.OPTIONAL),
        ("cloud_unpair", handle_cloud_unpair, SupportsResponse.OPTIONAL),
        ("cloud_update", handle_cloud_update, SupportsResponse.OPTIONAL),
        ("inverter_watch_get", handle_inverter_watch_get, SupportsResponse.ONLY),
        ("inverter_watch_decide", handle_inverter_watch_decide, SupportsResponse.OPTIONAL),
        ("energybill_get", handle_energybill_get, SupportsResponse.ONLY),
        ("forecast_scorecard", handle_forecast_scorecard, SupportsResponse.ONLY),
        ("energybill_set", handle_energybill_set, SupportsResponse.ONLY),
        ("energybill_reading", handle_energybill_reading, SupportsResponse.ONLY),
        ("energybill_backfill", handle_energybill_backfill, SupportsResponse.ONLY),
        ("energybill_invoice", handle_energybill_invoice, SupportsResponse.ONLY),
        ("control_test", handle_control_test, SupportsResponse.OPTIONAL),
        ("settings_log_get", handle_settings_log_get, SupportsResponse.ONLY),
        ("profiles_get", handle_profiles_get, SupportsResponse.ONLY),
        ("profile_apply", handle_profile_apply, SupportsResponse.OPTIONAL),
        ("profile_revert", handle_profile_revert, SupportsResponse.OPTIONAL),
        ("profile_save", handle_profile_save, SupportsResponse.OPTIONAL),
        ("profile_delete", handle_profile_delete, SupportsResponse.OPTIONAL),
        ("profile_schedule", handle_profile_schedule, SupportsResponse.OPTIONAL),
        ("profile_schedule_clear", handle_profile_schedule_clear, SupportsResponse.OPTIONAL),
        ("pv_caution_apply", handle_pv_caution_apply, SupportsResponse.OPTIONAL),
        ("pv_caution_revert", handle_pv_caution_revert, SupportsResponse.OPTIONAL),
        ("pv_caution_dismiss", handle_pv_caution_dismiss, SupportsResponse.OPTIONAL),
        ("settings_export", handle_settings_export, SupportsResponse.ONLY),
        ("settings_import", handle_settings_import, SupportsResponse.OPTIONAL),
        ("advice_apply", handle_advice_apply, SupportsResponse.OPTIONAL),
        ("advice_revert", handle_advice_revert, SupportsResponse.OPTIONAL),
        ("devices_set", handle_devices_set, SupportsResponse.OPTIONAL),
        ("notify_settings_get", handle_notify_get, SupportsResponse.ONLY),
        ("notify_settings_set", handle_notify_set, SupportsResponse.OPTIONAL),
        ("notify_test", handle_notify_test, SupportsResponse.OPTIONAL),
        ("inbox_action", handle_inbox, SupportsResponse.OPTIONAL),
        ("log_clear", handle_log_clear, SupportsResponse.OPTIONAL),
        ("test_schedule", handle_test, SupportsResponse.OPTIONAL),
        ("suggest_schedule", handle_suggest, SupportsResponse.ONLY),
        ("apply_schedule_times", handle_apply, SupportsResponse.OPTIONAL),
        ("undo_auto_apply", handle_undo, SupportsResponse.OPTIONAL),
        ("auto_apply_now", handle_auto_now, SupportsResponse.OPTIONAL),
        ("watch_write", handle_watch_write, SupportsResponse.OPTIONAL),
        ("watch_status", handle_watch_status, SupportsResponse.ONLY),
        ("watch_clear", handle_watch_clear, SupportsResponse.OPTIONAL),
        ("health_check", handle_health, SupportsResponse.ONLY),
        ("monthly_report", handle_report, SupportsResponse.ONLY),
        ("grid_outage_test", handle_outage_test, SupportsResponse.ONLY),
        ("fleet_get", handle_fleet_get, SupportsResponse.ONLY),
        ("fleet_set", handle_fleet_set, SupportsResponse.OPTIONAL),
        ("fleet_discover", handle_fleet_discover, SupportsResponse.ONLY),
        ("inverters_scan", handle_inverters_scan, SupportsResponse.ONLY),
        ("inverters_probe", handle_inverters_probe, SupportsResponse.ONLY),
        ("batteries", handle_batteries, SupportsResponse.ONLY),
        ("inverters_add", handle_inverters_add, SupportsResponse.OPTIONAL),
        ("inverters_edit", handle_inverters_edit, SupportsResponse.OPTIONAL),
        ("inverters_remove", handle_inverters_remove, SupportsResponse.OPTIONAL),
        ("inverters_trial", handle_inverters_trial, SupportsResponse.OPTIONAL),
        ("expand_estimate", handle_expand, SupportsResponse.ONLY),
        ("get_plan", handle_plan, SupportsResponse.ONLY),
        ("diag_store_get_all", handle_diag_get_all, SupportsResponse.ONLY),
        ("diag_store_set", handle_diag_set, SupportsResponse.OPTIONAL),
        ("diag_store_delete", handle_diag_delete, SupportsResponse.OPTIONAL),
    ):
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(DOMAIN, name, handler, supports_response=resp)


# ------------------------------------------------------------------ entry
async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if is_inverter_entry(entry):                 # falownik dodany bezpośrednio (bez ha-solarman)
        return await async_setup_inverter_entry(hass, entry)
    if entry.title in ("EMS komp-dec", "BMS komp-dec"):          # nazwa sprzed 0.9.6.18; własnej nazwy użytkownika nie ruszamy
        hass.config_entries.async_update_entry(entry, title="DecSpec EMS")
    _cleanup_legacy_entities(hass)
    entry.async_on_unload(flush_stores)          # pierwszy na liście = wykonany ostatni, gdy nic już nie zmienia stanu

    coordinator = BmsCoordinator(hass, entry)
    await coordinator.load_forecast.async_load()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    merged_config = entry_settings(entry)
    for k, v in SCHEDULER_DEFAULTS.items():
        merged_config.setdefault(k, v)

    from . import tariff_presets as _tp
    _tp.apply_to_config(merged_config)     # gotowa taryfa: ceny z PSE bez ustawiania encji
    set_profile(profile_from_config(merged_config))      # okna szczytu taryfy (domyślnie G12w)
    optimizer = ScheduleOptimizer(hass, coordinator, merged_config)
    await optimizer.async_load()
    # taryfa dynamiczna (tryb „auto”/„dynamic”): okna szczytu z godzinowych cen zakupu, liczone osobno dla każdego dnia
    set_profile(make_profile(
        merged_config, prices_fn=optimizer.buy_hourly_for,
        eff_fn=lambda: min(1.0, max(0.5, number_value(hass, "cycle_efficiency", 90.0) / 100.0)),
        source=", ".join(optimizer._buy_entities()),  # noqa: SLF001
    ))
    hass.data[DOMAIN][f"{entry.entry_id}_optimizer"] = optimizer

    runtime = BmsRuntime(hass, coordinator, optimizer)
    await runtime.async_load()
    coordinator.runtime = runtime
    try:
        await runtime.voice_start()
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS pytania głosowe (start): %s", err)
    entry.async_on_unload(coordinator.async_add_listener(runtime.on_coordinator_update))
    entry.async_on_unload(runtime.async_shutdown)
    entry.async_on_unload(runtime.start_settings_log())
    entry.async_on_unload(runtime.phone_actions.start())
    entry.async_on_unload(runtime.inv_watch.start())

    await _async_register_frontend(hass)
    pge_ws.register(hass, _get_runtime)      # logowanie do PGE i operatora z panelu (websocket, nie usługa)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(runtime.batteries.shutdown)
    try:
        await runtime.batteries.start()
    except Exception as err:  # noqa: BLE001 — baterie BMS nie mogą zatrzymać EMS
        _LOGGER.error("EMS baterie BMS (start): %s", err, exc_info=True)

    async def tick(now: datetime) -> None:
        optimizer.refresh_preset_prices()      # nowe ceny gotowej taryfy od dnia, w którym zaczynają obowiązywać
        await runtime.tick(now)

    entry.async_on_unload(async_track_time_change(hass, tick, second=[0, 30]))

    async def grid_limit_tick(now: datetime) -> None:
        try:
            await runtime.grid_limiter.tick(now)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS ochrona przyłącza: %s", err, exc_info=True)

    entry.async_on_unload(async_track_time_interval(hass, grid_limit_tick, timedelta(seconds=10)))

    async def battery_hold_tick(now: datetime) -> None:
        try:
            await runtime.battery_hold.tick(now)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS wstrzymanie baterii: %s", err, exc_info=True)

    try:
        await runtime.battery_hold.restore_on_start()        # po restarcie puszczamy baterię; tick ewentualnie wstrzyma ją ponownie
    except Exception as err:  # noqa: BLE001
        _LOGGER.error("EMS wstrzymanie baterii (start): %s", err, exc_info=True)
    entry.async_on_unload(async_track_time_interval(hass, battery_hold_tick, timedelta(seconds=5)))
    entry.async_on_unload(runtime.battery_hold.restore_on_start)      # coroutine function: HA sam zaplanuje (lambda zwracająca Task psuła wyładowanie wpisu)

    _register_services(hass)

    try:
        from .cloud import async_get_link
        await async_get_link(hass)               # łącznik z chmurą: rusza tylko wtedy, gdy instalację połączono z kontem
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS chmura (start): %s", err)

    async def _reload_on_change(hass_: HomeAssistant, changed: ConfigEntry) -> None:
        await hass_.config_entries.async_reload(changed.entry_id)

    entry.async_on_unload(entry.add_update_listener(_reload_on_change))

    async def _daily_suggest(_now: datetime) -> None:
        try:
            await async_daily_suggest(runtime, hass, optimizer)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("EMS auto-suggest: %s", err, exc_info=True)

    entry.async_on_unload(
        async_track_time_change(hass, _daily_suggest, hour=_SUGGEST_HOUR, minute=0, second=0)
    )

    runtime.log.add("system", f"DecSpec EMS {VERSION} uruchomiony ({len(SCHEDULE_RULES)} reguł harmonogramu)")
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Usunięcie integracji kasuje zapisane logowanie do PGE — hasło nie może zostać na dysku po odinstalowaniu."""
    if not is_inverter_entry(entry):
        await async_forget_pge(hass)
        await async_forget_osd(hass)
        try:
            from .cloud import async_get_link
            await (await async_get_link(hass)).unpair()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS chmura: odłączanie: %s", err)
        try:                                                    # zdania Assist bez integracji nie mają czego obsłużyć
            await hass.async_add_executor_job(voice.remove_sentences, voice.sentences_path(hass))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: nie usunięto pliku zdań: %s", err)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if is_inverter_entry(entry):
        return await async_unload_inverter_entry(hass, entry)
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # wpis mógł się nie uruchomić (np. błąd przy starcie) — wtedy hass.data[DOMAIN] jeszcze nie istnieje
        store = hass.data.get(DOMAIN) or {}
        store.pop(entry.entry_id, None)
        store.pop(f"{entry.entry_id}_optimizer", None)
        set_profile(None)
        for svc in _SERVICES:
            hass.services.async_remove(DOMAIN, svc)
    return unloaded
