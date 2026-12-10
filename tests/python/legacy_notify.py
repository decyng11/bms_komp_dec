"""Testy logiki powiadomień sprawdzają zachowanie kodu, nie domyślne ustawienia: przywracamy dawne domyślne (wszystko, co
dziś ma inne ustawienie, było włączone i na telefon). Same nowe domyślne sprawdza test_notify_defaults.py."""
CHANGED = ("rce_missing buy_prices_missing pv_forecast_missing set_off weak_pv load_above night_draw device_hint device_anomaly "
           "device_shed battery_temp_low battery_health bill_goal drift sensor_fault grid_charge_target guard_action device_cycle "
           "rce_high rce_negative auto_apply profile_plan morning_guard summary_weekly summary_monthly").split()


def use_legacy_defaults(N):
    orig = N.effective

    def eff(raw):
        raw = dict(raw) if isinstance(raw, dict) else {}
        kinds = dict(raw.get("kinds") or {}) if isinstance(raw.get("kinds"), dict) else {}
        for k in CHANGED:
            given = kinds.get(k) if isinstance(kinds.get(k), dict) else {}
            kinds[k] = {"on": True, "phone": True, **given}
        raw["kinds"] = kinds
        return orig(raw)
    N.effective = eff
