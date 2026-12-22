"""Porównanie faktury PGE z licznikami EMS (energybill.invoice_compare)."""
import asyncio, sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import energybill as E

NOW = at(2026, 12, 22, 10, 30)

def day(d, imp_h=12, exp_h=13):
    """Doba: co godzinę 0,5 kWh poboru; w godz. 12 dodatkowo 2 kWh oddania (w tej samej godzinie — bilansuje się)."""
    h = {f"{d}T{i:02d}": [0.5, 0.0, 0.8, 0.3] for i in range(24)}
    h[f"{d}T12"] = [0.5, 2.0, 0.8, 0.3]
    return h

hours = {}
for d in ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"):
    hours.update(day(d))
inv = E.clean_invoice({"from": "2026-12-01", "to": "2026-12-02", "import_kwh": "23,0", "export_kwh": 3})
check("faktura z przecinkiem przyjęta", inv and inv["import_kwh"] == 23.0 and inv["export_kwh"] == 3.0, inv)
r = E.invoice_compare(hours, inv, NOW)
check("tylko dni z faktury (obie daty włącznie)", r["hours"] == 48 and r["expected"] == 48, r)
check("surowe sumy EMS", r["ems_import"] == 24.0 and r["ems_export"] == 4.0, r)
check("po bilansowaniu godzinowym", r["bal_import"] == 23.0 and r["bal_export"] == 3.0, r)
check("różnica = EMS − faktura", r["diff_import"] == 1.0 and r["diff_bal_import"] == 0.0 and r["diff_export"] == 1.0, r)
check("różnica w procentach", r["pct_bal_import"] == 0.0 and r["pct_import"] == 4.3, r)

r = E.invoice_compare(hours, E.clean_invoice({"from": "2026-12-01", "to": "2026-12-10", "import_kwh": 100}), NOW)
check("braki godzin widać (3 dni z 10)", r["hours"] == 72 and r["expected"] == 240, r)
check("bez kWh oddanych nie ma różnicy oddania", r["diff_export"] is None and r["pct_export"] is None, r)
today = E.invoice_compare({f"2026-12-22T{i:02d}": [1.0, 0.0] for i in range(24)}, E.clean_invoice({"from": "2026-12-22", "to": "2026-12-31", "import_kwh": 1}), NOW)
check("dzisiaj liczą się tylko ukończone godziny", today["hours"] == 10 and today["expected"] == 10 and today["ems_import"] == 10.0, today)
for bad in ({"from": "x", "to": "2026-12-01", "import_kwh": 1}, {"from": "2026-12-02", "to": "2026-12-01", "import_kwh": 1},
            {"from": "2026-12-01", "to": "2026-12-02"}, {"from": "2026-12-01", "to": "2026-12-02", "import_kwh": -1},
            {"from": "2026-12-01", "to": "2026-12-02", "import_kwh": "nan"}, None):
    check(f"odrzucone: {bad}", E.clean_invoice(bad) is None)

async def main():
    hass, c, opt, rt = build()
    at(2026, 12, 22, 10, 30)
    rt.billhours.hours.update(hours)
    res = rt.energybill_invoice({"from": "2026-12-01", "to": "2026-12-02", "import_kwh": 23})
    check("runtime: faktura na liście z porównaniem", res["invoices"][0]["diff_bal_import"] == 0.0, res.get("invoices"))
    rt.energybill_invoice({"from": "2026-11-30", "to": "2026-11-30", "import_kwh": 12})
    check("ten sam okres nadpisuje, nowsze najpierw", [i["from"] for i in rt.energybill_invoice({"from": "2026-12-01", "to": "2026-12-02", "import_kwh": 24})["invoices"]] == ["2026-12-01", "2026-11-30"]
          and rt.state["invoices"][0]["import_kwh"] == 24.0, rt.state["invoices"])
    res = rt.energybill_invoice({"from": "2026-12-01", "to": "2026-12-02"}, remove=True)
    check("usuwanie", [i["from"] for i in res["invoices"]] == ["2026-11-30"], res["invoices"])
    try:
        rt.energybill_invoice({"from": "2026-12-05", "to": "2026-12-01", "import_kwh": 1}); check("zła faktura → błąd", False)
    except ValueError:
        check("zła faktura → błąd", True)
asyncio.run(main())
print(f"INVOICE PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
