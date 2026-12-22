"""Uszkodzony zapis w .storage nie może wyłączyć Rachunku, gubić historii ani wywracać ticku."""
import asyncio, sys, types, math
import common
sys.path.insert(0, ".")
from common import *   # noqa
from custom_components.bms_komp_dec import billhours as bh, helpers as H, planstory, pvwatch, vtwatch, inbox, state_guard

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=TZ)
BACKUPS = []


class Mem:
    def __init__(self, d): self.d, self.saved = d, None
    async def async_load(self): return self.d
    def request_save(self, fn): self.saved = fn()
    async def async_save(self, d): self.saved = d


def safe(fn):
    try:
        return fn(), None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


async def main():
    hass, c, opt, rt = build()
    at(2026, 12, 22, 12, 0)

    async def fake_backup(_hass, key, raw):
        BACKUPS.append((key, raw)); return True
    bh.backup_raw = fake_backup

    # ---- godziny rachunku
    good = {f"2026-11-{d:02d}T10": [1.0, 0.5, 0.9, 0.4] for d in range(1, 21)}
    for tag, bad in (("słownik", {"x": 1}), ("None", None), ("liczba", 5), ("napis", "abcd"), ("za krótki", [1]), ("olbrzymia", [10 ** 400, 0, 0, 0])):
        BACKUPS.clear()
        b = bh.BillHours(hass); b._store = Mem({"hours": {"2026-10-01T10": bad, **good}})
        try:
            await b.async_load(); err = None
        except Exception as e:  # noqa: BLE001
            err = repr(e)
        check(f"godziny rachunku: wpis {tag} pominięty, reszta wczytana", err is None and len(b.hours) == 20, (err, len(b.hours)))
        check(f"godziny rachunku: wpis {tag} — kopia oryginału", BACKUPS and BACKUPS[0][0] == bh.STORAGE_KEY, BACKUPS)
    BACKUPS.clear()
    b = bh.BillHours(hass); b._store = Mem({"hours": dict(good)}); await b.async_load()
    check("godziny rachunku: dobry plik bez kopii", not BACKUPS and len(b.hours) == 20)

    # ---- licznik operatora
    base = {"provider": "tauron", "user": "jan@example.com", "password": "sekret", "meters": [{"id": "1", "label": "Dom", "tariff": "G12"}],
            "meter_id": "1", "days": {"2026-12-20": [1.0, 2.0, 1.0, 2.0], "2026-12-19": [1.0, None, None, None]},
            "last_ok": NOW.timestamp(), "next_ts": NOW.timestamp() + 1e5, "tariff": "G12"}
    cases = {"days liczba": {"days": 5}, "doba liczbą": {"days": {"2026-12-20": 1.0}}, "doba pusta": {"days": {"2026-12-20": []}},
             "doba z napisem": {"days": {"2026-12-20": [1.0, 2.0, "x", 1]}}, "pobór słownik": {"days": {"2026-12-20": [{}, 2.0, 1, 1]}},
             "licznik napisem": {"meters": "abc"}, "licznik bez pól": {"meters": [{}, 5, None]}, "licznik liczbą": {"meters": 3.5},
             "last_ok słownik": {"last_ok": {"a": 1}}, "last_ok ogromny": {"last_ok": 1e308}, "next_ts słownik": {"next_ts": {"a": 1}},
             "last_try napis": {"last_try": "abc"}, "provider lista": {"provider": ["x"]}, "user liczba": {"user": 7}}
    for tag, patch in cases.items():
        rt.osd._store = Mem({**base, **patch}); await rt.osd.async_load()
        _, e1 = safe(lambda: rt.osd.status(NOW))
        _, e2 = safe(lambda: rt.osd.summary(energybill.clean_cfg(None), rt.billhours.hours, NOW))
        rt.osd._start = lambda now: None
        try:
            await rt.osd.tick(NOW); e3 = None
        except Exception as e:  # noqa: BLE001
            e3 = repr(e)
        check(f"operator, {tag}: status, rachunek i tick bez błędu", not (e1 or e2 or e3), (e1, e2, e3))
    rt.osd._store = Mem(dict(base)); await rt.osd.async_load()
    check("operator: dobry zapis bez zmian", rt.osd.data == base, {k: rt.osd.data.get(k) for k in base if rt.osd.data.get(k) != base[k]})
    rt.osd._store = Mem({**base, "days": {"2026-12-20": [1.0, 2.0, 1.0, 2.0], "2026-12-19": "zle"}}); await rt.osd.async_load()
    check("operator: zła doba odpada, dobra i hasło zostają", list(rt.osd.data["days"]) == ["2026-12-20"] and rt.osd.data["password"] == "sekret")

    # ---- konto PGE
    pbase = {"email": "jan@example.com", "password": "sekret", "device_id": "d1", "dismissed": [["2026-01-01", "2026-01-31"]], "account_id": 1,
             "accounts": [{"id": 1, "label": "Konto"}], "amount": 99.0, "due": "2026-12-28", "bank_kwh": 120.0,
             "invoices": [{"from": "2026-10-01", "to": "2026-11-30", "import_kwh": 4.0, "export_kwh": 1.0}],
             "last_ok": NOW.timestamp(), "next_ts": NOW.timestamp() + 1e5, "last_try": NOW.timestamp(), "error": "", "need_login": False}
    cases = {"konto bez id": {"accounts": [{"label": "x"}]}, "konto liczbą": {"accounts": [5]}, "konta napisem": {"accounts": "abc"},
             "kwota słownik": {"amount": {"a": 1}}, "kwota lista": {"amount": [1]}, "kwota nieskończona": {"amount": float("inf")},
             "termin liczbą": {"due": 5}, "last_ok ogromny": {"last_ok": 1e308}, "next_ts słownik": {"next_ts": {}},
             "faktury liczbą": {"invoices": 7}, "odrzucone liczbą": {"dismissed": 7}, "e-mail lista": {"email": ["a"]}}
    for tag, patch in cases.items():
        rt.pge._store = Mem({**pbase, **patch}); await rt.pge.async_load()
        _, e1 = safe(lambda: rt.pge.status(NOW))
        r2, e2 = safe(lambda: rt.pge.summary())
        try:
            await rt.pge.tick(NOW); await settle(hass); e3 = None
        except Exception as e:  # noqa: BLE001
            e3 = repr(e)
        check(f"PGE, {tag}: status, skrót i tick bez błędu", not (e1 or e2 or e3), (e1, e2, e3))
    rt.pge._store = Mem(dict(pbase)); await rt.pge.async_load()
    check("PGE: dobry zapis bez zmian", rt.pge.data == pbase, {k: rt.pge.data.get(k) for k in pbase if rt.pge.data.get(k) != pbase[k]})

    # ---- Rachunek działa, nawet gdy dodatek z konta rzuci wyjątek
    rt.osd.summary = lambda *a: 1 / 0
    rt.pge.summary = lambda: 1 / 0
    r, e = safe(rt.energybill_payload)
    check("Rachunek mimo błędu licznika operatora i PGE", e is None and r and r["osd"] is None and r["pge"] is None, e)

    # ---- oś planu, strażnicy PV i temperatur, skrzynka
    day = NOW.date().isoformat()
    for tag, snaps in (("sloty liczbami", {day: {"6": 1.0, "12": 2.0}}), ("doba listą", {day: [1]}), ("doba liczbą", {day: 3})):
        _, e1 = safe(lambda: planstory.view(snaps, NOW.date()))
        _, e2 = safe(lambda: planstory.take(snaps, NOW.date(), 19, {}, ()))
        check(f"oś planu, {tag}", not (e1 or e2), (e1, e2))
    for tag, junk in (("liczba", 5), ("lista", [1]), ("zły środek", {"days": 5, "streak": "x", "last_ts": "abc", "now": 3}),
                      ("zła doba", {"days": {day: 5, "2026-12-01": [1]}, "streak": {"p1": "x"}})):
        for name, key, run in (("PV", "pvwatch", lambda st: (pvwatch.sample(st, NOW.timestamp(), day, 500.0, 600.0, 1100.0, 300.0, 310.0),
                                                               pvwatch.seen_max(st, "p1", day))),
                               ("temperatury", "vtwatch", lambda st: (vtwatch.sample(st, day, {"t_dc": 40.0}), vtwatch.view(st, NOW.date())))):
            rt.state[key] = junk if not isinstance(junk, dict) else {k: v for k, v in junk.items()}
            state_guard.sanitize(rt.state)
            _, e = safe(lambda: run(rt.state.setdefault(key, {})))
            check(f"strażnik {name}, {tag}", e is None, e)
    good_pv = {}
    pvwatch.sample(good_pv, NOW.timestamp(), day, 500.0, 600.0, 1100.0, 300.0, 310.0)
    good_vt = {}
    vtwatch.sample(good_vt, day, {"t_dc": 40.0})
    rt.state["pvwatch"], rt.state["vtwatch"] = dict(good_pv), dict(good_vt)
    state_guard.sanitize(rt.state)
    check("strażnik: dobre dane PV i temperatur bez zmian", rt.state["pvwatch"] == good_pv and rt.state["vtwatch"] == good_vt, (rt.state["pvwatch"], rt.state["vtwatch"]))
    for n in (float("inf"), float("nan"), "abc", [1]):
        st = {"inbox": [{"id": 1, "ts": NOW.timestamp(), "kind": "x", "title": "t", "message": "m", "level": "info", "n": n}]}
        _, e = safe(lambda: inbox.add(st, "x", "t", "m", "info", ts=NOW.timestamp()))
        check(f"skrzynka: licznik powtórek {n!r}", e is None, e)

    # ---- ustawienia rachunku i floty: pole listowe z liczbą zamiast listy
    for junk in (True, 5, 3.5, "abc", {"a": 1}):
        _, e1 = safe(lambda: energybill.clean_cfg({"readings": junk, "zones": junk}))
        _, e2 = safe(lambda: energybill.clean_cfg({"zones": [{"name": "n", "hours": "1-3", "price": 1, "months": junk}]}))
        check(f"ustawienia rachunku: {junk!r} zamiast listy", not (e1 or e2), (e1, e2))
        _, e3 = safe(lambda: fleet.sanitize({"clusters": junk, "inverters": junk, "batteries": junk}))
        check(f"flota: {junk!r} zamiast listy", e3 is None, e3)

    # ---- napięcie sieci, nauka dnia, szybkie akcje, właściciel ładowania z sieci
    for tag, junk in (("liczba", 5), ("zły środek", {"days": 5, "buf": "x", "last_ts": "abc", "streak": "x"}),
                      ("zła doba", {"days": {day: 5}, "buf": [1, [1], ["a", 2]], "margin": {}})):
        for name, key, run in (("napięcia sieci", "gridwatch", lambda st: (gridwatch.record(st, day, gridwatch.sample(st, NOW.timestamp(), [230.0])),
                                                                          gridwatch.view(st, NOW.date()))),
                               ("nauki dnia", "daylearn", lambda st: (daylearn.sample(st, day, 20, NOW.timestamp(), 10.0, 500.0, 10.0),
                                                                      daylearn.close_day(st, day, 80.0)))):
            rt.state[key] = junk if not isinstance(junk, dict) else dict(junk)
            state_guard.sanitize(rt.state)
            _, e = safe(lambda: run(rt.state.setdefault(key, {})))
            check(f"zapis {name}, {tag}", e is None, e)
    good_g, good_d = {}, {}
    gridwatch.record(good_g, day, gridwatch.sample(good_g, NOW.timestamp(), [231.0]))
    daylearn.sample(good_d, day, 20, NOW.timestamp(), 10.0, 500.0, 10.0); daylearn.close_day(good_d, day, 80.0)
    rt.state["gridwatch"], rt.state["daylearn"] = dict(good_g), dict(good_d)
    state_guard.sanitize(rt.state)
    check("dobre dane napięcia i nauki bez zmian", rt.state["gridwatch"] == good_g and rt.state["daylearn"] == good_d, (rt.state["gridwatch"], rt.state["daylearn"]))
    for tag, q in (("nieznana akcja", {"a": 5}), ("wpis liczbą", {"sell": 5}), ("nieznana akcja ze słownikiem", {"a": {"until": 1}})):
        rt.state["quick"] = q
        try:
            await rt.quick_tick(NOW); e = None
        except Exception as ex:  # noqa: BLE001
            e = repr(ex)
        check(f"szybkie akcje, {tag}", e is None, e)
    for junk in ({"ts": "x"}, {"a": 1}, 5):
        rt.state["gc_origin"] = junk
        state_guard.sanitize(rt.state)
        try:
            await rt._mismatch_check(NOW); e = None
        except Exception as ex:  # noqa: BLE001
            e = repr(ex)
        check(f"właściciel ładowania z sieci {junk!r}", e is None and rt.state.get("gc_origin") is None, (e, rt.state.get("gc_origin")))
    rt.state["gc_origin"] = {"src": "x", "ts": NOW.timestamp()}
    state_guard.sanitize(rt.state)
    check("dobry właściciel ładowania zostaje", rt.state["gc_origin"] == {"src": "x", "ts": NOW.timestamp()})


from custom_components.bms_komp_dec import energybill, fleet, gridwatch, daylearn
asyncio.run(main())
print(f"CORRUPT_STORES PASS={common.PASS} FAIL={common.FAIL}")
