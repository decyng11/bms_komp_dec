"""Dane ekranu „Energia” (energydash.py): zakres dat, złotówki i prognoza PV."""
from datetime import date, timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import energydash as E

today = date(2026, 12, 25)

check("zakres: brak dat → dziś", E.parse_range(None, None, today) == (today, today))
check("zakres: jedna data → ten dzień", E.parse_range("2026-12-01", None, today) == (date(2026, 12, 1),) * 2)
check("zakres: odwrócone daty są zamieniane", E.parse_range("2026-12-10", "2026-12-01", today) == (date(2026, 12, 1), date(2026, 12, 10)))
a, b = E.parse_range("2000-01-01", "2026-12-25", today)
check("zakres: najwyżej MAX_DAYS dni", (b - a).days == E.MAX_DAYS - 1 and b == today, (a, b))
check("zakres: śmieci → dziś", E.parse_range("x", {}, today) == (today, today))

days = {"2026-12-24": {"revenue": 3.1234, "cost": "1.5"}, "2026-12-25": {"revenue": None, "cost": float("nan")}}
bucket = [1.0, 2.0, 0.5, 1.0, 0, 0, 3600.0, 3600.0, 1800.0, 3600.0, 50]      # zakup 1 zł/kWh, sprzedaż 0,5 zł/kWh


def buckets(k):
    return [bucket if h == 10 else None for h in range(24)]


fc = {"2026-12-24": {"pv_fc": 4.0, "pv_fc_h": [0.0] * 10 + [2.0, 2.0] + [0.0] * 12}, "2026-12-25": {"pv_fc": 5.0}}
live = {0: [0.25] * 24, 1: [0.5] * 24}
r = E.build(days, buckets, fc, today, date(2026, 12, 24), today, live.get)
check("złotówki dni: przychód i koszt, śmieci jako 0", r["money"]["days"] == {"2026-12-24": [3.123, 1.5], "2026-12-25": [0.0, 0.0]}, r["money"]["days"])
h = r["money"]["hours"]["2026-12-24"]
check("złotówki godzin: eksport × cena sprzedaży, import × cena zakupu", h[10] == [0.5, 0.5] and h[9] is None, h[10])
check("prognoza dni: zapisana rano", r["forecast"]["days"] == {"2026-12-24": 4.0, "2026-12-25": 5.0}, r["forecast"]["days"])
check("prognoza godzin: zapisana, a dla dziś bez zapisu — bieżąca", r["forecast"]["hours"]["2026-12-24"][10] == 2.0 and r["forecast"]["hours"]["2026-12-25"][0] == 0.25, r["forecast"]["hours"].keys())

r = E.build(days, buckets, {}, today, today, today + timedelta(days=1), live.get)
check("jutro: prognoza jest, pieniędzy jeszcze nie ma", r["forecast"]["days"]["2026-12-26"] == 12.0 and "2026-12-26" not in r["money"]["hours"] and "2026-12-26" not in r["money"]["days"], r)
r = E.build(days, buckets, {}, today, today, today + timedelta(days=5), live.get)
check("pojutrze i dalej: bez prognozy, długi zakres bez godzin", "2026-12-27" not in r["forecast"]["days"] and r["money"]["hours"] == {} and r["forecast"]["hours"] == {}, r["forecast"])


def boom(offset):
    raise RuntimeError("brak sensora")


r = E.build(days, buckets, {}, today, today, today, boom)
check("błąd prognozy nie psuje pieniędzy", r["money"]["days"] and r["forecast"]["days"] == {}, r)
print(f"ENERGYDASH PASS={common.PASS} FAIL={common.FAIL}")
