"""Planowane wyłączenia: adres z lokalizacji HA, operator, zgoda użytkownika, ładowanie do 100% w tanich godzinach, bez sprzedaży,
wstrzymanie baterii do zaniku sieci; przełożenie i odwołanie; nic bez zgody."""
import asyncio, sys, types
from datetime import datetime, timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
from custom_components.bms_komp_dec import outagewatch as OW, batteryhold as BH
from custom_components.bms_komp_dec.outages.geocoding import GeocodedPlace
from custom_components.bms_komp_dec.outages.matching import MatchedOutage, Proximity
from custom_components.bms_komp_dec.outages.models import Outage, OutageKind, TimeWindow
from custom_components.bms_komp_dec.outages.operators import Report, Coverage

D = lambda d, h, m=0: datetime(2026, 12, d, h, m, tzinfo=TZ)


def outage(oid, *windows, kind=OutageKind.PLANNED, prox=Proximity.ADDRESS, revoked=False, desc="Przykładowa 1-20"):
    o = Outage(id=oid, uuid=None, kind=kind, type_code=2, region_id="1", region_name="Puławy", description=desc,
               windows=tuple(TimeWindow(a, b) for a, b in windows), revoked=revoked, revocation_reason=None, addresses=(), area=(),
               created_at=None, updated_at=None)
    return MatchedOutage(o, prox)


PLACE = GeocodedPlace(city="Przykładowo", city_id="0000000", commune_id="000000", street="Lipowa", street_id="11000", house_number="7",
                      postal_code="00-000", latitude=52.0, longitude=19.0, voivodeship="lubelskie", county="przykładowy", commune="Przykładowo")


class Geo:
    def __init__(self): self.calls = []; self.fail = False
    async def async_reverse(self, lat, lon):
        self.calls.append(("reverse", round(lat, 4), round(lon, 4)))
        if self.fail: raise OSError("brak sieci")
        return [PLACE]
    async def async_find(self, q):
        self.calls.append(("find", q)); return [PLACE]


class Op:
    def __init__(self, key, serves=True):
        self.key, self.serves = key, serves
        self.name = {"pge": "PGE Dystrybucja", "tauron": "Tauron Dystrybucja"}.get(key, key)
        self.outages_page = "https://example.invalid"; self.found = []; self.fail = False; self.updates = 0
    async def async_serves(self, loc): return self.serves
    def watch(self, loc, state):
        op = self
        class W:
            state = {"region_id": "1"}
            async def async_update(self_w):
                op.updates += 1
                if op.fail: raise OSError("operator milczy")
                return Report(outages=tuple(op.found), fetched_at=D(23, 8), skipped=0, published=len(op.found), coverage=Coverage.SERVED)
        return W()


def env(now=D(23, 12), soc=40.0, grid_charge=True, coords=(52.0001, 19.0001), ops=None, cfg=None, enable=True):
    at(*now.timetuple()[:6])
    hass, c, opt, rt = build(); S = hass.states
    S.set(c.config["soc"], soc)
    if not grid_charge: S.set("switch.bms_grid_charge_enabled", "off")
    hass.config = types.SimpleNamespace(latitude=coords[0], longitude=coords[1])
    opt.config.update({"battery_capacity_kwh": 10.0, "max_charge_power_w": 3000, **(cfg or {})})
    opt.tariff = types.SimpleNamespace(get_price=lambda dt: 0.60 if (dt.hour >= 22 or dt.hour < 6) else 1.25, sample=lambda: None)
    geo = Geo()
    ops = ops or {"pge": Op("pge"), "tauron": Op("tauron", serves=False)}
    rt.outage_watch = OW.OutageWatch(rt, geocoder=geo, operators=ops)
    opt._grid_chg_kw = lambda: 3.0
    if enable:
        rt.outage_watch.set_config(enabled=True)
    return hass, rt, geo, ops


def ov(rt, kind=None):
    return [o for o in rt.state.get("overrides") or [] if kind in (None, o["kind"])]


def sent(rt):
    return [m for m in (rt.state.get("inbox") or []) if m.get("kind") == "planned_outage"]


async def step(rt, when):
    at(*when.timetuple()[:6])
    await rt.outage_watch.tick(when)


# ---------------------------------------------------------------- czyste funkcje
found = [outage("a", (D(24, 10), D(24, 14))),
         outage("fail", (D(24, 10), D(24, 14)), kind=OutageKind.FAILURE),
         outage("other", (D(24, 10), D(24, 14)), prox=Proximity.SAME_STREET),
         outage("rev", (D(24, 10), D(24, 14)), revoked=True),
         outage("old", (D(22, 10), D(22, 14))),
         outage("far", (D(31, 10), D(31, 14))),
         outage("two", (D(25, 8), D(25, 9)), (D(26, 8), D(26, 9)), prox=Proximity.UNCERTAIN)]
items = OW.outage_items(found, D(23, 12))
check("tylko planowane, dotyczące adresu, przyszłe, do 7 dni", [i["id"] for i in items] == ["a", "two", "two"], [i["id"] for i in items])
check("osobne okna, niepewne oznaczone", items[1]["uncertain"] and items[1]["start"] != items[2]["start"] and not items[0]["uncertain"])
check("klucz = numer + początek (przełożone pyta od nowa)", items[0]["key"] == "a@" + D(24, 10).isoformat())

price = lambda dt: 0.60 if (dt.hour >= 22 or dt.hour < 6) else 1.25
start = D(24, 10).timestamp()
t = OW.charge_start(D(23, 20).timestamp(), start, soc=40, cap=10, kw=3.0, eff=0.9, price_fn=price, tz=TZ)
check("ładowanie w tanich godzinach, możliwie blisko wyłączenia", datetime.fromtimestamp(t, TZ) == D(24, 3), datetime.fromtimestamp(t, TZ))
t = OW.charge_start(D(24, 9, 30).timestamp(), start, soc=40, cap=10, kw=3.0, eff=0.9, price_fn=price, tz=TZ)
check("mało czasu: ładuj od razu", t == D(24, 9, 30).timestamp())
check("bateria pełna: nie ładuj", OW.charge_start(D(23, 20).timestamp(), start, 99.7, 10, 3.0, 0.9, price, TZ) is None)
t = OW.charge_start(D(23, 8).timestamp(), D(24, 23).timestamp(), 40, 10, 3.0, 0.9, price, TZ)
check("nie wcześniej niż 14 h przed wyłączeniem", t >= D(24, 9).timestamp(), datetime.fromtimestamp(t, TZ))


async def main():
    # ------------------------------------------------ domyślnie wyłączone: lokalizacja nigdzie nie wychodzi
    hass, rt, geo, ops = env(enable=False)
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12))
    check("świeża instalacja: wyłączone, zero ruchu w sieci", not geo.calls and ops["pge"].updates == 0 and not rt.outage_watch.view(D(23, 12))["enabled"])
    # ------------------------------------------------ wykrycie i pytanie
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12))
    v = rt.outage_watch.view(D(23, 12))
    check("adres z lokalizacji serwera HA", geo.calls == [("reverse", 52.0001, 19.0001)] and v["address"].startswith("Przykładowo, Lipowa 7"), (geo.calls, v.get("address")))
    check("operator wykryty", v["operator"] == "pge" and v["operator_auto"], v.get("operator"))
    check("pyta o zgodę", [i["status"] for i in v["items"]] == ["ask"], v["items"])
    check("jedno powiadomienie z terminem", len(sent(rt)) == 1 and "24.12" in sent(rt)[0]["message"] and "10:00" in sent(rt)[0]["message"], sent(rt))
    check("bez zgody nic nie steruje", not ov(rt) and not rt.outage_watch.hold_hours(D(24, 4)))
    await step(rt, D(23, 16))
    check("bez duplikatu powiadomienia; nie odpytuje w kółko", len(sent(rt)) == 1 and ops["pge"].updates == 2 and len(geo.calls) == 1, (len(sent(rt)), ops["pge"].updates, geo.calls))
    await step(rt, D(23, 16, 1))
    check("między sprawdzeniami bez ruchu w sieci", ops["pge"].updates == 2)
    # ------------------------------------------------ zgoda
    key = v["items"][0]["key"]
    rt.outage_watch.decide(key, True)
    await step(rt, D(23, 20))
    check("po zgodzie czeka na tanie godziny", not ov(rt), ov(rt))
    await step(rt, D(24, 3, 0))
    ch = ov(rt, "charge")
    check("o 3:00 ładowanie do 100% do początku wyłączenia", len(ch) == 1 and ch[0]["target"] == 100 and ch[0]["end"] == D(24, 10).timestamp() and ch[0]["start"] <= D(24, 3).timestamp(), ch)
    ns = ov(rt, "no_sell")
    check("i nie sprzedaje do końca wyłączenia", len(ns) == 1 and ns[0]["end"] == D(24, 14).timestamp(), ns)
    hrs = rt.outage_watch.hold_hours(D(24, 5))
    check("trzyma baterię od startu ładowania do wyłączenia", "2026-12-24T05:00:00" in hrs and "2026-12-24T09:00:00" in hrs and "2026-12-24T10:00:00" not in hrs, hrs)
    await step(rt, D(24, 3, 1))
    check("nie dokłada kolejnych nadpisań", len(ov(rt)) == 2, ov(rt))
    # ------------------------------------------------ usunięte ręcznie nadpisanie nie wraca
    rt.override_remove(ch[0]["id"])
    await step(rt, D(24, 4))
    check("ręcznie usunięte ładowanie nie wraca", not ov(rt, "charge"), ov(rt))
    # ------------------------------------------------ po wyłączeniu sprząta
    await step(rt, D(24, 14, 1))
    check("po wyłączeniu koniec", not rt.outage_watch.view(D(24, 14, 1))["items"] and not rt.outage_watch.hold_hours(D(24, 14, 1)))

    # ------------------------------------------------ przełożenie i odwołanie
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12)); rt.outage_watch.decide("a@" + D(24, 10).isoformat(), True)
    await step(rt, D(24, 3))
    check("przygotowane", len(ov(rt)) == 2)
    ops["pge"].found = [outage("a", (D(24, 12), D(24, 16)))]
    await step(rt, D(24, 7))
    v = rt.outage_watch.view(D(24, 7))
    check("przełożone: stare nadpisania zdjęte, pyta od nowa", not ov(rt) and [i["status"] for i in v["items"]] == ["ask"] and v["items"][0]["start"] == D(24, 12).isoformat(), (ov(rt), v["items"]))
    rt.outage_watch.decide(v["items"][0]["key"], True)
    await step(rt, D(24, 8, 0))
    ops["pge"].fail = True
    await step(rt, D(24, 11, 30))
    v = rt.outage_watch.view(D(24, 11, 30))
    check("błąd operatora: niczego nie kasujemy", [i["status"] for i in v["items"]] == ["yes"] and v["error"], v)
    ops["pge"].fail = False; ops["pge"].found = []
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12)); rt.outage_watch.decide("a@" + D(24, 10).isoformat(), True)
    await step(rt, D(24, 3))
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)), revoked=True)]
    await step(rt, D(24, 7))
    check("odwołane: nadpisania zdjęte, bez trzymania, informacja", not ov(rt) and not rt.outage_watch.hold_hours(D(24, 7)) and any("odwoł" in m["message"].lower() or "odwoł" in m["title"].lower() for m in sent(rt)), (ov(rt), sent(rt)))

    # ------------------------------------------------ odmowa
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12)); rt.outage_watch.decide("a@" + D(24, 10).isoformat(), False)
    await step(rt, D(24, 3))
    check("„nie teraz”: nic nie robi", not ov(rt) and not rt.outage_watch.hold_hours(D(24, 4)))
    try:
        rt.outage_watch.decide("nieznany", True); check("nieznane wyłączenie: błąd", False)
    except ValueError:
        check("nieznane wyłączenie: błąd", True)

    # ------------------------------------------------ zakaz ładowania z sieci w ustawieniach
    hass, rt, geo, ops = env(grid_charge=False)
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12)); rt.outage_watch.decide("a@" + D(24, 10).isoformat(), True)
    await step(rt, D(24, 3))
    check("ładowanie z sieci wyłączone: nie ładuje, ale nie sprzedaje i trzyma", not ov(rt, "charge") and ov(rt, "no_sell") and rt.outage_watch.hold_hours(D(24, 4))
          and "sieci" in rt.outage_watch.view(D(24, 3))["items"][0]["note"], (ov(rt), rt.outage_watch.view(D(24, 3))["items"]))

    # ------------------------------------------------ lokalizacja, ręczne ustawienia, wyłącznik
    hass, rt, geo, ops = env(coords=(52.3731, 4.8903))
    await step(rt, D(23, 12))
    v = rt.outage_watch.view(D(23, 12))
    check("lokalizacja poza Polską: nic nie wysyła, prosi o adres", not geo.calls and ops["pge"].updates == 0 and "adres" in v["error"], (geo.calls, v["error"]))
    rt.outage_watch.set_config(address="Przykładowo, Lipowa 7")
    await step(rt, D(23, 12, 1))
    check("ręczny adres działa od razu", geo.calls == [("find", "Przykładowo, Lipowa 7")] and ops["pge"].updates == 1, (geo.calls, ops["pge"].updates))
    hass, rt, geo, ops = env(ops={"pge": Op("pge", serves=None), "tauron": Op("tauron", serves=None)})
    await step(rt, D(23, 12))
    v = rt.outage_watch.view(D(23, 12))
    check("operator niepewny: prosi o wybór, nie zgaduje", not v["operator"] and "operator" in v["error"].lower() and ops["pge"].updates == 0, v)
    rt.outage_watch.set_config(operator="tauron")
    await step(rt, D(23, 12, 1))
    check("operator wybrany ręcznie", ops["tauron"].updates == 1 and rt.outage_watch.view(D(23, 12, 1))["operator"] == "tauron")
    try:
        rt.outage_watch.set_config(operator="obcy"); check("nieznany operator: błąd", False)
    except ValueError:
        check("nieznany operator: błąd", True)
    hass, rt, geo, ops = env(ops={"pge": Op("pge", serves=None), "tauron": Op("tauron", serves=None)})
    rt.pge = types.SimpleNamespace(connected=True)
    await step(rt, D(23, 12))
    check("połączone konto PGE podpowiada operatora", rt.outage_watch.view(D(23, 12))["operator"] == "pge" and ops["pge"].updates == 1)
    hass, rt, geo, ops = env()
    rt.outage_watch.set_config(enabled=False)
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12))
    check("wyłączone: zero ruchu w sieci", not geo.calls and ops["pge"].updates == 0 and not rt.outage_watch.view(D(23, 12))["items"])
    hass, rt, geo, ops = env()
    await step(rt, D(23, 12))
    hass.config.latitude = 50.0647; hass.config.longitude = 19.945
    await step(rt, D(23, 16))
    check("zmiana lokalizacji HA: adres wykrywany od nowa", [c[0] for c in geo.calls] == ["reverse", "reverse"])
    hass, rt, geo, ops = env()
    geo.fail = True
    await step(rt, D(23, 12))
    check("geokoder nie odpowiada: błąd w widoku, bez wyjątku", rt.outage_watch.view(D(23, 12))["error"])

    # ------------------------------------------------ wstrzymanie baterii widzi godziny wyłączenia także bez przełącznika „wstrzymanie”
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12)); rt.outage_watch.decide("a@" + D(24, 10).isoformat(), True)
    await step(rt, D(24, 3))
    at(2026, 12, 24, 5, 30)
    plan, forced = rt.battery_hold._effective_plan(D(24, 5, 30))  # noqa: SLF001
    check("wstrzymanie: plan zawiera godziny wyłączenia", forced and BH.hold_now(plan, D(24, 5, 30)), plan)
    plan, forced = rt.battery_hold._effective_plan(D(24, 11))  # noqa: SLF001
    check("po rozpoczęciu wyłączenia nie trzyma", not forced)

async def household():
    hass, rt, geo, ops = env()
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    await step(rt, D(23, 12))
    w = rt.outage_watch
    check("karta domowników: jutro, też bez zgody", w.household_line(D(23, 12)) == "Jutro 10:00–14:00 nie będzie prądu (planowane wyłączenie).", w.household_line(D(23, 12)))
    check("karta: w dniu wyłączenia", w.household_line(D(24, 8)).startswith("Dziś 10:00–14:00"))
    check("karta: w trakcie", w.household_line(D(24, 11)) == "Trwa planowane wyłączenie prądu (do 14:00) — nie włączaj dużych urządzeń.", w.household_line(D(24, 11)))
    check("karta: po wyłączeniu nic", w.household_line(D(24, 15)) is None and w.household_line(D(21, 12)) is None)
    await rt.homecard_tick(D(23, 12))
    check("karta: tekst trafia do atrybutów podpowiedzi", "10:00–14:00" in str(rt.home_advice().get("outage")), rt.home_advice())
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)), prox=Proximity.UNCERTAIN)]
    await step(rt, D(23, 16))
    check("karta: niepewne = „może nie być”", "może nie być prądu" in w.household_line(D(23, 16)), w.household_line(D(23, 16)))

    # ------------------------------------------------ usługi panelu
    hass, rt, geo, ops = env(enable=False)
    ops["pge"].found = [outage("a", (D(24, 10), D(24, 14)))]
    common.pkg._register_services(hass)
    common.pkg._get_runtime = lambda h: rt
    handlers = {n: h for (dd, n), (h, _r) in hass.services.handlers.items() if dd == "bms_komp_dec"}
    check("trzy usługi", {"outage_watch_get", "outage_watch_set", "outage_decision"} <= set(handlers), sorted(handlers)[:5])

    class Call:
        def __init__(self, **data): self.data = data; self.context = None
    async def admin(h, call): return None
    async def not_admin(h, call): raise PermissionError("tylko admin")
    common.pkg._require_admin = not_admin
    v = await handlers["outage_watch_get"](Call())
    check("podgląd dla każdego", v["enabled"] is False and v["items"] == [] and [o["key"] for o in v["operators"]] == ["pge", "tauron"], v)
    for name, data in (("outage_watch_set", {"enabled": True}), ("outage_decision", {"key": "x", "approve": True})):
        try:
            await handlers[name](Call(**data)); check(f"{name}: tylko administrator", False)
        except PermissionError:
            check(f"{name}: tylko administrator", True)
    check("zwykły użytkownik nic nie włączył", not rt.outage_watch.enabled and not geo.calls)
    common.pkg._require_admin = admin
    v = await handlers["outage_watch_set"](Call(enabled=True))
    check("włączenie od razu sprawdza i pokazuje", v["enabled"] and [i["status"] for i in v["items"]] == ["ask"] and v["address"].startswith("Przykładowo"), v)
    v = await handlers["outage_decision"](Call(key=v["items"][0]["key"], approve=True))
    check("zgoda przez usługę", [i["status"] for i in v["items"]] == ["yes"], v)
    for data in ({"enabled": "tak"}, {"operator": "obcy"}, {}):
        try:
            await handlers["outage_watch_set"](Call(**data)); check(f"złe dane {data}: błąd", False)
        except common.pkg.HomeAssistantError:
            check(f"złe dane {data}: błąd", True)
    for data in ({"key": "nie ma", "approve": True}, {"key": v["items"][0]["key"], "approve": "tak"}):
        try:
            await handlers["outage_decision"](Call(**data)); check("złe dane decyzji: błąd", False)
        except common.pkg.HomeAssistantError:
            check("złe dane decyzji: błąd", True)

asyncio.run(main())
asyncio.run(household())
print("OUTAGEWATCH", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
