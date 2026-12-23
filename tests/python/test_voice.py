"""Pytania głosowe przez Assist: odpowiedzi po polsku (bez sterowania), plik zdań dodawany tylko po włączeniu, usługa dla administratora."""
import asyncio, os, sys, tempfile, types
from datetime import timedelta
sys.path.insert(0, ".")
import common
from common import *   # noqa
import yaml

intent_mod = types.ModuleType("homeassistant.helpers.intent")


class IntentHandler:
    """Jak w Home Assistant: slot_schema jest właściwością bez settera (zwykłe przypisanie rzuca AttributeError)."""

    @property
    def slot_schema(self):
        return None


class _Response:
    def async_set_speech(self, text):
        self.speech = text


registered = []
intent_mod.IntentHandler = IntentHandler
intent_mod.async_register = lambda hass, h: registered.append(h)
sys.modules["homeassistant.helpers.intent"] = intent_mod
sys.modules["homeassistant.helpers"].intent = intent_mod

import custom_components.bms_komp_dec as integ
from custom_components.bms_komp_dec import voice, intent as platform

NOW = at(2026, 12, 23, 12, 0, 0)
ITEM = {"id": "a", "name": "Pralka", "category": "washer", "state": "now", "reason": "ze słońca", "from": None}
ADV = {"items": [ITEM, {"id": "b", "name": "Zmywarka", "category": "dishwasher", "state": "wait", "reason": "za mało zapasu w baterii, potem słońce", "from": "2026-12-23T13:00:00+01:00"},
                 {"id": "c", "name": "Suszarka", "category": "dryer", "state": "wait", "reason": "za mało zapasu w baterii, potem tani prąd", "from": "2026-12-24T10:00:00+01:00"}],
       "spare_kwh": 3.4, "cheap_now": True, "updated": NOW.isoformat()}


async def main():
    hass, c, opt, rt = build()
    common.stubs.CLOCK["now"] = NOW
    opt.config["battery_capacity_kwh"] = 20.0
    hass.states.set(c.config["soc"], 67)
    rt._home_advice = dict(ADV)
    c.data = {"energy_pv_today": 12.0, "pv_power": 3300.0, "stale_sources": []}

    t = voice.battery(rt, NOW)
    check("bateria: procent, energia i zapas", "67 procent" in t and "13,4 kilowatogodziny" in t and "3,4 kilowatogodziny" in t, t)
    t = voice.can_run(rt, "washer", NOW)
    check("pralka: tak, z powodem", t.startswith("Tak") and "Pralka" in t and "ze słońca" in t, t)
    t = voice.can_run(rt, "dishwasher", NOW)
    check("zmywarka: poczekaj do 13:00", t.startswith("Lepiej poczekaj") and "13:00" in t and "jutro" not in t, t)
    t = voice.can_run(rt, "dryer", NOW)
    check("suszarka: jutro o 10:00", "jutro około 10:00" in t, t)
    rt._home_advice = dict(ADV, items=[dict(ITEM, state="running")])
    check("pracuje: mówi, że pracuje", "właśnie pracuje" in voice.can_run(rt, "washer", NOW))
    check("urządzenia nie ma na liście", "Nie mam" in voice.can_run(rt, "dryer", NOW))
    rt._home_advice = dict(ADV, updated=(NOW - timedelta(minutes=30)).isoformat())
    check("nieświeże podpowiedzi: nie zgaduje", "świeżych danych" in voice.can_run(rt, "washer", NOW))
    rt._home_advice = None
    check("brak podpowiedzi: nie zgaduje", "świeżych danych" in voice.can_run(rt, "washer", NOW))
    rt._home_advice = dict(ADV, outage="Trwa planowane wyłączenie prądu (do 14:00) — nie włączaj dużych urządzeń.")
    rt.outage_watch.household_line = lambda now: "Trwa planowane wyłączenie prądu (do 14:00) — nie włączaj dużych urządzeń."
    t = voice.can_run(rt, "washer", NOW)
    check("w trakcie wyłączenia nie mówi „tak”", not t.startswith("Tak") and "Trwa planowane wyłączenie" in t, t)
    rt.outage_watch.household_line = lambda now: "Jutro 10:00–14:00 nie będzie prądu (planowane wyłączenie)."
    t = voice.can_run(rt, "washer", NOW)
    check("zapowiedź dopowiada na końcu", t.startswith("Tak") and t.endswith("(planowane wyłączenie)."), t)

    t = voice.pv_today(rt)
    check("produkcja dziś", "12 kilowatogodzin" in t and "3,3 kilowata" in t, t)
    c.data = {}
    check("brak licznika: mówi wprost", "Nie mam" in voice.pv_today(rt))
    rt.buy_price = lambda: 1.2345
    rt._home_advice = dict(ADV)
    t = voice.price(rt, NOW)
    check("cena prądu", "1,23 złotego" in t and "tani" in t, t)
    rt.buy_price = lambda: None; rt.model_buy_price = lambda: None
    check("brak ceny", "Nie mam" in voice.price(rt, NOW))

    rt.outage_watch.view = lambda now: {"enabled": False, "items": []}
    check("wyłączenia: wykrywanie wyłączone", "wyłączone" in voice.outage(rt, NOW))
    rt.outage_watch.view = lambda now: {"enabled": True, "items": []}
    check("wyłączenia: brak zapowiedzi", "Nie mam zapowiedzi" in voice.outage(rt, NOW))
    rt.outage_watch.view = lambda now: {"enabled": True, "items": [{"when": "24.12 10:00–14:00", "uncertain": True}]}
    t = voice.outage(rt, NOW)
    check("wyłączenia: termin i niepewność", "24.12 10:00–14:00" in t and "może" in t.lower(), t)

    # intencje: każde zdanie ma obsługę i odpowiada
    await platform.async_setup_intents(hass)
    names = {h.intent_type for h in registered}
    doc = yaml.safe_load(voice.SENTENCES)
    check("tylko „czy mogę włączyć” ma parametr urządzenia", {h.intent_type: h.slot_schema for h in registered if h.slot_schema} == {"BmsCzyMoge": {"bms_urzadzenie": str}})
    check("każda intencja ze zdań ma obsługę (i odwrotnie)", doc["language"] == "pl" and set(doc["intents"]) == names and len(names) == 5, (names, list(doc["intents"])))

    class Obj:
        def __init__(self, slots): self.hass, self.slots = hass, slots
        def create_response(self): return _Response()

    rt._home_advice = dict(ADV); rt.outage_watch.household_line = lambda now: None
    integ._get_runtime = lambda h: rt
    by = {h.intent_type: h for h in registered}
    r = await by["BmsCzyMoge"].async_handle(Obj({"bms_urzadzenie": {"value": "washer"}}))
    check("obsługa intencji zwraca mowę", r.speech.startswith("Tak"), r.speech)
    integ._get_runtime = lambda h: None
    r = await by["BmsBateria"].async_handle(Obj({}))
    check("EMS nie działa: komunikat zamiast błędu", "nie działa" in r.speech, r.speech)
    integ._get_runtime = lambda h: rt

    # plik zdań: tylko po włączeniu, nie nadpisuje cudzego, usuwa tylko swój
    tmp = tempfile.mkdtemp()
    hass.config = types.SimpleNamespace(path=lambda *p: os.path.join(tmp, *p))
    path = os.path.join(tmp, "custom_sentences", "pl", "bms_komp_dec.yaml")
    await rt.voice_start()
    check("domyślnie wyłączone: żadnego pliku", not os.path.exists(path))
    v = await rt.voice_set(True)
    check("włączenie tworzy plik ze zdaniami", v["enabled"] and os.path.exists(path) and yaml.safe_load(open(path))["language"] == "pl" and v["error"] == "", v)
    check("i przeładowuje Assist", any(x[0:2] == ("conversation", "reload") for x in hass.services.calls), hass.services.calls[-3:])
    open(path, "w").write("# stara wersja\n" + voice.MARKER + "\nlanguage: pl\n")
    await rt.voice_start()
    check("po restarcie odświeża własny plik", open(path).read() == voice.SENTENCES)
    v = await rt.voice_set(False)
    check("wyłączenie usuwa plik", not v["enabled"] and not os.path.exists(path), v)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write("language: pl\nintents: {}\n")
    v = await rt.voice_set(True)
    check("cudzego pliku nie nadpisuje i mówi dlaczego", "już istnieje" in v["error"] and open(path).read().startswith("language") and v["enabled"] is False, v)
    await rt.voice_set(False)
    check("ani nie usuwa", os.path.exists(path))


asyncio.run(main())
print("VOICE", common.PASS, "ok,", common.FAIL, "fail")
raise SystemExit(1 if common.FAIL else 0)
