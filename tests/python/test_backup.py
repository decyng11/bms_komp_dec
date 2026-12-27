"""Kopia systemu: wybór części, hasła tylko na życzenie, suma kontrolna, podgląd, przywracanie bez nadpisania przez stary obiekt, bezpieczny falownik."""
import asyncio, base64, copy, gzip, json, types
import common
from common import build, check
from custom_components.bms_komp_dec import backup as B, helpers as H, blackbox as X, records as R, settingsio

DISK = {}
class DiskStore:
    def __init__(self, hass, version, key, private=False, **k): self.version, self.key = version, key; self.data = None
    async def async_load(self): return copy.deepcopy(DISK.get(self.key))
    async def async_save(self, data): DISK[self.key] = json.loads(json.dumps(data))
    def async_delay_save(self, fn, delay=0): PENDING.append((self.key, fn))
PENDING = []
H.Store = DiskStore
import sys; sys.modules["homeassistant.helpers.storage"].Store = DiskStore

class Entry:
    def __init__(self, eid, title, data, options=None): self.entry_id, self.title, self.data, self.options = eid, title, data, options or {}

def env(cfg=None, inv=True):
    hass, c, opt, rt = build(); hass.data = {}
    async def ex(fn, *a): return fn(*a)
    hass.async_add_executor_job = ex; flows = []; reloads = []
    entries = [Entry("e1", "EMS", {"soc": "sensor.inverter_battery", "tariff_preset": "pge_g12w", "pstryk_api_key": "TAJNE", **(cfg or {})})]
    if inv: entries.append(Entry("i1", "Inverter", {"kind": "inverter"}, {"host": "192.168.1.50", "allow_write": True}))
    async def init(d, context=None, data=None): flows.append(data); return {"type": "create_entry"}
    async def reload(eid): reloads.append(eid)
    hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: entries, async_get_entry=lambda i: next(e for e in entries if e.entry_id == i), flow=types.SimpleNamespace(async_init=init),
                                                async_reload=reload, async_update_entry=lambda e, options=None: (setattr(e, "options", options), reloads.append("opt")))
    S = hass.states; S.set("select.inverter_work_mode", "Zero Export To Load", {"options": ["Selling First", "Zero Export To Load"]})
    for k, v in (("number.inverter_program_1_soc", "20"), ("time.inverter_program_1_time", "05:00:00"), ("number.inverter_grid_voltage_protection_high", "253"), ("time.bms_start_grid_charge", "22:00:00"), ("time.bms_stop_grid_charge", "06:00:00")): S.set(k, v)
    return hass, S, rt, flows, reloads

async def run():
    DISK["bms_komp_dec_pge"] = {"user": "jan", "password": "sekret123"}
    hass, S, rt, flows, reloads = env(); b = rt.backup
    for i in range(1, 29): rt.ledger.days[f"2026-11-{i:02d}"] = {"export_kwh": 1.0, "import_kwh": 2.0, "revenue": 1.5, "cost": 1.0, "neg_export_kwh": 0.0, "peak_import_kwh": 0.0}
    rt.ledger._store.request_save(rt.ledger._data); rt.state["deeds"] = {"2026-11": {"x": 3}}; rt.state["pending_stop"] = {"nie": 1}; rt.state["notify_cfg"] = {"phone_level": "all"}
    allp = list(B.PARTS); f = await b.make([p for p in allp if p != "secrets"]); blob = base64.b64decode(f["data"]); doc = B.unpack(blob); txt = json.dumps(doc)
    check("nazwa i rozmiar", f["name"].startswith("ems-kopia-") and f["name"].endswith(".ems") and f["size"] == len(blob), f["name"])
    check("bez zaznaczenia haseł żadne hasło nie trafia do pliku", "sekret123" not in txt and "TAJNE" not in txt)
    check("stany chwilowe nie są kopiowane", "pending_stop" not in txt)
    f2 = await b.make(["secrets"]); t2 = json.dumps(B.unpack(base64.b64decode(f2["data"]))); check("zaznaczone hasła są w pliku i tylko one", "sekret123" in t2 and "TAJNE" in t2 and "ledger" not in t2)
    check("wybór części działa", set(B.unpack(base64.b64decode((await b.make(["energy", "nie_ma"]))["data"]))["parts"]) == {"energy"})
    for bad, why in ((["x"], "zła część"), ([], "nic")):
        try: await b.make(bad); check(why, False)
        except ValueError: check(why, True)
    # uszkodzenia
    def broken(name, data):
        try: B.unpack(data); check(name, False)
        except ValueError as e: check(name, True, e)
    broken("ucięty plik", blob[:-20]); broken("nie kopia", b"PK\x03\x04abc"); broken("inny JSON", gzip.compress(b'{"a":1}')); broken("zmieniona treść", gzip.compress(gzip.decompress(blob).replace(b"pge_g12w", b"pge_g12x")))
    broken("nowszy układ", gzip.compress(gzip.decompress(blob).replace(b'"schema":1', b'"schema":9', 1))); broken("bomba", gzip.compress(b"0" * (B.MAX_JSON + 10)))
    try: await b.check("!!!"); check("zły base64", False)
    except ValueError: check("zły base64", True)

    # przywracanie na innej instalacji
    hass, S, rt, flows, reloads = env({"tariff_preset": "pge_g11", "pstryk_api_key": "LOKALNY"}, inv=False); b = rt.backup; DISK.pop("bms_komp_dec_ledger", None)
    S.set("number.inverter_program_1_soc", "50"); S.set("time.bms_start_grid_charge", "23:00:00"); hass.services.calls.clear(); before = copy.deepcopy(DISK); v = await b.check(f["data"]); info = {p["key"]: p["info"] for p in v["parts"]}
    check("podgląd: opisuje części i nic nie zapisuje", info["energy"].startswith("dni w pliku: 28") and info["inverter"] == "zmian: 1" and "falowniki do dodania: 1" == info["config"] and DISK == before and not hass.services.calls, info)
    check("podgląd: ustawienia falownika i konfiguracja domyślnie odznaczone", {p["key"] for p in v["parts"] if p["on"]} == {"settings", "energy", "learning", "devices", "journal"})
    old = rt.ledger; r = await b.restore(f["data"], ["energy", "settings"])
    check("historia trafiła na dysk", len(DISK["bms_komp_dec_ledger"]["days"]) == 28 and DISK["bms_komp_dec_runtime"]["deeds"] == {"2026-11": {"x": 3}}, r)
    old.days = {}; old._store.request_save(old._data); await old._store.async_save_now({"days": {}}); rt._save_state()
    check("stary obiekt nie nadpisze przywróconych danych", len(DISK["bms_komp_dec_ledger"]["days"]) == 28 and not [p for p in PENDING if p[1] is None])
    check("godziny ustawione, falownik nietknięty", [c[2] for c in hass.services.calls if c[0] == "time"] == [{"entity_id": "time.bms_start_grid_charge", "time": "22:00:00"}] and not [c for c in hass.services.calls if "inverter" in str(c[2])], hass.services.calls)
    check("powiadomienia z kopii", rt.state["notify_cfg"].get("phone_level") == "all"); check("nie dodaje falownika ani konfiguracji bez zgody", not flows and r["options"] is None and r["reload"])
    await b.finish(r); check("przeładowanie po przywróceniu", reloads == ["e1"], reloads)
    hass, S, rt, flows, reloads = env({"tariff_preset": "pge_g11", "pstryk_api_key": "LOKALNY"}, inv=False); S.set("number.inverter_program_1_soc", "50"); b = rt.backup
    r = await b.restore(f["data"], ["config", "inverter", "secrets"]); wr = [c for c in hass.services.calls if "inverter" in str(c[2])]
    check("ustawienia falownika: tylko bezpieczne i różne", [(c[2]["entity_id"], c[2]["value"]) for c in wr] == [("number.inverter_program_1_soc", 20.0)], wr)
    check("falownik dodany z wyłączonym zapisem", flows and flows[0]["options"]["allow_write"] is False, flows); check("konfiguracja z kopii, lokalny klucz zostaje", r["options"]["tariff_preset"] == "pge_g12w" and r["options"]["pstryk_api_key"] == "LOKALNY", r["options"])
    await b.finish(r); check("zmiana opcji przeładowuje", reloads == ["opt"], reloads)
    hass, S, rt, flows, reloads = env(); DISK.pop("bms_komp_dec_pge"); r = await rt.backup.restore(f2["data"], ["secrets"]); check("hasła przywrócone", DISK["bms_komp_dec_pge"]["password"] == "sekret123")
    d3 = B.unpack(blob)["parts"]; d3["energy"]["stores"]["bms_komp_dec_ledger"]["v"] = 99; d3["energy"]["state"]["pending_stop"] = {"zle": 1}; d3["energy"]["stores"]["core.config"] = {"v": 1, "data": {}}
    r = await rt.backup.restore(base64.b64encode(B.pack(d3, "x")).decode(), ["energy"]); check("inny układ danych pominięty, obce klucze odrzucone", any("inny układ" in n for n in r["notes"]) and "core.config" not in DISK and "zle" not in str(DISK["bms_komp_dec_runtime"].get("pending_stop")), r)

    # ---- czarna skrzynka
    from datetime import datetime, timedelta, timezone
    hass, S, rt, *_ = env(); c = rt.coordinator; c.data = {"pv_power": 1234.5, "load_power": 500, "battery_power": -20}; clock = {"t": datetime(2026, 12, 26, 9, tzinfo=timezone.utc)}
    X.dt_util = types.SimpleNamespace(now=lambda: clock["t"], as_local=lambda t: t, parse_datetime=lambda s: datetime.fromisoformat(s) if s else None); bb = rt.blackbox
    def go(s):
        for _ in range(int(s / 10)): clock["t"] += timedelta(seconds=10); bb.sample(clock["t"])
    go(3600); check("bufor trzyma 15 minut", 88 <= len(bb.buf) <= 92, len(bb.buf)); check("bez awarii nic nie trafia na dysk", not bb.items)
    await rt.monitor.notifier.send("alarm", "⚠ alarm", "=F13; test"); go(60); await rt.monitor.notifier.send("grid_outage", "zanik", "L1", level="error"); go(120)
    check("jedno zdarzenie z dwoma wpisami, 15 min przed i 2 po", len(bb.items) == 1 and len(bb.items[0]["events"]) == 2 and 100 <= len(bb.items[0]["rows"]) <= 106 and not bb.view()[0]["open"], (len(bb.items), len(bb.items[0]["rows"])))
    go(600); await rt.monitor.notifier.send("alarm", "⚠ alarm", "F13"); check("trwający alarm nie mnoży zapisów", len(bb.items) == 1); go(200); await rt.monitor.notifier.send("grid_outage", "sieć wróciła", "ok", level="info", force=True); check("powrót to nie awaria", len(bb.items) == 1)
    e = bb.export(bb.items[0]["id"]); check("plik: przecinek dziesiętny, polskie nagłówki, brak formuł", "1234,5" in e["text"] and "Czarna skrzynka" in e["text"] and e["text"].startswith("\ufeff") and "\"'=F13; test\"" in e["text"], e["text"][:400])
    for _ in range(12): go(300); bb.trip("manual", "r", "x", manual=True); go(150)
    check("zostaje 8 ostatnich", len(bb.items) == X.KEEP); bb.delete(bb.items[0]["id"]); check("usuwanie", len(bb.items) == 7)

    # ---- rekordy
    from datetime import date
    led, st = {}, {}
    for i in range(40):
        k = (date(2026, 11, 1) + timedelta(days=i)).isoformat(); led[k] = {"revenue": i * .1, "cost": 1.0, "import_kwh": 5.0 if i < 30 else .4, "export_kwh": 1.0, "peak_import_kwh": 0.0 if i not in (5, 25) else 2.0}; st[k] = {"pv": 10.0 + (i == 17) * 9, "load": 10.0}
    r = R.compute(led, st, date(2026, 12, 11), True); rec = {x["key"]: x for x in r["records"]}; sr = {x["key"]: x for x in r["streaks"]}
    check("rekord PV", rec["pv"]["date"] == "2026-11-18" and rec["pv"]["value"] == 19.0, rec); check("najlepszy dzień = ostatni pełny", rec["net"]["date"] == "2026-12-10")
    check("seria bez drogiego prądu: obecna 14, najdłuższa 19", (sr["peak"]["now"], sr["peak"]["best"]) == (14, 19), sr["peak"]); check("prawie bez sieci: 10 dni", sr["own"]["now"] == 10)
    check("dzisiejszy dzień się nie liczy", R.compute({**led, "2026-12-11": {"revenue": 999, "cost": 0}}, st, date(2026, 12, 11), True)["records"][1]["value"] < 10)
    check("luka w danych przerywa serię", R.streak({"2026-12-08": True, "2026-12-10": True}, date(2026, 12, 10)) == {"now": 1, "best": 1, "best_end": "2026-12-08"}); check("taryfa jednostrefowa: bez serii drogich godzin", "peak" not in {x["key"] for x in R.compute(led, st, date(2026, 12, 11), False)["streaks"]})
    check("krótka historia → jeszcze nie", R.compute(dict(list(led.items())[:4]), {}, date(2026, 11, 6), True)["ready"] is False and R.compute({}, {}, date(2026, 11, 6), True)["ready"] is False); check("śmieci w danych", R.compute({f"2026-11-{i:02d}": {"revenue": "x", "cost": None} for i in range(1, 20)}, {"2026-11-02": {"pv": float("nan")}}, date(2026, 12, 1), True)["ready"])
    check("rekord pobity wczoraj", [x["key"] for x in R.fresh(r, "2026-12-10")] and "pv" not in [x["key"] for x in R.fresh(r, "2026-12-10")])
asyncio.run(run())
print(f"BACKUP PASS={common.PASS} FAIL={common.FAIL}"); raise SystemExit(1 if common.FAIL else 0)
