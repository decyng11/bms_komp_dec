"""Domyślne ustawienia powiadomień (0.9.6.12): na telefon tylko to, co wymaga reakcji; reszta w skrzynce albo wyłączona."""
import sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import notify_cfg as N

PHONE = set("bms_alarm bms_temp_high plan_decision inverter_changed inverter_firmware low_soc alarm comm_loss grid_outage grid_limit command_unconfirmed battery_temp_high plan_floor plan_error grid_charge_stalled data_repair fleet_alert island_overload pv_string pv_dead pge_due pge_invoice summary_daily planned_outage phase_overload heat_pump_watch".split())
e = N.effective(None)["kinds"]
on_phone = {k for k, v in e.items() if v["on"] and v["phone"]}
check("na telefon dokładnie lista krytycznych + podsumowanie dnia", on_phone == PHONE, sorted(on_phone ^ PHONE))
for k in "rce_high rce_negative auto_apply profile_plan morning_guard summary_weekly summary_monthly".split():
    check(f"{k}: domyślnie wyłączone", not e[k]["on"] and not e[k]["phone"])
for k in "rce_missing weak_pv load_above device_hint battery_temp_low bill_goal sensor_fault".split():
    check(f"{k}: w skrzynce, bez telefonu", e[k]["on"] and not e[k]["phone"])
check("ustawienie użytkownika wygrywa z domyślnym", N.effective({"kinds": {"rce_high": {"on": True, "phone": True}}})["kinds"]["rce_high"]["phone"] is True)
print(f"NOTIFY-DEFAULTS PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
