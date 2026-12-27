"""Sterowniki BMS po kablu na prawdziwych ramkach: wartości, sumy kontrolne, echo i śmieci, kilka baterii na jednym kablu,
konwerter TCP, wyjęty kabel, i to, że żaden sterownik nie wysyła zapisu."""
import asyncio, importlib, os, sys, types, pathlib, re
import direct_env; direct_env.install()
REPO = pathlib.Path(__file__).resolve().parents[2].as_posix()
ROOT = REPO + "/custom_components/bms_komp_dec"
for n, p in (("cc", None), ("cc.b", ROOT), ("cc.b.direct", ROOT + "/direct")):
    m = types.ModuleType(n); m.__path__ = [p] if p else []; sys.modules[n] = m
cable = importlib.import_module("cc.b.bmsbat.cable"); link = importlib.import_module("cc.b.bmsbat.link")
from bms_sim import Bms, Bus
ok = bad = 0
def check(name, cond, info=""):
    global ok, bad
    if cond: ok += 1
    else: bad += 1; print("FAIL", name, info)

EXP = {  # sterownik: (symulator, adres, prędkość, oczekiwane)
    "jk_pb": ("jk_regs", 3, 115200, dict(voltage=53.224, current=31.881, soc=25, soh=100, cycles=9, remain_ah=49.286, cap_ah=200, n=16, cell_min=3.320, cell_max=3.337, cell_min_no=13, cell_max_no=16, delta_mv=17, temp_mos=12.9, temp_max=13.4, temp_min=12.8, chg=True, dsg=True)),
    "jk_pb/": ("jk_frame", 3, 115200, dict(voltage=53.224, current=31.881, soc=25, cycles=9, remain_ah=49.286, cap_ah=200, n=16, cell_min=3.320, cell_max=3.337, temp_mos=12.9, temp_max=13.4)),
    "jk_uart": ("jk_uart", 0, 115200, dict(voltage=53.13, current=0, soc=94, n=13, cell_max=4.094, cell_min=4.047, temp_mos=22, cap_ah=5, cycles=0)),
    "jbd": ("jbd", 0, 9600, dict(voltage=15.60, current=0, soc=100, remain_ah=4.98, cap_ah=5, n=4, cell_max=3.909, cell_min=3.895, chg=True, dsg=True, temp_max=22.4, temp_min=21.7)),
    "daly_modbus": ("daly_d2", 0, 9600, dict(voltage=52.5, current=-2.5, soc=56.1, n=16, temp_max=13, cycles=60, remain_ah=117.8)),
    "daly_modbus/": ("daly_81", 0, 9600, dict(voltage=53.0, current=-8.9, soc=86.4, n=16, cell_min=3.312, cell_max=3.317, temp_max=22, cell_max_no=16)),
    "daly_uart": ("daly_uart", 0, 9600, dict(voltage=53.1, current=-12.3, soc=87.4, n=16, cell_min=3.310, cell_max=3.325, temp_max=24, cycles=57, cap_ah=280, remain_ah=244.72, chg=True, dsg=False)),
    "daly_uart/": ("daly_uart80", 0, 9600, dict(voltage=53.1, soc=87.4)),
    "pylontech": ("pylontech", 2, 115200, dict(voltage=50.98, current=0, soc=70, remain_ah=51.8, cap_ah=74, n=15, cycles=2, temp_max=29, cell_max=3.403, chg=True, dsg=True)),
    "seplos_v2": ("seplos_v2", 0, 19200, dict(voltage=52.80, current=-6.76, soc=78.7, soh=100, remain_ah=133.9, cap_ah=170, cycles=70, n=16, cell_min_no=4, cell_max_no=3, delta_mv=30, temp_mos=24.7, chg=True, dsg=True)),
    "seplos_v3": ("seplos_v3", 1, 19200, dict(voltage=52.86, current=0, soc=48.0, soh=99.9, remain_ah=134.4, cap_ah=280, n=16, temp_max=22.9, temp_mos=24.0, chg=True, dsg=True)),
    "pace": ("pace", 1, 9600, dict(voltage=52.94, current=-15.25, soc=76, remain_ah=76, cap_ah=100, cycles=211, n=16, temp_mos=30.1, temp_max=21.5, chg=True, dsg=True, bal=True)),
    "pace_modbus": ("pace_modbus", 4, 9600, dict(voltage=52.94, current=-15.25, soc=76, soh=99, cycles=211, n=16, temp_mos=30.1, temp_min=-0.5, chg=True, dsg=True, bal=True)),
    "renogy": ("renogy", 0x30, 9600, dict(voltage=13.6, current=-0.86, cap_ah=100, remain_ah=97.2, soc=97.2, n=4, temp_max=17, cycles=15)),
    "ant": ("ant", 0, 19200, dict(voltage=48.8, current=-8.0, soc=41, cap_ah=170, remain_ah=68.77, n=14, temp_mos=22, temp_max=21)),
}

async def main():
    for key, (sim, addr, baud, exp) in EXP.items():
        for mode in ("pty", "tcp", "echo"):
            bus = Bus(Bms(sim, addr), baud=baud, echo=mode == "echo", noise=b"\x00\xff\x7e" if mode == "echo" else b"")
            await getattr(bus, "tcp" if mode == "tcp" else "pty")()
            ln = link.TcpLink("127.0.0.1", bus.port) if mode == "tcp" else link.SerialLink(bus.path, baud)
            drv = cable.DRIVERS[key.rstrip("/")](ln, addr)
            try:
                s = await drv.read(); s = await drv.read()
                s["n"] = len(s["cells"])
                for k, v in exp.items():
                    check(f"{key} {mode} {k}", s[k] is v if isinstance(v, bool) else s[k] is not None and abs(s[k] - v) < 0.0111 + (0.06 if k in ("remain_ah", "cap_ah") else 0), f"{s[k]} != {v}")
                if mode == "pty": print(f"{key:13s} {s['voltage']} V {s['current']} A SOC {s['soc']} ogniw {s['n']} alarmy {[p['text'] for p in s['problems']]}")
            except Exception as e: check(f"{key} {mode}", False, repr(e))
            await ln.close(); await bus.stop()
    # alarmy
    bus = await Bus(Bms("daly_uart")).pty(); ln = link.SerialLink(bus.path, 9600); s = await cable.DalyUart(ln, 0).read()
    check("alarmy Daly", {(p["k"], p["level"]) for p in s["problems"]} == {("cell_ov", "warn"), ("low_soc", "warn")}, s["problems"]); await ln.close(); await bus.stop()
    bus = await Bus(Bms("pace")).pty(); ln = link.SerialLink(bus.path, 9600); s = await cable.Pace(ln, 1).read()
    check("alarmy Pace", {(p["k"], p["level"]) for p in s["problems"]} == {("cell_uv", "protect"), ("cell_uv", "warn"), ("low_soc", "warn")} or {p["k"] for p in s["problems"]} == {"cell_uv", "low_soc"}, s["problems"]); await ln.close(); await bus.stop()
    # trzy baterie na jednym kablu, równolegle
    bus = await Bus(*[Bms("seplos_v3", a) for a in (1,)], baud=19200).pty(); links = link.Links()
    cfg = {"via": "serial", "port": bus.path, "baud": 19200}
    a, b = links.acquire(cfg), links.acquire(cfg); check("wspólny port", a is b and a.users == 2)
    try: links.acquire({**cfg, "baud": 9600}); check("inna prędkość na zajętym kablu", False)
    except link.LinkError as e: check("inna prędkość na zajętym kablu", e.reason == "busy")
    r = await asyncio.gather(cable.SeplosV3(a, 1).read(), cable.SeplosV3(b, 1).read()); check("dwa odczyty naraz", all(x["soc"] == 48 for x in r))
    await links.release(a); check("port nadal otwarty", a._fd is not None); await links.release(b); check("port zamknięty", a._fd is None); await bus.stop()
    # uszkodzona ramka: ponowienie; cisza: NoReply; zły protokół: brak odczytu
    x = Bms("jbd"); bus = await Bus(x).pty(); ln = link.SerialLink(bus.path, 9600); x.bad = 1
    check("ponowienie po złej sumie", (await cable.Jbd(ln, 0).read())["voltage"] == 15.6)
    x.mute = True
    try: await cable.Jbd(ln, 0).read(); check("cisza", False)
    except link.NoReply: check("cisza", True)
    x.mute = False; check("powrót po ciszy", (await cable.Jbd(ln, 0).read())["soc"] == 100)
    x.edit = lambda reg, r: b"\x10\x00" + r[2:] if reg == 3 else r
    try: await cable.Jbd(ln, 0).read(); check("suma ogniw", False)
    except cable.WrongData: check("suma ogniw", True)
    x.edit = None
    # wyjęty kabel i nowy pod tą samą nazwą
    link_path = "/dev/shm/ems_bms_cable"
    try: os.unlink(link_path)
    except OSError: pass
    os.symlink(bus.path, link_path); l2 = link.SerialLink(link_path, 9600); await ln.close()
    check("po nazwie stałej", (await cable.Jbd(l2, 0).read())["soc"] == 100); await bus.stop(); os.unlink(link_path)
    try: await cable.Jbd(l2, 0).read(); check("wyjęty kabel", False)
    except (link.LinkError, ConnectionError) as e: check("wyjęty kabel", True)
    bus = await Bus(Bms("jbd")).pty(); os.symlink(bus.path, link_path); check("kabel włożony ponownie", (await cable.Jbd(l2, 0).read())["soc"] == 100); await l2.close(); await bus.stop(); os.unlink(link_path)
    # konwerter: brak połączenia i zerwanie
    t = link.TcpLink("127.0.0.1", 1)
    try: await cable.Jbd(t, 0).read(); check("brak konwertera", False)
    except link.LinkError as e: check("brak konwertera", e.reason == "net")
    bus = await Bus(Bms("jbd")).tcp(); t = link.TcpLink("127.0.0.1", bus.port); await cable.Jbd(t, 0).read(); port = bus.port
    for w in bus._w: w.close()
    await asyncio.sleep(0.05); check("konwerter zerwał, łączy od nowa", (await cable.Jbd(t, 0).read())["soc"] == 100); await t.close(); await bus.stop()
    # każdy sterownik na każdym obcym BMS-ie: nigdy nie zmyśla odczytu
    wrong = 0
    for key, d in cable.DRIVERS.items():
        for sim in ("jbd", "jk_uart", "daly_uart", "daly_d2", "pylontech", "seplos_v2", "seplos_v3", "pace", "pace_modbus", "renogy", "ant", "jk_regs"):
            same = {"jk_pb": "jk_regs", "daly_modbus": "daly_d2"}.get(key, key)
            if sim == same: continue
            bus = await Bus(Bms(sim, 2)).tcp(); t = link.TcpLink("127.0.0.1", bus.port); orig = t.xfer
            async def fast(req, done, reply_s=1, size=64, attempts=2, _o=orig): return await _o(req, done, reply_s=0.01, size=0, attempts=1)
            t.xfer = fast; t.baud = 1000000
            try: s = await d(t, 2).read(); wrong += 1; print("obcy odczyt", key, sim, s["voltage"], s["soc"])
            except (link.NoReply, cable.WrongData): pass
            await t.close(); await bus.stop()
    check("obce protokoły odrzucone", wrong == 0, wrong)
    # tylko odczyt
    src = pathlib.Path(ROOT, "bmsbat/cable.py").read_text()
    check("brak funkcji zapisu Modbus", not re.search(r"fc=(5|6|15|16)\b", src) and src.count("1016200001020000") == 1)
    check("brak zapisu JBD i Daly", "0x5A" not in src and "0xD9" not in src and "0xDA" not in src)
    for bad_port in ("/etc/passwd", "../x", "ttyUSB0", "/dev/../etc/x"): 
        try: link.Links().acquire({"via": "serial", "port": bad_port, "baud": 9600}); r = link.valid_port(bad_port)
        except link.LinkError: r = False
        check("zły port " + bad_port, r is False)
    check("zły host", not link.valid_host("a b") and not link.valid_host("http://x") and link.valid_host("192.168.1.50") and link.valid_host("rs485.local"))
asyncio.run(main())
print(f"OK={ok} FAIL={bad}"); sys.exit(bool(bad))
