"""Pstryk: zużycie i koszty czytane z zainstalowanej integracji (bez łączenia z API Pstryka)."""
import sys, types
from common import *   # noqa
import common
from custom_components.bms_komp_dec import pstryklink as P

reg = {}
sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda hass: types.SimpleNamespace(
    async_get_entity_id=lambda dom, platform, uid: reg.get((dom, platform, uid)), entities={})

hass, c, opt, rt = build()
at(2026, 12, 22, 12, 0)
check("bez integracji Pstryka nie ma bloku", P.summary(hass) is None and rt.energybill_payload().get("pstryk") is None)

# integracja „Pstryk Energy” (balgerion): saldo z atrybutami
reg[("sensor", "pstryk", "pstryk_financial_balance_daily")] = "sensor.zmieniona_nazwa"
hass.states.set("sensor.zmieniona_nazwa", -3.5, {"Balance": -3.5, "Buy cost": 5.25, "Sell revenue": 1.75, "Energy bought": 8.4, "Energy sold": 4.1})
hass.states.set("sensor.pstryk_monthly_financial_balance", -40, {"Balance": -40, "Buy cost": 60, "Sell revenue": 20, "Energy bought": 90, "Energy sold": 55})
s = P.summary(hass)
check("Pstryk Energy: dziś (encja znaleziona po identyfikatorze mimo zmienionej nazwy)", s["today"] == {"bought_kwh": 8.4, "sold_kwh": 4.1, "cost": 5.25, "revenue": 1.75, "balance": -3.5}, s)
check("Pstryk Energy: miesiąc po domyślnej nazwie encji", s["month"]["cost"] == 60.0 and s["month"]["bought_kwh"] == 90.0 and s["source"] == "Pstryk Energy", s)
check("trafia do Rachunku", rt.energybill_payload()["pstryk"] == s)
hass.states.set("sensor.zmieniona_nazwa", "unavailable", {})
hass.states.set("sensor.pstryk_monthly_financial_balance", "unavailable", {})
check("niedostępne encje → brak bloku, nie zera", P.summary(hass) is None, P.summary(hass))

# integracja „Pstryk AiO”: osobne encje
reg.clear()
for i, (uid, val) in enumerate((("consumption_daily_kwh", "7.5"), ("daily_consumption_cost", "4.2"), ("production_daily_kwh", "nan"),
                                ("consumption_monthly_kwh", "120"), ("production_monthly_yield_pln", "33.3"))):
    reg[("sensor", "pstryk_aio", uid)] = f"sensor.aio_{i}"
    hass.states.set(f"sensor.aio_{i}", val)
s = P.summary(hass)
check("Pstryk AiO: wartości z osobnych encji", s["source"] == "Pstryk AiO" and s["today"] == {"bought_kwh": 7.5, "sold_kwh": None, "cost": 4.2, "revenue": None, "balance": None}
      and s["month"]["bought_kwh"] == 120.0 and s["month"]["revenue"] == 33.3, s)
import inspect
src = inspect.getsource(P)
check("moduł nie łączy się z siecią", "http" not in src.replace("https://github.com", "") and "aiohttp" not in src and "api.pstryk" not in src)
print(f"PASS {common.PASS} FAIL {common.FAIL}"); sys.exit(1 if common.FAIL else 0)
