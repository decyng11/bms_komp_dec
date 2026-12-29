REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()  # katalog główny repozytorium
"""Falowniki off-grid: odczyt, ładowanie z sieci, wstrzymanie baterii i powrót do ustawień właściciela na symulatorach każdego połączenia."""
import asyncio, sys, types, time as _time
src = open("test_maps.py", encoding="utf-8").read().split("# Stan w każdym falowniku")[0].split('"""', 2)[2]
exec(src)
import importlib, offgrid_sim as og
eyb = importlib.import_module(PKG + ".eybond"); volt = importlib.import_module(PKG + ".voltronic"); luxm = importlib.import_module(PKG + ".luxpower")
eyb.GRACE_S, eyb.HELLO_S, eyb.REPLY_S = 0.1, 0.4, 1.0
volt.CACHE_S = 0.0
IP = "127.0.0.5"

class P:                                        # adres modułu EyeBond (portu nie używamy)
    port = 8899

def entry(profile, transport, slave, port=8899, host=IP, **o):
    p = P(); p.port = port
    return Entry(p, profile, slave, transport, host=host, **o)

LIVE = []
def dev_of(e):
    LIVE.append(maps.MapDevice(prov.ConfigurationProvider(stubs.FakeHass(), e))); return LIVE[-1]
async def tidy():                               # po nieudanym przebiegu nic nie zostaje na następny
    while LIVE:
        d = LIVE.pop()
        if d.modbus: await d.modbus.close()

async def cycle(tag, e, house, writes, tol=60, amps=20, settings=lambda: None):
    """Wspólny przebieg: bateria 52 V, dom 1200 W, PV 4000 W, praca normalna SBU."""
    Disk.files.clear(); house.pv, house.load = 4000.0, 1200.0
    dev = dev_of(e); await dev.setup(); raw = await dev.get(0); v, clock = dev.values, [0]
    async def read():
        clock[0] += 60; await dev.get(clock[0])
    near = lambda k, w: isinstance(v.get(k), (int, float)) and abs(v[k] - w) <= tol  # noqa: E731
    check(f"{tag}: odczyt w pracy normalnej", v.get("soc") == 55 and near("pv_power", 4000) and near("battery_power", -2800) and near("grid_power", 0) and near("load_power", 1200), {k: v.get(k) for k in ("soc", "pv_power", "battery_power", "grid_power", "load_power")})
    check(f"{tag}: napięcie i temperatura", abs(v["battery_voltage"] - 52) < 0.2 and v.get("temperature") == 41, (v["battery_voltage"], v.get("temperature")))
    check(f"{tag}: są encje dla planera", {"battery_sensor", "battery_power_sensor", "grid_power_sensor", "today_production_sensor"} <= set(raw), set(raw))
    check(f"{tag}: odczyt niczego nie zapisuje", not writes(), writes())
    c = dev.control
    check(f"{tag}: trzy tryby, bez sprzedaży i blokady PV", list(c.map.steps) == ["Auto", "Import AC", "No Discharge"] or set(c.map.steps) == {"Auto", "Import AC", "No Discharge"}, list(c.map.steps))
    check(f"{tag}: start w trybie Auto", c.mode == "Auto", c.mode)
    owner = settings(); fake = [5000.0]; maps.time = types.SimpleNamespace(monotonic=lambda: fake[0], time=lambda: fake[0])
    try:
        house.pv = 0.0; await read()
        check(f"{tag}: noc, dom z baterii", near("battery_power", 1200) and near("grid_power", 0), (v["battery_power"], v["grid_power"]))
        await c.set_power(amps * 52 + 30); await c.set_mode("Import AC"); fake[0] += 60; await read()
        check(f"{tag}: ładowanie z sieci naprawdę ładuje", near("battery_power", -amps * 52) and near("grid_power", 1200 + amps * 52) and c.mode == "Import AC", (v["battery_power"], v["grid_power"], c.mode))
        n = len(writes()); fake[0] += 600; await read(); await c.set_mode("Import AC")
        check(f"{tag}: to samo polecenie nie jest zapisywane drugi raz (pamięć falownika)", len(writes()) == n, writes()[n:])
        # EMS zrestartowany w trakcie ładowania: przejmuje polecenie i zna ustawienia właściciela
        await dev.shutdown(); dev = dev_of(e); await dev.setup(); await dev.get(0); v, c = dev.values, dev.control
        check(f"{tag}: po restarcie EMS wie, że ładuje z sieci", c.mode == "Import AC" and c.wanted == "Import AC", (c.mode, c.wanted))
        await c.set_mode("Auto"); fake[0] += 60; await read()
        check(f"{tag}: po ładowaniu wracają ustawienia właściciela", settings() == owner and near("battery_power", 1200) and c.mode == "Auto", (settings(), owner, c.mode))
        await c.set_mode("No Discharge"); fake[0] += 60; await read()
        check(f"{tag}: wstrzymanie: bateria stoi, dom z sieci", near("battery_power", 0) and near("grid_power", 1200) and c.mode == "No Discharge", (v["battery_power"], v["grid_power"], c.mode))
        await c.set_mode("Auto"); fake[0] += 60; await read()
        check(f"{tag}: po wstrzymaniu wracają ustawienia właściciela", settings() == owner and c.mode == "Auto", (settings(), owner))
        for bad in ("Export AC", "Discharge PV"):
            try: await c.set_mode(bad); check(f"{tag}: {bad} odrzucone", False)
            except HAE: check(f"{tag}: {bad} odrzucone", settings() == owner)
    finally: maps.time = _time
    await dev.shutdown()
    n = len(writes()); e.options["allow_write"] = False; dev = dev_of(e); await dev.setup(); await dev.get(0)
    try: await dev.control.set_mode("Import AC"); check(f"{tag}: blokada zapisu", False)
    except HAE: check(f"{tag}: blokada zapisu", len(writes()) == n)
    await dev.shutdown()

async def modbus(tag, profile, unit, fam, transport, regs, **kw):
    sim, house = ModbusSim("rtu"), og.House(); tick = fam(sim, house); port, stops = 8899, []
    if transport == "eybond":
        m = await og.Module(og.Rtu(sim, tick), IP, **kw).start(); stops.append(m.stop); host = IP
    elif transport == "luxpower":
        m = await og.Lux(sim, tick).start(); port, host = m.port, "127.0.0.1"; stops.append(m.stop)
    else:
        pdu = sim.pdu
        def live(u, req): tick(); out = pdu(u, req); tick(); return out
        sim.pdu = live; await sim.start(); port, host = sim.port, "127.0.0.1"; stops.append(sim.stop)
    e = entry(profile, transport, unit, port, host, serials="ba12345678, 1234567890")
    try: await cycle(tag, e, house, sim.writes, settings=lambda: {a: sim.h[unit][a] for a in regs})
    except Exception as err: check(f"{tag}: bez wyjątku", False, repr(err)); import traceback; traceback.print_exc(limit=-4)
    await tidy(); [s() for s in stops]; await asyncio.sleep(0.05)
    return m if transport == "eybond" else None

async def main():
    before = asyncio.all_tasks()
    # --- Modbus przez moduł SmartESS (dwa rodzaje modułów, dwa sposoby liczenia długości), konwerter i LuxPower
    SMG, SRNE, MUST, SPF = (301, 331, 333), (57860, 57861, 57871), (20106, 20109, 20125, 20143), (1, 2, 38)
    m = await modbus("SMG-II / moduł z ramkami", "ems_offgrid_smg", 1, og.smg, "eybond", SMG)
    check("moduł: połączenie utrzymane, bez ciągłego wywoływania", m.pings <= 4 and m.beats >= 1, (m.pings, m.beats))
    await modbus("SMG-II / moduł AT", "ems_offgrid_smg", 1, og.smg, "eybond", SMG, style="at", chunk=5)
    await modbus("SMG-II / moduł licząc długość bez nagłówka", "ems_offgrid_smg", 1, og.smg, "eybond", SMG, routes=((1, 1),), chunk=7)
    await modbus("SMG-II / konwerter", "ems_offgrid_smg", 1, og.smg, "modbus_rtu", SMG)
    await modbus("SRNE / konwerter", "ems_offgrid_srne", 1, og.srne, "modbus_rtu", SRNE)
    await modbus("SRNE / moduł", "ems_offgrid_srne", 1, og.srne, "eybond", SRNE)
    await modbus("MUST / moduł", "ems_offgrid_must", 4, og.must, "eybond", MUST)
    await modbus("Growatt SPF / konwerter", "ems_offgrid_growatt_spf", 1, og.spf, "modbus_rtu", SPF)
    await modbus("LuxPower", "ems_offgrid_luxpower", 1, og.lux, "luxpower", (21, 67, 68, 69, 120, 152, 153, 168))
    # --- Voltronic
    for tag, mk, kw in (("Axpert PI30", lambda h: og.Pi30(h), dict(routes=((2452, 1),), code=2452)), ("Axpert PI30, inna droga", lambda h: og.Pi30(h, pv2=False), dict(routes=((258, 255),), code=258)),
                        ("Axpert PI30, moduł AT", lambda h: og.Pi30(h), dict(style="at", chunk=9)), ("InfiniSolar PI18", lambda h: og.Pi18(h), dict(routes=((2452, 255),), code=2452)), ("InfiniSolar PI18, inna suma", lambda h: og.Pi18(h, True), dict(routes=((2452, 1),), code=2452))):
        h = og.House(); d = mk(h); mod = await og.Module(d, IP, **kw).start()
        try: await cycle(tag, entry("ems_offgrid_axpert", "eybond", 1), h, lambda: d.sets, tol=70, settings=lambda: (d.out, d.chg, d.ac))
        except Exception as err: check(f"{tag}: bez wyjątku", False, repr(err)); import traceback; traceback.print_exc(limit=-4)
        await tidy(); mod.stop(); await asyncio.sleep(0.05)
    h = og.House(); d = og.Pi30(h); raw = await og.RawTcp(d).start()
    await cycle("Axpert / konwerter RS232", entry("ems_offgrid_axpert", "modbus_rtu", 1, raw.port, "127.0.0.1"), h, lambda: d.sets, tol=70, settings=lambda: (d.out, d.chg, d.ac)); raw.stop()

    # --- dwa moduły naraz na jednym porcie EMS, obcy moduł odrzucony, zerwane połączenie wraca samo
    ha, hb = og.House(), og.House(soc=70); sa = ModbusSim("rtu"); ta = og.smg(sa, ha)
    ma = await og.Module(og.Rtu(sa, ta), IP).start(); mb = await og.Module(og.Pi30(hb), "127.0.0.6", routes=((2452, 1),), code=2452).start()
    da, db = dev_of(entry("ems_offgrid_smg", "eybond", 1)), dev_of(entry("ems_offgrid_axpert", "eybond", 1, host="127.0.0.6"))
    await asyncio.gather(da.setup(), db.setup()); await da.get(0); await db.get(0)
    check("dwa moduły naraz: każdy ma swoje dane", da.values["soc"] == 55 and db.values["soc"] == 70, (da.values["soc"], db.values["soc"]))
    check("dwa moduły korzystają z jednego portu EMS", len(eyb.Hub.pool) == 1)
    hub = next(iter(eyb.Hub.pool.values()))
    r, w = await asyncio.open_connection(hub.local, hub.port, local_addr=("127.0.0.9", 0)); got = await asyncio.wait_for(r.read(10), 2); w.close()
    check("połączenie z nieznanego adresu jest zamykane bez słowa", got == b"")
    try: await dev_of(entry("ems_offgrid_smg", "eybond", 1)).setup(); check("ten sam moduł drugi raz: odmowa", False)
    except (ConnectionError, HAE, TimeoutError) as err: check("ten sam moduł drugi raz: odmowa", "już używany" in str(err), err)
    ma.w.close(); await asyncio.sleep(0.05); await da.get(60); await da.get(120)
    check("po zerwaniu moduł wraca sam", da.values["soc"] == 55 and ma.calls >= 2 and da.state.value == 1, (ma.calls, da.state.value))
    await da.shutdown(); await db.shutdown(); ma.stop(); mb.stop()
    check("po usunięciu falowników port jest zwolniony", not eyb.Hub.pool)

    # --- zajęty port 8899: następny z listy
    await asyncio.sleep(0.1); blocker = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 8899)
    ma = await og.Module(og.Rtu(sa, ta), IP).start(); da = dev_of(entry("ems_offgrid_smg", "eybond", 1)); await da.setup(); await da.get(0)
    check("port 8899 zajęty przez inny program: EMS bierze następny", da.values["soc"] == 55 and ma.target[1] == 18899, ma.target); await da.shutdown(); ma.stop(); blocker.close()

    # --- błędy, które ma zobaczyć użytkownik
    eyb.DIAL_S = 0.8
    async def fails(tag, e, word):
        t = _time.monotonic(); d = dev_of(e)
        try: await d.setup(); await d.get(0); check(tag, False, d.values.get("soc"))
        except Exception as err: check(tag, word in str(err), err)
        finally: await d.shutdown()
        return _time.monotonic() - t
    await fails("moduł się nie zgłasza: jasny komunikat", entry("ems_offgrid_smg", "eybond", 1, host="127.0.0.7"), "nie połączył się z EMS")
    await fails("moduł się nie zgłasza (Axpert)", entry("ems_offgrid_axpert", "eybond", 1, host="127.0.0.7"), "nie połączył się z EMS")
    s4 = ModbusSim("rtu"); t4 = og.smg(s4, og.House(), proto=4); m4 = await og.Module(og.Rtu(s4, t4), IP).start()
    await fails("SMG z inną listą rejestrów: odmowa zamiast błędnych liczb", entry("ems_offgrid_smg", "eybond", 1), "inną listę rejestrów")
    await fails("zła marka: moduł jest, falownik mówi inaczej", entry("ems_offgrid_axpert", "eybond", 1), "nie odpowiada"); m4.stop(); await asyncio.sleep(0.05)
    check("zła marka i odmowa niczego nie zapisały", not s4.writes())
    d = og.Pi30(og.House()); mod = await og.Module(d, IP, routes=((2452, 1),), code=2452).start()
    await fails("odwrotnie: Axpert dodany jako SMG", entry("ems_offgrid_smg", "eybond", 1), ""); check("zła marka nie ustawia Axperta", not d.sets); mod.stop(); await tidy()
    await fails("LuxPower bez numerów seryjnych", entry("ems_offgrid_luxpower", "luxpower", 1, serials="123"), "dwa numery seryjne")
    luxm.REPLY_S = 0.3; ls = ModbusSim(); lx = await og.Lux(ls, og.lux(ls, og.House())).start()
    await fails("LuxPower ze złym numerem", entry("ems_offgrid_luxpower", "luxpower", 1, lx.port, "127.0.0.1", serials="BA12345678 9999999999"), "numery seryjne"); lx.stop()
    await fails("Axpert na kablu RS485: wyjaśnienie", entry("ems_offgrid_axpert", "serial", 1, host="/dev/ttyUSB0"), "moduł SmartESS")

    # --- właściciel ma „najpierw sieć”: po zakończeniu polecenia EMS przechodzi na SBU, bo inaczej bateria nigdy nie zasilałaby domu
    Disk.files.clear(); h = og.House(); d = og.Pi30(h); d.out, d.chg = "0", "2"; d.sync(); mod = await og.Module(d, IP, routes=((2452, 1),), code=2452).start()
    dv = dev_of(entry("ems_offgrid_axpert", "eybond", 1)); await dv.setup(); await dv.get(0); await dv.control.set_mode("Auto")
    check("ustawienie „najpierw sieć” zmienia się na SBU dopiero poleceniem EMS", (d.out, d.chg) == ("2", "3"), (d.out, d.chg)); await dv.shutdown(); mod.stop(); await asyncio.sleep(0.05)
    # --- MUST bez BMS: brak SOC nie zatrzymuje reszty
    sm = ModbusSim("rtu"); tm = og.must(sm, og.House(), bms=False); mod = await og.Module(og.Rtu(sm, tm), IP).start(); dv = dev_of(entry("ems_offgrid_must", "eybond", 4)); await dv.setup(); await dv.get(0)
    check("MUST bez BMS: moce są, SOC pusty", dv.values.get("soc") is None and dv.values["pv_power"] == 4000, dv.values.get("soc")); await dv.shutdown(); mod.stop()
    # --- śmieci z sieci nie wywracają programu
    import random; rnd = random.Random(7); bad = 0
    for n in range(4000):
        b = bytes(rnd.randrange(256) for _ in range(rnd.randrange(40))); b = rnd.choice((b"", b"(", b"^D0", b"^1", b"^D")) + b
        try: volt.text(b)
        except mbnet.BadReply: pass
        except Exception: bad += 1
    check("losowe odpowiedzi: tylko kontrolowany błąd", not bad, bad)
    # --- śmieci od samego modułu: połączenie się zamyka, EMS żyje dalej
    await asyncio.sleep(0.1); sg = ModbusSim("rtu"); tg = og.smg(sg, og.House()); mod = await og.Module(og.Rtu(sg, tg), IP).start(); eyb.DIAL_S = 6; dv = dev_of(entry("ems_offgrid_smg", "eybond", 1)); await dv.setup(); await dv.get(0)
    for n in range(60): mod.w.write(bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 90))))
    for k in range(1, 9): await dv.get(60 * k); await asyncio.sleep(0.2)
    check("po śmieciach od modułu odczyt wraca", dv.state.value == 1 and dv.values["soc"] == 55, dv.state.value); await dv.shutdown(); mod.stop()
    # --- plan i polecenia zbiorcze: falownik bez trybu sprzedaży
    br = importlib.import_module("custom_components.bms_komp_dec.brands"); fc = importlib.import_module("custom_components.bms_komp_dec.fleetctl")
    class H:
        def __init__(self, opts): self.states = types.SimpleNamespace(get=lambda e, s={"select.x_ems_mode": types.SimpleNamespace(state="Auto", attributes={"options": opts, "ems_control": "map"})}: s.get(e)); self.data = {}
    for opts, want in ((["Auto", "Import AC", "No Discharge"], True), (["Auto", "Import AC", "Export AC", "Discharge PV", "No Discharge"], False), ([], False)):
        br.reset_cache(); h = H(opts)
        check(f"bez eksportu = {want} przy {len(opts)} trybach", br.no_export(h, {"work_mode": "select.x_ems_mode"}) is want)
    await asyncio.sleep(0.2)
    check("nie zostały żadne zadania w tle", not [t for t in asyncio.all_tasks() - before if t is not asyncio.current_task() and "eybond" in repr(t)], asyncio.all_tasks() - before)

asyncio.run(main())
print(f"PASS={PASS} FAIL={FAIL}")
sys.exit(1 if FAIL else 0)
