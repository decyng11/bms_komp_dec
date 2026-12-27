REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()
"""Falownik przez kabel USB-RS485: ramki w kawałkach, echo, śmieci, CRC, cisza, wyjęty kabel, zajęty port, wykrywanie prędkości
i numeru, każdy typ Deye z autodetekcją, zapis z odczytem kontrolnym, blokada zapisu, lista portów."""
import asyncio, os, sys, tempfile, time, types
src = open("test_direct_device.py").read()
exec(compile(src.split("async def read_profile_test")[0], "head", "exec"))     # importy, check(), Entry, FakeHass, Coord, ent, prov, dev_mod
from serial_sim import CableSim
S = importlib.import_module(PKG + ".serialrtu"); common = importlib.import_module(PKG + ".common"); flow = importlib.import_module(PKG + ".flow")
ModbusError = S.ModbusError

def cable_device(sim, path=None, **opts):
    entry = Entry(0, transport="serial", baud=sim.baud, additional_options={"mb_slave_id": sim.slave}, **opts)
    entry.options.pop("port"); entry.options["host"] = path or sim.path
    hass = FakeHass()
    return dev_mod.Device(prov.ConfigurationProvider(hass, entry)), hass, entry

async def fails(coro, exc):
    try: await coro
    except exc as err: return err
    return None

async def client_tests():
    sim = await CableSim().start(); sim.regs = {i: (i * 7) & 0xFFFF for i in range(700)}
    c = S.SerialRtu(sim.path, 9600, 1, reply_s=0.2)
    check("odczyt 1 rejestru", await c.execute(3, 588, count=1) == [588 * 7], None)
    check("odczyt 125 rejestrów złożony z kawałków", await c.execute(3, 500, count=125) == [(500 + i) * 7 for i in range(125)])
    sim.chunk = 1
    check("odpowiedź bajt po bajcie", await c.execute(4, 10, count=20) == [(10 + i) * 7 for i in range(20)])
    sim.chunk = 16; sim.echo = True
    check("echo własnego zapytania (kable bez wyciszania nadajnika)", await c.execute(3, 3, count=5) == [21, 28, 35, 42, 49])
    check("echo przy zapisie", await c.execute(16, 60, data=[5, 6]) == 2 and sim.regs[60] == 5 and sim.regs[61] == 6)
    sim.echo = False; sim.noise = b"\x01\x03\x00\xff\x01"
    check("śmieci przed ramką", await c.execute(3, 1, count=2) == [7, 14])
    sim.noise = b""; sim.bad_crc = 1; n = len(sim.log)
    check("zepsute CRC → ponowienie", await c.execute(3, 2, count=1) == [14] and len(sim.log) == n + 2, len(sim.log) - n)
    sim.drop_next = 2
    check("dwa zgubione zapytania → trzecie przechodzi", await c.execute(3, 2, count=1) == [14])
    sim.drop_next = 9; t = time.monotonic(); err = await fails(c.execute(3, 2, count=1), TimeoutError)
    check("cisza → TimeoutError w rozsądnym czasie", err is not None and time.monotonic() - t < 2, (err, time.monotonic() - t))
    sim.drop_next = 0; sim.illegal = {9000}; n = len(sim.log)
    check("odmowa falownika → wyjątek od razu, bez ponawiania", await fails(c.execute(3, 9000, count=1), ModbusError) is not None and len(sim.log) == n + 1, len(sim.log) - n)
    check("po odmowie działa dalej", await c.execute(3, 1, count=1) == [7])
    r = await asyncio.gather(*[c.execute(3, i, count=1) for i in range(1, 9)])
    check("równoległe zapytania idą po kolei i nie mieszają się", r == [[7 * i] for i in range(1, 9)], r)
    # blokada portu: drugi program (lub drugi wpis) nie otworzy tego samego kabla
    err = await fails(S.SerialRtu(sim.path, 9600, 1).execute(3, 1, count=1), S.SerialPortError)
    check("zajęty port → jasny powód", err is not None and err.reason == "busy", err)
    await c.close()
    check("po zamknięciu port jest wolny", await S.SerialRtu(sim.path, 9600, 1).execute(3, 1, count=1) == [7])
    await sim.stop()

    # wyjęty i włożony kabel: nazwa by-id wskazuje na nowe urządzenie, klient sam otwiera je od nowa
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.path.isdir("/dev/shm") else None) as d:
        link = d + "/kabel"
        a = await CableSim().start(); a.regs = {1: 11}; os.symlink(a.path, link)
        ok = S.valid_port(link)
        if ok:
            c = S.SerialRtu(link, 9600, 1, reply_s=0.2)
            check("przez nazwę stałą", await c.execute(3, 1, count=1) == [11])
            await a.stop(); err = await fails(c.execute(3, 1, count=1), Exception)
            check("wyjęty kabel → błąd, nie zawieszenie", err is not None, err)
            b = await CableSim().start(); b.regs = {1: 22}; os.unlink(link); os.symlink(b.path, link)
            check("włożony z powrotem → połączenie wraca samo", await c.execute(3, 1, count=1) == [22])
            await c.close(); await b.stop()
    err = await fails(S.SerialRtu("/dev/ttyUSB987", 9600, 1).execute(3, 1, count=1), S.SerialPortError)
    check("brak portu → missing", err and err.reason == "missing", err)
    err = await fails(S.SerialRtu("/dev/null", 9600, 1).execute(3, 1, count=1), S.SerialPortError)
    check("to nie port szeregowy → failed", err and err.reason == "failed", err)

def path_tests():
    for p, want in (("/dev/ttyUSB0", 1), ("/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0", 1), ("/dev/ttyACM1", 1), ("/etc/passwd", 0),
                    ("/dev/../etc/passwd", 0), ("ttyUSB0", 0), ("", 0), (None, 0), ("/dev/tty USB0", 0), ("/dev/", 0)):
        check(f"valid_port({p!r})", S.valid_port(p) == bool(want))
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(d + "/serial/by-id")
        for n in ("ttyUSB0", "ttyUSB1", "ttyACM0", "tty1", "ttyS0"): open(f"{d}/{n}", "w").close()
        os.symlink("../../ttyUSB0", d + "/serial/by-id/usb-1a86_USB_Serial-if00-port0")
        L = S.list_ports(d)
        check("lista: nazwa stała, reszta po tty, bez powtórek i portów systemowych", [os.path.basename(x["path"]) for x in L] == ["usb-1a86_USB_Serial-if00-port0", "ttyACM0", "ttyUSB1"], L)
        check("czytelna etykieta", L[0]["label"] == "1a86 USB Serial (ttyUSB0)", L[0])
    check("brak kabli → pusta lista", S.list_ports("/nie/ma") == [])

async def probe_tests():
    for baud, slave, want in ((9600, 1, None), (115200, 1, None), (19200, 1, None), (9600, 3, None)):
        sim = await CableSim(slave=slave, baud=baud).start(); sim.regs = {0: 5}
        t = time.monotonic(); r = await S.probe(sim.path)
        check(f"wykrywanie {baud} b/s, numer {slave}", r == {"baud": baud, "slave": slave}, r)
        check(f"wykrywanie {baud}/{slave} trwa < 12 s", time.monotonic() - t < 12, time.monotonic() - t)
        check("wykrywanie tylko czyta", all(x[0] == 3 for x in sim.log), sim.log[:3]); await sim.stop()
    sim = await CableSim(slave=200).start(); check("nikt nie odpowiada → None", await S.probe(sim.path, 9600) is None); await sim.stop()
    sim = await CableSim().start(); sim.illegal = {0}
    check("inna marka odpowiada odmową → też wykryta", await S.probe(sim.path) == {"baud": 9600, "slave": 1}); await sim.stop()
    # formularz: „auto” zapisuje wykryte wartości; działający wpis na tym samym porcie nie jest sondowany
    sim = await CableSim(baud=19200, slave=2).start(); sim.regs = {0: 5}
    out, e = await flow.resolve_cable({"host": sim.path, "baud": "auto", "additional_options": {"mppt": 2}})
    check("formularz: wykryta prędkość i numer trafiają do opcji", e is None and out["baud"] == 19200 and out["additional_options"] == {"mppt": 2, "mb_slave_id": 2} and out["transport"] == "serial", (out, e))
    n = len(sim.log); out, e = await flow.resolve_cable({"host": sim.path, "baud": "auto"}, current={"baud": 19200})
    check("ten sam działający port: bez drugiego sondowania", e is None and out["baud"] == 19200 and len(sim.log) == n, (out, e)); await sim.stop()
    check("formularz: zła ścieżka", (await flow.resolve_cable({"host": "/etc/passwd"}))[1] == {"base": "port_missing"})
    check("formularz: brak kabla", (await flow.resolve_cable({"host": "/dev/ttyUSB987"}))[1] == {"base": "port_missing"})

TYPES = [(0x0002, "deye_string.yaml"), (0x0200, "deye_string.yaml"), (0x0003, "deye_hybrid.yaml"), (0x0300, "deye_hybrid.yaml"), (0x0103, "deye_hybrid.yaml"), (0x0104, "deye_hybrid.yaml"),
         (0x0004, "deye_micro.yaml"), (0x0400, "deye_micro.yaml"), (0x0005, "deye_p3.yaml"), (0x0500, "deye_p3.yaml"), (0x0006, "deye_p3.yaml"), (0x0007, "deye_p3.yaml"),
         (0x0600, "deye_p3.yaml"), (0x0008, "deye_p3.yaml"), (0x0601, "deye_p3.yaml")]

async def deye_tests():
    """Każdy typ Deye: ten sam zestaw rejestrów czytany przez logger (TCP) i przez kabel musi dać te same encje i wartości."""
    for typ, prof in TYPES:
        regs = {i: (i * 37 + 11) % 4000 for i in range(0, 900)}; regs.update({0: typ, 8: 3, 0x12: 0x0203, 0x16: 0x0203, 0x2712: 1, 588: 67, 184: 67})
        net = await LoggerSim().start(); cab = await CableSim().start(); net.regs, cab.regs = dict(regs), dict(regs)
        d1, _, _ = make_device(net); d2, _, _ = cable_device(cab)
        await d1.setup(); await d2.setup()
        a, b = await d1.get(0), await d2.get(0)
        check(f"Deye 0x{typ:04X}: profil {prof} po kablu", d2.profile.info["filename"].startswith(prof.split(".")[0]) if d2.profile.info else False, d2.profile.info)
        check(f"Deye 0x{typ:04X}: kabel = Wi-Fi ({len(b)} wartości)", len(b) > 20 and {k: v for k, v in a.items() if "serial" not in k} == {k: v for k, v in b.items() if "serial" not in k}, [k for k in a if a[k] != b.get(k)][:5])
        await d1.shutdown(); await d2.shutdown(); await net.stop(); await cab.stop()

async def write_tests():
    x = await CableSim().start(); d0, _h, _e = cable_device(x, path="/dev/ttyUSB987"); err = await fails(d0.setup(), S.SerialPortError); await x.stop()
    check("start bez kabla: powód widać w Home Assistant", err is not None and err.reason == "missing" and "Nie ma portu" in str(err), repr(err))
    sim = await CableSim().start(); sim.regs = {0: 5, 8: 3, 0x16: 0x0203, 0x2712: 1, 108: 100}
    d, _, _ = cable_device(sim); await d.setup()
    err = await fails(d.execute(16, 108, data=[50]), HomeAssistantError)
    check("zapis wyłączony → odmowa, nic nie idzie na kabel", err is not None and not any(x[0] in (6, 16) for x in sim.log))
    await d.shutdown()
    d, _, _ = cable_device(sim, allow_write=True); await d.setup()
    check("zapis włączony → rejestr zmieniony i odczytany", await d.execute(16, 108, data=[50]) > 0 and await d.execute(3, 108, count=1) == [50])
    await d.shutdown(); await sim.stop()
    sim = await CableSim(slave=9).start(); sim.slave = 1; sim.drop_next = 99
    d, _, _ = cable_device(sim); err = await fails(d.setup(), Exception)
    check("nieudany start zwalnia port (kolejna próba HA nie widzi „zajęty”)", err is not None and not d.modbus.connected, err)
    await sim.stop()
    check("adres strony urządzenia pusty przy kablu", common.build_device_info("e", None, "", "/dev/ttyUSB0", None, "x")["configuration_url"] is None)
    check("adres strony przy Wi-Fi bez zmian", common.build_device_info("e", None, "", "1.2.3.4", None, "x")["configuration_url"] == "http://1.2.3.4")

async def main():
    path_tests(); await client_tests(); await probe_tests(); await deye_tests(); await write_tests()
asyncio.run(main())
print(f"DIRECT-SERIAL PASS={PASS} FAIL={FAIL}"); sys.exit(1 if FAIL else 0)
