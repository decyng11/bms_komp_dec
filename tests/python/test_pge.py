"""Połączenie z PGE eBOK: klient (pgeebok.py) i obsługa w EMS (pgelink.py) na udawanym serwerze — bez sieci."""
import asyncio, json, sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import pgeebok as P, pgelink as L, diagnostics, energybill as E

PASSWORD = "Tajne-haslo-123!"


def doc(number, kind, d0, d1, imp, exp=None, to_pay=0.0, due="2026-12-28 00:00:00", created="2026-12-01", ppms=1, prosument=True):
    ppm = {"billingPeriodFrom": d0, "billingPeriodTo": d1, "consumptionValue": imp, "feedInValue": exp, "ppm": {"id": 7}, "ppmNumber": "PL000"}
    return {"documentNumber": number, "documentType": kind, "creationDate": created, "documentId": 900, "amountToPay": to_pay,
            "paymentDueDate": due, "prosument": prosument, "ppmConsumptions": [ppm] * ppms}


DOCS = [
    doc("F/3", "PREPAYMENT_INVOICE", "2026-12-01", "2027-01-31", 300, to_pay=250.5, due="2027-01-10 00:00:00", created="2026-12-15"),
    doc("F/2", "INVOICE", "2026-10-01", "2026-11-30", 410.5, 120, to_pay=99.0, due="2026-12-24 00:00:00", created="2026-12-05"),
    doc("F/1", "INVOICE", "2026-08-01", "2026-09-30", 200, 300, created="2026-10-05"),
    doc("F/1k", "INVOICE", "2026-08-01", "2026-09-30", 205, 300, created="2026-10-20"),
    doc("F/0", "INVOICE", "2026-06-01", "2026-07-31", 100, ppms=2),
]
BANK = {"zones": {"Strefa 1": {"dataWarehouseSummary": {"leftEnergyAmountSum": 100, "factor": 0.8}},
                  "Strefa 2": {"dataWarehouseSummary": {"leftEnergyAmountSum": 50, "factor": 0.8}},
                  "Strefa 1 w sumie": {"dataWarehouseSummary": {"leftEnergyAmountSum": 100, "factor": 0.8}}}}


class Server:
    def __init__(self):
        self.log = []; self.login_status = 200; self.docs_status = 200; self.fail = False
        self.accounts = [{"id": 11, "accountNumber": "5001", "defaultAccount": True,
                          "ppms": [{"number": "PL000", "street": "Polna", "buildingNumber": "1", "city": "Przykładowo"}]}]

    async def __call__(self, method, url, json=None, headers=None):
        self.log.append((method, url, json, dict(headers or {})))
        if self.fail:
            raise OSError("brak sieci")
        if url == P.AUTH_URL:
            return self.login_status, ({"accessToken": "TKN"} if self.login_status == 200 else {})
        if headers.get("Authorization") != "Bearer TKN":
            return 401, {}
        if url == P.ACCOUNTS_URL:
            return 200, {"billingAccounts": self.accounts}
        if url.endswith("/balance"):
            return 200, {"totalAmount": 99.0}
        if "/documents/filter" in url:
            return self.docs_status, {"documents": DOCS}
        if "/datawarehouse/" in url:
            return 200, BANK
        return 404, {}


# --- rozbiór danych
inv = P.invoices(DOCS)
check("tylko rzeczywiste faktury z jednym PPE, korekta zastępuje starszą", [(i["from"], i["import_kwh"]) for i in inv] == [("2026-10-01", 410.5), ("2026-08-01", 205.0)], inv)
check("oddane z faktury", inv[0]["export_kwh"] == 120.0 and inv[0]["to"] == "2026-11-30", inv[0])
check("śmieci nie wywracają rozbioru", P.invoices([None, {}, {"documentType": "INVOICE", "ppmConsumptions": [None]}, "x"]) == [])
check("najbliższy termin z niezapłaconych", P.due_date(DOCS) == "2026-12-24", P.due_date(DOCS))
check("bank: suma stref po opuście, bez podwójnego liczenia", P.bank_total(BANK) == 120.0, P.bank_total(BANK))
check("niepełny bank → brak wartości", P.bank_total({"zones": {"Strefa 1": {"dataWarehouseSummary": {"leftEnergyAmountSum": 5}}}}) is None and P.bank_total(None) is None)
check("opis konta", "Polna 1" in P.account_label(Server().accounts[0]) and "5001" in P.account_label(Server().accounts[0]), P.account_label(Server().accounts[0]))


async def client():
    s = Server()
    accs, data = await P.fetch(s, "a@b.pl", PASSWORD, "dev-1", None)
    check("pobranie: konto domyślne, faktury, kwota, termin, bank", len(accs) == 1 and data["amount"] == 99.0 and data["due"] == "2026-12-24"
          and data["bank_kwh"] == 120.0 and len(data["invoices"]) == 2 and data["account_id"] == 11, data)
    login = s.log[0]
    check("stały identyfikator urządzenia przy logowaniu", login[2]["deviceId"] == "dev-1" and login[2]["email"] == "a@b.pl", login[2].keys())
    check("hasło idzie tylko w logowaniu", sum(PASSWORD in json.dumps(c[2] or {}) for c in s.log) == 1)
    check("wszystkie adresy to PGE po https", all(c[1].startswith("https://mbok-services.gkpge.pl/") for c in s.log), [c[1] for c in s.log])
    s = Server(); s.accounts = [dict(s.accounts[0]), dict(s.accounts[0], id=12, defaultAccount=False)]
    accs, data = await P.fetch(s, "a@b.pl", PASSWORD, "d", None)
    check("kilka kont bez wyboru → tylko lista, bez pobierania dokumentów", len(accs) == 2 and data is None and not any("documents" in c[1] for c in s.log))
    for status, exc in ((401, P.PgeAuthError), (403, P.PgeAuthError), (429, P.PgeLimitError), (500, P.PgeError)):
        s = Server(); s.login_status = status
        try:
            await P.fetch(s, "a@b.pl", PASSWORD, "d", None); check(f"status {status} → błąd", False)
        except P.PgeError as err:
            check(f"status {status} → {exc.__name__}", type(err) is exc and PASSWORD not in str(err), repr(err))
    s = Server(); s.fail = True
    try:
        await P.fetch(s, "a@b.pl", PASSWORD, "d", None); check("brak sieci → błąd", False)
    except P.PgeError as err:
        check("brak sieci → PgeError bez danych logowania", type(err) is P.PgeError and PASSWORD not in str(err) and "a@b.pl" not in str(err), str(err))
    s = Server(); s.docs_status = 500
    try:
        await P.fetch(s, "a@b.pl", PASSWORD, "d", None); check("błąd dokumentów nie udaje pustej listy", False)
    except P.PgeError:
        check("błąd dokumentów nie udaje pustej listy", True)


async def link():
    hass, c, opt, rt = build()
    now = at(2026, 12, 22, 12, 0)
    s = Server()
    rt.pge.request = s
    sent = []
    async def send(kind, title, message, **kw):
        sent.append((kind, message)); return True
    rt.monitor.notifier.send = send
    st = rt.pge.status(now)
    check("na start niepołączone", st["connected"] is False and st["accounts"] == [], st)
    st = await rt.pge.login("  a@b.pl ", PASSWORD, now)
    check("po logowaniu: połączone i dane", st["connected"] and st["amount"] == 99.0 and st["bank_kwh"] == 120.0 and st["invoices"] == 2 and st["error"] == "", st)
    check("status nie zawiera hasła ani e-maila w całości", PASSWORD not in json.dumps(st) and "a@b.pl" not in json.dumps(st), st)
    check("faktury trafiły do porównania", [(i["from"], i.get("src")) for i in rt.state["invoices"]] == [("2026-10-01", "pge"), ("2026-08-01", "pge")], rt.state.get("invoices"))
    res = rt.energybill_payload()
    check("Rachunek: dane z konta PGE", res["pge"]["due"] == "2026-12-24" and res["pge"]["amount"] == 99.0 and res["invoices"][0]["src"] == "pge", res.get("pge"))
    check("hasło poza stanem EMS", PASSWORD not in json.dumps(rt.state, default=str))
    check("hasło i e-mail w osobnym magazynie", rt.pge.data["password"] == PASSWORD and rt.pge.data["email"] == "a@b.pl")

    # ręczny wpis ma pierwszeństwo, usunięta faktura z PGE nie wraca
    rt.energybill_invoice({"from": "2026-10-01", "to": "2026-11-30", "import_kwh": 1})
    rt.energybill_invoice({"from": "2026-08-01", "to": "2026-09-30"}, remove=True)
    now = at(2026, 12, 22, 13, 0)
    await rt.pge.refresh(now, manual=True)
    check("ręczny wpis zostaje, usunięty nie wraca", [(i["from"], i["import_kwh"], i.get("src")) for i in rt.state["invoices"]] == [("2026-10-01", 1.0, None)], rt.state["invoices"])

    n = len(s.log)
    now = at(2026, 12, 22, 13, 5)
    try:
        await rt.pge.refresh(now, manual=True); check("„Pobierz teraz” najwyżej co 10 minut", False)
    except ValueError:
        check("„Pobierz teraz” najwyżej co 10 minut", len(s.log) == n)
    await rt.pge.tick(at(2026, 12, 22, 20, 0))
    check("automatycznie nie częściej niż raz na dobę", len(s.log) == n)
    await rt.pge.tick(at(2026, 12, 23, 15, 30)); await rt.pge.wait()
    check("po dobie pobiera sam", len(s.log) > n)

    # przypomnienie o płatności: raz
    await rt.pge.tick(at(2026, 12, 23, 16, 0)); await rt.pge.tick(at(2026, 12, 23, 16, 1))
    check("przypomnienie 3 dni przed terminem, raz", [k for k, _ in sent] == ["pge_due"] and "99,00 zł" in sent[0][1] and "24.12" in sent[0][1], sent)

    # błąd tymczasowy: kolejna próba nie wcześniej niż za 6 h
    s.fail = True
    await rt.pge.tick(at(2026, 12, 25, 3, 0)); await rt.pge.wait()
    n = len(s.log)
    await rt.pge.tick(at(2026, 12, 25, 8, 0)); await rt.pge.wait()
    check("po błędzie sieci przerwa 6 h", len(s.log) == n)
    await rt.pge.tick(at(2026, 12, 25, 9, 30)); await rt.pge.wait()
    check("potem ponawia", len(s.log) > n)
    st = rt.pge.status(at(2026, 12, 25, 9, 31))
    check("błąd widoczny, stare dane zostają", st["error"] and st["amount"] == 99.0 and st["connected"], st)
    s.fail = False

    # limit zapytań: 48 h
    s.login_status = 429
    await rt.pge.tick(at(2026, 12, 26, 12, 0)); await rt.pge.wait()
    n = len(s.log)
    await rt.pge.tick(at(2026, 12, 28, 11, 0)); await rt.pge.wait()
    check("po limicie zapytań przerwa 48 h", len(s.log) == n)

    # złe hasło: koniec prób do ponownego logowania
    s.login_status = 401
    await rt.pge.tick(at(2026, 12, 29, 12, 0)); await rt.pge.wait()
    n = len(s.log)
    await rt.pge.tick(at(2027, 1, 15, 12, 0)); await rt.pge.wait()
    try:
        await rt.pge.refresh(at(2027, 1, 15, 13, 0), manual=True); ok = False
    except ValueError:
        ok = True
    st = rt.pge.status(at(2027, 1, 15, 13, 0))
    check("po błędzie hasła żadnych prób", len(s.log) == n and ok and st["need_login"], st)
    s.login_status = 200
    st = await rt.pge.login("a@b.pl", PASSWORD, at(2027, 1, 15, 14, 0))
    check("ponowne logowanie odblokowuje", st["need_login"] is False and st["error"] == "", st)

    # diagnostyka bez danych logowania
    txt = json.dumps(await _diag(hass, rt), default=str)
    check("diagnostyka bez hasła i e-maila", PASSWORD not in txt and "a@b.pl" not in txt and "Polna" not in txt)

    st = await rt.pge.disconnect()
    check("rozłączenie kasuje hasło i dane konta, faktury zostają", st["connected"] is False and "password" not in rt.pge.data and "email" not in rt.pge.data
          and rt.energybill_payload().get("pge") is None and rt.state["invoices"], rt.pge.data)
    n = len(s.log)
    await rt.pge.tick(at(2027, 2, 1, 12, 0)); await rt.pge.wait()
    check("po rozłączeniu cisza", len(s.log) == n)

    # kilka kont: wybór
    s = Server(); s.accounts = [dict(s.accounts[0]), dict(s.accounts[0], id=12, accountNumber="5002", defaultAccount=False)]
    rt.pge.request = s
    st = await rt.pge.login("a@b.pl", PASSWORD, at(2027, 2, 2, 12, 0))
    check("kilka kont → prośba o wybór", st["connected"] and st["account"] is None and [a["id"] for a in st["accounts"]] == [11, 12], st)
    st = await rt.pge.choose(12, at(2027, 2, 2, 12, 1))
    check("po wyborze pobiera to konto", "5002" in st["account"] and st["amount"] == 99.0, st)
    try:
        await rt.pge.choose(99, at(2027, 2, 2, 12, 20)); check("obce konto odrzucone", False)
    except ValueError:
        check("obce konto odrzucone", True)

    # nieudane pierwsze logowanie niczego nie zapisuje
    hass, c, opt, rt = build()
    s = Server(); s.login_status = 401; rt.pge.request = s
    try:
        await rt.pge.login("a@b.pl", "zle", at(2027, 2, 3, 12, 0)); check("złe hasło → komunikat", False)
    except ValueError as err:
        check("złe hasło → komunikat, nic nie zapisane", "hasło" in str(err) and "password" not in rt.pge.data, str(err))


async def _diag(hass, rt):
    entry = type("E", (), {"data": {}, "options": {}, "entry_id": "x", "title": "EMS", "version": 1, "domain": const.DOMAIN})()
    hass.data.setdefault(const.DOMAIN, {})["x"] = rt.coordinator
    return await diagnostics.async_get_config_entry_diagnostics(hass, entry)


async def websocket():
    import types
    reg = {}
    ws = types.ModuleType("homeassistant.components.websocket_api")
    def command(schema):
        def deco(f): f.schema = schema; return f
        return deco
    def require_admin(f): f.admin = True; return f           # dekoratory działają od dołu — jeszcze bez schematu
    ws.websocket_command, ws.require_admin, ws.async_response = command, require_admin, (lambda f: f)
    ws.async_register_command = lambda hass, f: reg.__setitem__(f.schema["type"], f)
    vol = types.ModuleType("voluptuous"); vol.Required = lambda k: k
    comps = sys.modules.setdefault("homeassistant.components", types.ModuleType("homeassistant.components"))
    comps.websocket_api = ws
    sys.modules["homeassistant.components.websocket_api"], sys.modules["voluptuous"] = ws, vol
    from custom_components.bms_komp_dec import pge_ws
    hass, c, opt, rt = build()
    at(2026, 12, 22, 12, 0)
    rt.pge.request = Server()
    pge_ws.register(hass, lambda h: rt)
    names = sorted(k for k in reg if "/pge_" in k)
    admin = sorted(k for k, f in reg.items() if getattr(f, "admin", False) and "/pge_" in k)
    check("pięć komend, wszystkie tylko dla administratora", names == sorted(admin) and len(names) == 5, (names, admin))
    out = []
    conn = types.SimpleNamespace(send_result=lambda i, r: out.append(("ok", i, r)), send_error=lambda i, code, m: out.append(("err", i, m)))
    await reg["bms_komp_dec/pge_login"](hass, conn, {"id": 1, "email": "a@b.pl", "password": PASSWORD})
    check("logowanie przez websocket", out[-1][0] == "ok" and out[-1][2]["connected"] and PASSWORD not in json.dumps(out[-1][2]), out[-1][:2])
    await reg["bms_komp_dec/pge_refresh"](hass, conn, {"id": 2})
    check("błąd użytkownika wraca jako komunikat", out[-1][0] == "err" and "10 minut" in out[-1][2], out[-1])
    from pathlib import Path
    pkg = Path(pge_ws.__file__).parent
    check("logowanie nie jest usługą (nie trafia do historii)", "pge_login" not in (pkg / "__init__.py").read_text() + (pkg / "services.yaml").read_text())


async def fail_login(rt, when):
    try:
        await rt.pge.login("a@b.pl", "zle", when); return ""
    except ValueError as err:
        return str(err)


async def careful():
    """Ostrożność wobec PGE: kilka złych haseł, przełączanie kont, dziwne odpowiedzi."""
    hass, c, opt, rt = build()
    s = Server(); s.login_status = 401; rt.pge.request = s
    for minute in (0, 2, 4):
        await fail_login(rt, at(2027, 3, 1, 12, minute))
    n = len(s.log)
    msg = await fail_login(rt, at(2027, 3, 1, 12, 30))
    check("po 3 złych hasłach godzina przerwy", len(s.log) == n and "godzin" in msg, msg)
    s.login_status = 200
    st = await rt.pge.login("a@b.pl", PASSWORD, at(2027, 3, 1, 13, 10))
    check("po przerwie można się zalogować", st["connected"], st)
    n = len(s.log)
    msg = await fail_login(rt, at(2027, 3, 1, 13, 10))
    check("między logowaniami minuta przerwy", len(s.log) == n and "minutę" in msg, msg)

    hass, c, opt, rt = build()
    s = Server(); s.accounts = [dict(s.accounts[0]), dict(s.accounts[0], id=12, accountNumber="5002", defaultAccount=False)]
    rt.pge.request = s
    await rt.pge.login("a@b.pl", PASSWORD, at(2027, 3, 2, 12, 0))
    await rt.pge.choose(11, at(2027, 3, 2, 12, 0))
    n = len(s.log)
    try:
        await rt.pge.choose(12, at(2027, 3, 2, 12, 0)); ok = False
    except ValueError:
        ok = True
    check("przełączanie kont nie zasypuje PGE zapytaniami", ok and len(s.log) == n)
    s.login_status = 401
    await rt.pge.refresh(at(2027, 3, 2, 13, 0), manual=True)
    n = len(s.log)
    try:
        await rt.pge.choose(12, at(2027, 3, 2, 14, 0)); ok = False
    except ValueError:
        ok = True
    check("po błędzie hasła wybór konta nie loguje ponownie", ok and len(s.log) == n)

    hass, c, opt, rt = build()
    rt.pge.request = Server()
    await rt.pge.login("a@b.pl", PASSWORD, at(2026, 12, 22, 12, 0))
    await rt.pge.tick(at(2026, 12, 22, 13, 0))
    box = json.dumps(rt.state.get("inbox") or [], default=str, ensure_ascii=False)
    check("przypomnienie przez prawdziwy system powiadomień trafia do skrzynki", "Rachunek PGE" in box or "rachunek PGE" in box, box[:200])

    hass, c, opt, rt = build()
    s = Server(); s.accounts = [dict(s.accounts[0], ppms=5)]; rt.pge.request = s
    st = await rt.pge.login("a@b.pl", PASSWORD, at(2027, 3, 3, 12, 0))
    check("dziwny opis konta nie wywraca logowania", st["connected"] and "5001" in st["account_id"].__str__() + str(st["accounts"]), st)
    async def broken(*a, **k):
        raise RuntimeError("coś " + PASSWORD)
    real, P.fetch = P.fetch, broken
    try:
        await rt.pge.tick(at(2027, 3, 5, 12, 0)); await rt.pge.wait()
    finally:
        P.fetch = real
    st = rt.pge.status(at(2027, 3, 5, 12, 1))
    check("nieznany błąd w tle: komunikat bez danych, przerwa", "RuntimeError" in st["error"] and PASSWORD not in st["error"] and st["next"].startswith("2027-03-05T18"), st)


async def remove_entry():
    import types
    from custom_components.bms_komp_dec import async_remove_entry
    from homeassistant.helpers.storage import Store
    removed = []
    async def rm(self): removed.append(self.key)
    Store.async_remove = rm
    hass, c, opt, rt = build()
    await async_remove_entry(hass, types.SimpleNamespace(data={}, options={}, entry_id="x", unique_id=None))
    check("usunięcie integracji kasuje zapisane logowanie PGE (i operatora)", removed == ["bms_komp_dec_pge", "bms_komp_dec_osd"], removed)


asyncio.run(remove_entry())
asyncio.run(client())
asyncio.run(link())
asyncio.run(careful())
asyncio.run(websocket())
print(f"PGE PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
