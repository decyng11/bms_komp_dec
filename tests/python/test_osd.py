"""Licznik operatora (Tauron, Enea): klienci na udawanych serwerach — bez sieci."""
import asyncio, json, sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import *   # noqa
import common
from custom_components.bms_komp_dec import osd as O, osdtauron as T, osdenea as N

PW = "Tajne-haslo-123!"
WAW = ZoneInfo("Europe/Warsaw")
D1, D2 = date(2026, 12, 20), date(2026, 12, 21)

FORM = '<form id="kc-form-login" class="x" action="https://logowanie.tauron-dystrybucja.pl/auth/realms/t/login-actions/authenticate?session_code=a&amp;execution=b" method="post">'
PAGE = """<span>jan@dom.pl</span>
<select>
<option value="111_1" data-data='{"type": "PV"}'>590322400000000001 - Polna 1</option>
<option value="222_1" data-data='{"type": "WO"}'>590322400000000002 - Sklep</option>
</select>"""


async def nopause(_s):
    return None


class Tauron:
    def __init__(self):
        self.log = []; self.bad = False; self.limit = False; self.hop = None; self.status307 = False
        self.imp = {D1.strftime("%d.%m.%Y"): [1.0, 0.0, 2.0], D2.strftime("%d.%m.%Y"): [0.5, 0.5, 0.5]}
        self.exp = {D1.strftime("%d.%m.%Y"): [0.0, 3.0, 0.5], D2.strftime("%d.%m.%Y"): [0.0, 0.0, 1.0]}

    async def __call__(self, method, url, data=None, json=None, headers=None):
        self.log.append((method, url, data))
        if url.startswith(T.LOGIN):
            return 200, "<html>" + (self.hop or FORM) + "</html>", None
        if "login-actions" in url:
            if self.limit:
                return 200, "Przekroczono maksymalną liczbę logowań.", None
            if self.bad or data["password"] != PW:
                return 200, FORM + "zle haslo", None
            if self.status307:
                return 307, "", "https://zly.example.com/x"
            return 302, "", "https://elicznik.tauron-dystrybucja.pl/?ticket=1"
        if url.startswith(T.SERVICE + "/?ticket"):
            return 200, PAGE, None
        if url.endswith("/ustaw_punkt"):
            return 200, "var x = { Tariff: 'G12w', };", None
        if url.endswith("/energia/api") or url.endswith("/energia/wo/api"):
            src = self.imp if data["type"] == "consum" else self.exp
            vals = src.get(data["from"])
            if vals is None:
                return 200, '{"success":false}', None
            full = vals + [0.1] * (24 - len(vals))
            return 200, json_dumps({"success": True, "data": {"allData": [{"EC": str(v), "Hour": i + 1, "Status": "0", "Zone": "1", "Date": "x"} for i, v in enumerate(full)]}}), None
        return 404, "", None


json_dumps = json.dumps


async def tauron():
    s = Tauron()
    meters = await T.meters(s, "jan@dom.pl", PW)
    check("Tauron: lista liczników z opisem", [(m["id"], "Polna 1" in m["label"]) for m in meters] == [("111_1", True), ("222_1", False)], meters)
    check("Tauron: hasło idzie raz, tylko na adres logowania", sum(PW in str(c[2]) for c in s.log) == 1
          and all(c[1].startswith("https://logowanie.tauron-dystrybucja.pl/") for c in s.log if PW in str(c[2])), [c[1] for c in s.log])
    s = Tauron()
    got = await T.fetch(s, "jan@dom.pl", PW, "111_1", [D1, D2], nopause)
    d = got["days"]
    check("Tauron: pobór i oddanie z doby", d[D1.isoformat()][:2] == [round(3.0 + 2.1, 3), round(3.5 + 2.1, 3)], d)
    check("Tauron: bilansowanie godzina po godzinie", d[D1.isoformat()][2:] == [round(1.0 + 1.5, 3), round(3.0, 3)], d)
    check("Tauron: taryfa", got["tariff"] == "G12w", got)
    bodies = [c[2] for c in s.log if c[1].endswith("/energia/api")]
    check("Tauron: format zapytania jak w eLiczniku", bodies[0] == {"from": "20.12.2026", "to": "20.12.2026", "profile": "full time", "type": "consum", "energy": "1"}, bodies[0])
    s = Tauron(); await T.fetch(s, "jan@dom.pl", PW, "222_1", [D1], nopause)
    check("Tauron: licznik firmowy (WO) ma inny adres", any(c[1].endswith("/energia/wo/api") for c in s.log))
    s = Tauron(); got = await T.fetch(s, "jan@dom.pl", PW, "111_1", [D1 - timedelta(days=5)], nopause)
    check("Tauron: dzień bez danych nie jest zapisywany", got["days"] == {}, got)
    s = Tauron(); del s.exp[D1.strftime("%d.%m.%Y")]; got = await T.fetch(s, "jan@dom.pl", PW, "111_1", [D1], nopause)
    check("Tauron: brak oddania → None, nie zero", got["days"][D1.isoformat()][1:] == [None, None, None], got)
    for attr, exc in (("bad", O.OsdAuthError), ("limit", O.OsdLimitError)):
        s = Tauron(); setattr(s, attr, True)
        try:
            await T.meters(s, "jan@dom.pl", PW); check(f"Tauron: {attr} → błąd", False)
        except O.OsdError as err:
            check(f"Tauron: {attr} → {exc.__name__}", type(err) is exc and PW not in str(err), err)
    s = Tauron(); s.status307 = True
    try:
        await T.meters(s, "jan@dom.pl", PW); check("Tauron: 307 pod obcy adres", False)
    except O.OsdError:
        check("Tauron: hasło nie idzie za przekierowaniem pod obcy adres", not any("zly.example.com" in c[1] for c in s.log))
    s = Tauron(); s.hop = FORM.replace("logowanie.tauron-dystrybucja.pl", "tauron-dystrybucja.pl.zly.example.com")
    try:
        await T.meters(s, "jan@dom.pl", PW); check("Tauron: formularz z obcym adresem", False)
    except O.OsdError:
        check("Tauron: hasło nie idzie na obcy adres z formularza", not any(PW in str(c[2]) for c in s.log))


def rng(day, values, winter=None):
    start = datetime(day.year, day.month, day.day, tzinfo=WAW).astimezone(timezone.utc)
    rows = [{"timeId": i + 1, "integrationEnd": int((start + timedelta(hours=i + 1)).timestamp() * 1000), "items": [{"tarifZoneId": 1, "value": v}]}
            for i, v in enumerate(values)]
    return rows


class Enea:
    def __init__(self):
        self.log = []; self.login_status = 200; self.expired = False
        self.imp = rng(D1, [1.0, 0.0, 2.0] + [0.1] * 21) + rng(D2, [None] * 24)
        self.exp = rng(D1, [0.0, 3.0, 0.5] + [0.1] * 21) + rng(D2, [None] * 24)
        self.meters = [{"id": 12345, "code": "590310600000001234", "type": 2, "tariffGroup": {"name": "G12w"}}]

    async def __call__(self, method, url, data=None, json=None, headers=None):
        self.log.append((method, url, json))
        if url.endswith("/auth/login"):
            return (self.login_status if json["password"] == PW else 401), "{}", None
        if url.endswith("/user/ppes"):
            return 200, json_dumps(self.meters), None
        if "/consumption/12345/" in url:
            kind = url.rstrip("/").split("/")[-2]
            rows = self.imp if kind == "1" else self.exp
            return 200, json_dumps({"values": [{"integrationEnd": 1, "items": []}], "valuesToTable": rows, "zones": []}), None
        return 404, "", None


async def enea():
    s = Enea()
    meters = await N.meters(s, "jan@dom.pl", PW)
    check("Enea: lista liczników", [(m["id"], "590310600000001234" in m["label"], m["tariff"]) for m in meters] == [("12345", True, "G12w")], meters)
    s = Enea()
    got = await N.fetch(s, "jan@dom.pl", PW, "12345", [D1, D2], nopause)
    d = got["days"]
    check("Enea: pobór, oddanie, bilans; dzień z pustymi godzinami pominięty", d == {D1.isoformat(): [5.1, 5.6, 2.5, 3.0]}, d)
    check("Enea: taryfa i godzinowy adres zakresu", got["tariff"] == "G12w" and any(c[1].endswith(f"/consumption/12345/{D1}/{D2}/1/2") for c in s.log)
          and any(c[1].endswith(f"/consumption/12345/{D1}/{D2}/5/2") for c in s.log), [c[1] for c in s.log])
    check("Enea: hasło tylko w logowaniu, same adresy Enei po https", sum(PW in str(c[2]) for c in s.log) == 1
          and all(c[1].startswith("https://portalodbiorcy.operator.enea.pl/") for c in s.log))
    for status, exc in ((401, O.OsdAuthError), (429, O.OsdLimitError), (500, O.OsdError)):
        s = Enea(); s.login_status = status
        try:
            await N.meters(s, "jan@dom.pl", PW); check(f"Enea: {status} → błąd", False)
        except O.OsdError as err:
            check(f"Enea: {status} → {exc.__name__}", type(err) is exc, err)
    s = Enea()
    try:
        await N.fetch(s, "jan@dom.pl", PW, "999", [D1], nopause); check("Enea: zniknięty licznik", False)
    except O.OsdError as err:
        check("Enea: wybrany licznik zniknął → błąd", "licznik" in str(err), err)


async def broken():
    async def boom(*a, **k):
        raise RuntimeError(PW)
    for mod in (T, N):
        try:
            await mod.meters(boom, "a@b.pl", PW); check("błąd sieci", False)
        except O.OsdError as err:
            check(f"{mod.__name__[-5:]}: błąd sieci bez treści wyjątku", PW not in str(err) and "RuntimeError" in str(err), err)


if __name__ == "__main__":
    asyncio.run(tauron()); asyncio.run(enea()); asyncio.run(broken())
    print(f"PASS {common.PASS} FAIL {common.FAIL}"); sys.exit(1 if common.FAIL else 0)
