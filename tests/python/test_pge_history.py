"""Stare faktury PGE (wszystkie strony, także bez kWh) i powiadomienie o nowej fakturze — na udawanym serwerze."""
import asyncio, json, sys
from common import *   # noqa
import common
from custom_components.bms_komp_dec import pgeebok as P, pgelink as L, notify_cfg as N

PW = "Tajne-haslo-123!"


def doc(i, kind="INVOICE", d0="2026-10-01", d1="2026-11-30", imp=100.0, exp=20.0, total=50.0, created="2026-12-01", ppms=1):
    ppm = {"billingPeriodFrom": d0, "billingPeriodTo": d1, "consumptionValue": imp, "feedInValue": exp, "ppm": {"id": 7}}
    out = {"documentId": i, "documentNumber": f"F/{i}", "documentType": kind, "creationDate": created, "totalAmount": total, "prosument": True}
    if ppms:
        out["ppmConsumptions"] = [dict(ppm) for _ in range(ppms)]
    return out


class Server:
    def __init__(self, docs, ignore_page=False):
        self.docs, self.ignore_page, self.pages = docs, ignore_page, []

    async def __call__(self, method, url, json=None, headers=None):
        if url == P.AUTH_URL:
            return 200, {"accessToken": "T"}
        if url == P.ACCOUNTS_URL:
            return 200, {"billingAccounts": [{"id": 11, "accountNumber": "5001"}]}
        if url.endswith("/balance"):
            return 200, {"totalAmount": 0}
        if "/documents/filter" in url:
            page = int(url.split("pageNo=")[1].split("&")[0])
            self.pages.append(page)
            if self.ignore_page:
                page = 0
            return 200, {"documents": self.docs[page * 100:(page + 1) * 100]}
        return 404, {}


# --- historia: wszystkie faktury, także bez odczytu
DOCS = [
    doc(1, created="2025-02-05", d0="2024-12-01", d1="2025-01-31", total=111.5),
    doc(2, ppms=0, created="2025-04-05", total=80),                      # zwykły odbiorca: faktura bez ppmConsumptions
    doc(3, ppms=2, created="2025-06-05", d0="2025-04-01", d1="2025-05-31", total=90),
    doc(4, kind="PREPAYMENT_INVOICE", created="2026-12-15", total=250.5),
    doc(5, kind="CORRECTION_INVOICE", created="2026-11-15", total=-12),
    {"documentId": 6, "documentType": "INTEREST_NOTE", "creationDate": "2026-01-01", "totalAmount": 3},
    None, "x",
]
h = P.history(DOCS)
by = {x["id"]: x for x in h}
check("wszystkie faktury (bez noty odsetkowej), najnowsze pierwsze", [x["id"] for x in h] == ["4", "5", "3", "2", "1"], [x["id"] for x in h])
check("kwota, okres i kWh z faktury", by["1"]["amount"] == 111.5 and by["1"]["from"] == "2024-12-01" and by["1"]["to"] == "2025-01-31"
      and by["1"]["import_kwh"] == 100.0 and by["1"]["export_kwh"] == 20.0 and by["1"]["issued"] == "2025-02-05", by["1"])
check("faktura bez odczytu zostaje z samą kwotą", by["2"]["amount"] == 80.0 and by["2"]["from"] is None and by["2"]["import_kwh"] is None, by["2"])
check("kilka pozycji odczytu: okres jest, kWh nie zgadujemy", by["3"]["from"] == "2025-04-01" and by["3"]["import_kwh"] is None, by["3"])
check("rodzaj: faktura / prognoza / korekta", (by["1"]["kind"], by["4"]["kind"], by["5"]["kind"]) == ("faktura", "prognoza", "korekta"), h)
check("liczby do diagnozy", P.counts(DOCS) == {"docs": 6, "invoices": 5, "no_kwh": 2}, P.counts(DOCS))


async def paging():
    many = [doc(i, created=f"2026-01-01") for i in range(130)]
    s = Server(many)
    _, data = await P.fetch(s, "a@b.pl", PW, "d", None)
    check("czyta kolejne strony dokumentów", s.pages == [0, 1] and len(data["history"]) == 130 and data["counts"]["docs"] == 130, (s.pages, len(data["history"])))
    s = Server(many, ignore_page=True)
    _, data = await P.fetch(s, "a@b.pl", PW, "d", None)
    check("serwer ignorujący numer strony nie zapętla", len(s.pages) == 2 and len(data["history"]) == 100, (s.pages, len(data["history"])))


async def link():
    hass, c, opt, rt = build()
    old = [doc(1, created="2026-08-05", total=70), doc(2, created="2026-10-05", total=80)]
    s = Server(old)
    rt.pge.request = s
    sent = []
    async def send(kind, title, message, **kw):
        sent.append((kind, title, message)); return True
    rt.monitor.notifier.send = send

    await rt.pge.login("a@b.pl", PW, at(2026, 12, 22, 12, 0))
    await rt.pge.tick(at(2026, 12, 22, 12, 1))
    check("stare faktury przy pierwszym połączeniu: bez powiadomień", sent == [], sent)
    summ = rt.pge.summary()
    check("historia i liczby w Rachunku", [x["number"] for x in summ["history"]] == ["F/2", "F/1"] and summ["counts"]["invoices"] == 2, summ)
    check("historia w Rachunku bez identyfikatorów dokumentów", all("id" not in x for x in summ["history"]), summ["history"][0])

    s.docs = old + [doc(3, created="2026-12-22", total=123.45, d0="2026-10-01", d1="2026-11-30")]
    await rt.pge.refresh(at(2026, 12, 23, 3, 0), manual=True)
    await rt.pge.tick(at(2026, 12, 23, 3, 1))
    check("w nocy czeka", sent == [], sent)
    await rt.pge.tick(at(2026, 12, 23, 9, 0)); await rt.pge.wait()
    await rt.pge.tick(at(2026, 12, 23, 9, 1))
    check("nowa faktura: jedno powiadomienie", [k for k, _, _ in sent] == ["pge_invoice"], sent)
    text = sent[0][2] if sent else ""
    check("treść: kwota i okres", "123,45 zł" in text and "01.10" in text and "30.11" in text, text)

    sent.clear()
    await rt.pge.refresh(at(2026, 12, 23, 10, 0), manual=True)
    await rt.pge.tick(at(2026, 12, 23, 10, 1))
    check("ta sama faktura drugi raz nie powiadamia", sent == [], sent)

    # ponowne logowanie na to samo konto pamięta widziane faktury
    s.docs = s.docs + [doc(4, kind="PREPAYMENT_INVOICE", created="2026-12-23", total=200)]
    await rt.pge.login("a@b.pl", PW, at(2026, 12, 23, 11, 0))
    await rt.pge.tick(at(2026, 12, 23, 11, 1))
    check("po ponownym logowaniu nowa prognoza powiadamia", [k for k, _, _ in sent] == ["pge_invoice"] and "prognoz" in (sent[0][1] + sent[0][2]).lower(), sent)

    sent.clear()
    s.docs = s.docs + [doc(8, created="2026-12-23", total=1), doc(9, created="2026-12-24", total=2)]
    await rt.pge.refresh(at(2026, 12, 24, 10, 0), manual=True)
    await rt.pge.tick(at(2026, 12, 24, 10, 1))
    check("kilka naraz: jedna wiadomość z liczbą", len(sent) == 1 and "2" in sent[0][1] + sent[0][2], sent)

    sent.clear()
    await rt.pge.login("inny@b.pl", PW, at(2026, 12, 25, 11, 0))
    await rt.pge.tick(at(2026, 12, 25, 11, 1))
    check("inne konto: stare faktury po cichu", sent == [], sent)

    # po aktualizacji z poprzedniej wersji (brak historii w zapisie) dane pobierają się od razu, bez czekania dobę
    rt.pge.data.pop("history"); rt.pge.data.pop("seen", None)
    rt.pge.data["next_ts"] = at(2026, 12, 27, 0, 0).timestamp()
    stored = dict(rt.pge.data)
    async def load():
        return dict(stored)
    rt.pge._store.async_load = load                       # atrapa Store nie trzyma zapisu — podajemy go sami
    await rt.pge.async_load()
    n = len(s.pages)
    await rt.pge.tick(at(2026, 12, 25, 12, 0)); await rt.pge.wait()
    check("po aktualizacji pobiera od razu", len(s.pages) > n and rt.pge.data["history"], len(s.pages) - n)
    check("i bez powiadomień o starych", sent == [], sent)

    bad = L.clean({"history": [1, {"id": "a"}, {"id": 3}], "seen": "x", "pending": [None, "a"], "counts": [1]})
    check("uszkodzony zapis nie wywraca", bad["history"] == [{"id": "a"}] and bad["seen"] == [] and bad["pending"] == ["a"] and "counts" not in bad, bad)


check("rodzaj powiadomienia w konfiguratorze", "pge_invoice" in N.CATALOG and N.PRIORITY.get("pge_invoice") == 2 if hasattr(N, "CATALOG") else False)
asyncio.run(paging())
asyncio.run(link())
print(f"HIST PASS={common.PASS} FAIL={common.FAIL}"); sys.exit(1 if common.FAIL else 0)
