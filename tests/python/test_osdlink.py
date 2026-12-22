"""Licznik operatora w EMS (osdlink.py): hasło, pobieranie raz na dobę, porównanie z pomiarem — na udawanym serwerze."""
import asyncio, json, sys
from datetime import date, timedelta
from common import *   # noqa
import common
from custom_components.bms_komp_dec import osd as O, diagnostics
from test_osd import Enea, Tauron, PW, D1, nopause   # noqa

common.PASS = common.FAIL = 0      # liczymy tylko sprawdzenia z tego pliku


def wire(rt, server):
    closed = []
    rt.osd.session = lambda: (server, lambda: closed.append(1))
    rt.osd.pause = nopause
    return closed


def ranges(s):
    return [c[1] for c in s.log if "/consumption/" in c[1]]


async def link():
    hass, c, opt, rt = build()
    now = at(2026, 12, 22, 12, 0)
    s = Enea(); closed = wire(rt, s)
    st = rt.osd.status(now)
    check("na start niepołączone", st["connected"] is False and st["meters"] == [], st)
    check("bez połączenia Rachunek nie ma bloku", rt.energybill_payload().get("osd") is None)
    try:
        await rt.osd.login("pge", "a@b.pl", PW, now); check("nieznany operator", False)
    except ValueError:
        check("nieznany operator odrzucony", not s.log)
    st = await rt.osd.login("enea", "  jan@dom.pl ", PW, now)
    await rt.osd.wait()
    check("jeden licznik → wybrany sam i pobrany", st["connected"] and st["meter_id"] == "12345" and ranges(s), st)
    check("pierwsze pobranie: 62 doby do wczoraj", ranges(s)[0].endswith(f"/{date(2026,12,22)-timedelta(days=62)}/{date(2026,12,21)}/1/2"), ranges(s))
    st = rt.osd.status(now)
    check("status: ostatni dzień danych, bez hasła i pełnego e-maila", st["last_day"] == D1.isoformat() and PW not in json.dumps(st) and "jan@dom.pl" not in json.dumps(st), st)
    check("sesja zamykana po użyciu", len(closed) >= 2, closed)
    check("hasło w osobnym magazynie, poza stanem EMS", rt.osd.data["password"] == PW and PW not in json.dumps(rt.state, default=str))

    # porównanie z pomiarem EMS: tylko doby pełne po obu stronach
    for h in range(24):
        rt.billhours.hours[f"{D1}T{h:02d}"] = [0.25, 0.2, 0.9, 0.5]
    for h in range(10):
        rt.billhours.hours[f"2026-12-19T{h:02d}"] = [5.0, 0.0, 0.9, 0.5]
    rt.osd.data["days"]["2026-12-19"] = [3.0, 0.0, 3.0, 0.0]
    o = rt.energybill_payload()["osd"]
    p = o["periods"][0]
    check("Rachunek: blok licznika operatora, bez numeru PPE (Rachunek widzą też domownicy)", o["provider"] == "Enea" and "meter" not in o and o["tariff"] == "G12w" and o["last_day"] == D1.isoformat(), o)
    check("porównane tylko doby pełne po obu stronach", p["days"] == 1 and p["meter_days"] == 2 and p["imp_meter"] == 5.1 and p["imp_ems"] == 6.0, p)
    check("różnica = EMS − licznik, także w procentach", p["imp_diff"] == 0.9 and p["imp_pct"] == 17.6 and p["exp_meter"] == 5.6 and p["exp_ems"] == 4.8 and p["exp_diff"] == -0.8, p)
    check("po bilansowaniu u operatora", p["bal_imp"] == 2.5 and p["bal_exp"] == 3.0, p)
    rt.osd.data["days"][D1.isoformat()] = [5.1, None, None, None]
    p = rt.energybill_payload()["osd"]["periods"][0]
    check("bez oddania u operatora nie porównuje oddania", p["exp_meter"] is None and p["exp_diff"] is None and p["bal_imp"] is None and p["imp_meter"] == 5.1, p)
    rt.osd.data["days"][D1.isoformat()] = [5.1, 5.6, 2.5, 3.0]

    # harmonogram: raz na dobę, rano następnego dnia
    n = len(s.log)
    await rt.osd.tick(at(2026, 12, 22, 23, 0)); await rt.osd.wait()
    await rt.osd.tick(at(2026, 12, 23, 6, 30)); await rt.osd.wait()
    check("tego samego dnia i przed 7:00 cisza", len(s.log) == n)
    await rt.osd.tick(at(2026, 12, 23, 9, 30)); await rt.osd.wait()
    check("rano następnego dnia pobiera sam, tylko brakujące dni", ranges(s)[-1].split("/")[-4] > (date(2026, 12, 23) - timedelta(days=11)).isoformat(), ranges(s)[-1])
    try:
        await rt.osd.refresh(at(2026, 12, 23, 9, 32)); await rt.osd.wait(); check("„Pobierz teraz” co 10 minut", False)
    except ValueError:
        check("„Pobierz teraz” najwyżej co 10 minut", True)

    # błędy
    async def boom(*a, **k):
        raise OSError(PW)
    rt.osd.session = lambda: (boom, lambda: None)
    await rt.osd.tick(at(2026, 12, 24, 9, 30)); await rt.osd.wait()
    st = rt.osd.status(at(2026, 12, 24, 9, 31))
    check("błąd sieci: komunikat bez hasła, stare dane zostają", "6 h" in st["error"] and PW not in st["error"] and st["last_day"], st)
    wire(rt, s); s.login_status = 429
    await rt.osd.tick(at(2026, 12, 24, 16, 0)); await rt.osd.wait()
    n = len(s.log)
    await rt.osd.tick(at(2026, 12, 26, 15, 0)); await rt.osd.wait()
    check("limit zapytań → 48 h przerwy", len(s.log) == n and "48 h" in rt.osd.status(at(2026, 12, 26, 15, 0))["error"])
    s.login_status = 401
    await rt.osd.tick(at(2026, 12, 27, 9, 0)); await rt.osd.wait()
    n = len(s.log)
    await rt.osd.tick(at(2027, 1, 20, 12, 0)); await rt.osd.wait()
    st = rt.osd.status(at(2027, 1, 20, 12, 0))
    check("odrzucone hasło → żadnych prób", len(s.log) == n and st["need_login"], st)
    s.login_status = 200
    st = await rt.osd.login("enea", "jan@dom.pl", PW, at(2027, 1, 20, 13, 0)); await rt.osd.wait()
    check("ponowne logowanie tego samego konta zachowuje pobrane dni", not st["need_login"] and D1.isoformat() in rt.osd.data["days"], st)

    txt = json.dumps(await _diag(hass, rt), default=str)
    check("diagnostyka bez hasła i e-maila", PW not in txt and "jan@dom.pl" not in txt and "590310600000001234" not in txt)
    st = await rt.osd.disconnect()
    check("rozłączenie kasuje hasło i dane", not st["connected"] and rt.osd.data == {} and rt.energybill_payload().get("osd") is None, rt.osd.data)
    n = len(s.log)
    await rt.osd.tick(at(2027, 2, 1, 12, 0)); await rt.osd.wait()
    check("po rozłączeniu cisza", len(s.log) == n)

    # kilka liczników: wybór (Tauron)
    hass, c, opt, rt = build()
    s = Tauron(); wire(rt, s)
    st = await rt.osd.login("tauron", "jan@dom.pl", PW, at(2026, 12, 22, 12, 0)); await rt.osd.wait()
    check("dwa liczniki → prośba o wybór, bez pobierania", st["meter_id"] is None and [m["id"] for m in st["meters"]] == ["111_1", "222_1"]
          and not any("energia" in c[1] for c in s.log), st)
    try:
        await rt.osd.choose("999", at(2026, 12, 22, 12, 2)); check("obcy licznik", False)
    except ValueError:
        check("obcy licznik odrzucony", True)
    st = await rt.osd.choose("111_1", at(2026, 12, 22, 12, 2)); await rt.osd.wait()
    asked = [c for c in s.log if c[1].endswith("/energia/api")]
    check("Tauron: pierwsze pobranie 35 dób po 2 zapytania", len(asked) == 70, len(asked))
    check("Tauron: dane zapisane", D1.isoformat() in rt.osd.data["days"] and rt.osd.status(at(2026, 12, 22, 12, 3))["tariff"] == "G12w")

    # przerwane pierwsze pobranie: to, co przyszło, zostaje, reszta dociągana później
    hass, c, opt, rt = build()
    class Flaky(Tauron):
        cut = True
        async def __call__(self, method, url, data=None, json=None, headers=None):
            if self.cut and url.endswith("/energia/api") and data["from"] == "21.12.2026":
                return 500, "", None
            return await super().__call__(method, url, data=data, json=json, headers=headers)
    s = Flaky(); wire(rt, s)
    await rt.osd.login("tauron", "jan@dom.pl", PW, at(2026, 12, 22, 12, 0))
    await rt.osd.choose("111_1", at(2026, 12, 22, 12, 2)); await rt.osd.wait()
    check("częściowe dane zachowane i błąd widoczny", D1.isoformat() in rt.osd.data["days"] and rt.osd.data["error"], rt.osd.data.get("days"))
    s.cut = False; s.log.clear()
    await rt.osd.tick(at(2026, 12, 22, 20, 0)); await rt.osd.wait()
    asked = [c for c in s.log if c[1].endswith("/energia/api")]
    check("po przerwie dociąga całe brakujące okno", len(asked) == 68 and not rt.osd.data["error"], len(asked))

    # złe hasła: po trzech godzina przerwy
    hass, c, opt, rt = build()
    s = Enea(); wire(rt, s); s.login_status = 401
    async def bad(when):
        try:
            await rt.osd.login("enea", "a@b.pl", "zle", when); return ""
        except ValueError as err:
            return str(err)
    for minute in (0, 2, 4):
        await bad(at(2027, 3, 1, 12, minute))
    n = len(s.log)
    msg = await bad(at(2027, 3, 1, 12, 30))
    check("po 3 złych hasłach godzina przerwy, nic nie zapisane", len(s.log) == n and "godzin" in msg and rt.osd.data == {}, msg)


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
    def require_admin(f): f.admin = True; return f
    ws.websocket_command, ws.require_admin, ws.async_response = command, require_admin, (lambda f: f)
    ws.async_register_command = lambda hass, f: reg.__setitem__(f.schema["type"], f)
    vol = types.ModuleType("voluptuous"); vol.Required = lambda k: k
    comps = sys.modules.setdefault("homeassistant.components", types.ModuleType("homeassistant.components"))
    comps.websocket_api = ws
    sys.modules["homeassistant.components.websocket_api"], sys.modules["voluptuous"] = ws, vol
    from custom_components.bms_komp_dec import pge_ws
    hass, c, opt, rt = build()
    at(2026, 12, 22, 12, 0)
    wire(rt, Enea())
    pge_ws.register(hass, lambda h: rt)
    names = sorted(k for k in reg if "/osd_" in k)
    check("komendy licznika operatora, tylko dla administratora", names == [f"bms_komp_dec/osd_{n}" for n in ("disconnect", "login", "meter", "refresh", "status")]
          and all(getattr(reg[k], "admin", False) for k in names), names)
    out = []
    conn = types.SimpleNamespace(send_result=lambda i, r: out.append(("ok", i, r)), send_error=lambda i, code, m: out.append(("err", i, m)))
    await reg["bms_komp_dec/osd_login"](hass, conn, {"id": 1, "provider": "enea", "user": "jan@dom.pl", "password": PW})
    await rt.osd.wait()
    check("logowanie przez websocket", out[-1][0] == "ok" and out[-1][2]["connected"] and PW not in json.dumps(out[-1][2]), out[-1][:2])
    from pathlib import Path
    pkg = Path(pge_ws.__file__).parent
    check("logowanie nie jest usługą", "osd_login" not in (pkg / "__init__.py").read_text() + (pkg / "services.yaml").read_text())
    check("usunięcie integracji kasuje też to hasło", "async_forget_osd" in (pkg / "__init__.py").read_text())


asyncio.run(link()); asyncio.run(websocket())
print(f"PASS {common.PASS} FAIL {common.FAIL}"); sys.exit(1 if common.FAIL else 0)
