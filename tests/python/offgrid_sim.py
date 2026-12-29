"""Symulatory falowników off-grid: moduł SmartESS (EyeBond, sam dzwoni do EMS), Voltronic PI30 / PI18, LuxPower i prosta fizyka domu.

Fizyka: z ustawień falownika (skąd dom, skąd ładowanie, prąd) wylicza moce, więc test widzi skutek polecenia, a nie tylko zapisany rejestr.
Sprawdza nasz kod, a nie zgodność z prawdziwym sprzętem."""
import asyncio, socket, struct
from modbus_sim import ModbusSim, crc, be32, s16


class House:
    """load/pv [W]; out: 'util' | 'solar' | 'sbu'; chg: 'solar' | 'both'; ac [A]. Falownik nigdy nie oddaje do sieci."""
    def __init__(self, load=1200.0, pv=4000.0, soc=55.0, volts=52.0):
        self.load, self.pv, self.soc, self.volts = load, pv, soc, volts
        self.out, self.chg, self.ac, self.pmax = "sbu", "solar", 30.0, 5000.0

    def flows(self):
        """(pv, bateria + = oddaje, sieć + = pobór)"""
        pv = self.pv
        if self.out == "util" or self.out == "solar" and self.chg == "both":
            charge = min(pv, self.pmax) if self.out == "util" else max(0.0, pv - self.load)
            if self.chg == "both" and self.soc < 100: charge = min(self.pmax, charge + self.ac * self.volts)
            grid = max(0.0, self.load + charge - pv)
            return pv, -charge, grid, True
        if self.out == "solar":
            return pv, -max(0.0, pv - self.load), max(0.0, self.load - pv), True
        return pv, self.load - pv, 0.0, False                # SBU: słońce, potem bateria


def xm(data):
    r = 0
    for b in data:
        r ^= b << 8
        for _ in range(8): r = (r << 1 ^ 0x1021) & 0xFFFF if r & 0x8000 else r << 1 & 0xFFFF
    return struct.pack(">H", r)


def esc(c): return bytes(b + 1 if b in (0x28, 0x0A, 0x0D) else b for b in c)


class Pi30:
    """Axpert: polecenia tekstowe z sumą XMODEM."""
    OUT = {"0": "util", "1": "solar", "2": "sbu"}; CHG = {"0": "solar", "1": "solar", "2": "both", "3": "solar"}
    def __init__(self, house, pv2=True):
        self.h, self.out, self.chg, self.ac, self.pv2 = house, "2", "3", 30, pv2
        self.sets, self.mute = [], False; self.sync()
    def sync(self): self.h.out, self.h.chg, self.h.ac = self.OUT[self.out], self.CHG[self.chg], self.ac
    def answer(self, raw):
        if self.mute: return b""
        if not raw.endswith(b"\r"): return b""
        cmd = raw[:-3]
        if esc(xm(cmd)) != raw[-3:-1]: return b""
        out = self.text(cmd.decode())
        body = b"(" + out.encode()
        return body + esc(xm(body)) + b"\r"
    def text(self, c):
        pv, bat, grid, line = self.h.flows(); v = self.h.volts
        if c == "QPI": return "PI30"
        if c == "QMOD": return "L" if line else "B"
        if c == "QPIGS":
            a = pv * (0.6 if self.pv2 else 1)
            return f"230.1 50.0 230.0 50.0 {self.h.load * 1.05:04.0f} {self.h.load:04.0f} 022 410 {v:05.2f} {max(0, -bat) / v:03.0f} {self.h.soc:03.0f} 0041 {a / v:04.1f} 250.0 54.10 {max(0, bat) / v:05.0f} 00010110 00 00 {a:05.0f} 010"
        if c == "QPIGS2":
            if not self.pv2: return "NAK"
            return f"{self.h.pv * .4 / 200:04.1f} 200.0 {self.h.pv * .4:05.0f}"
        if c == "QPIRI": return f"230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 42.0 56.4 54.0 2 {self.ac:02d} 080 0 {self.out} {self.chg} 9 01 0 0 54.0 0 1"
        if c == "QMUCHGCR": return "002 010 020 030 040 050 060"
        if c.startswith("QED") and len(c) == 11: return "00012300"
        if c in ("POP00", "POP01", "POP02"): self.out = c[-1]
        elif c in ("PCP00", "PCP01", "PCP02", "PCP03"): self.chg = c[-1]
        elif c.startswith("MUCHGC0") and int(c[7:]) in (2, 10, 20, 30, 40, 50, 60): self.ac = int(c[7:])
        else: return "NAK"
        self.sets.append(c); self.sync(); return "ACK"


class Pi18:
    """InfiniSolar V: ramki ^P / ^S z długością."""
    def __init__(self, house, escape=False):
        self.h, self.out, self.chg, self.ac, self.escape = house, 1, 2, 30, escape
        self.sets, self.mute = [], False; self.sync()
    def sync(self): self.h.out, self.h.chg, self.h.ac = ("solar", "sbu")[self.out], ("solar", "both", "solar")[self.chg], self.ac
    def answer(self, raw):
        if self.mute or raw[:2] not in (b"^P", b"^S"): return b""
        assert int(raw[2:5]) == len(raw) - 5 and xm(raw[:-3]) == raw[-3:-1], raw
        code = esc if self.escape else (lambda x: x)
        t = self.text(raw[5:-3].decode(), raw[1:2] == b"S")
        body = t if isinstance(t, bytes) else f"^D{len(t) + 3:03d}{t}".encode()
        return body + code(xm(body)) + b"\r"
    def text(self, c, setter):
        pv, bat, grid, line = self.h.flows(); v = self.h.volts
        if not setter:
            if c == "PI": return "18"
            if c == "GS": return ",".join(f"{int(round(x))}" for x in (2301, 500, 2300, 500, self.h.load * 1.05, self.h.load, 22, v * 10, 0, 0, max(0, bat) / v, max(0, -bat) / v, self.h.soc, 41, 0, 0, pv, 0, 2500, 0, 0, 2, 2, 1, 1, 1, 0, 0))
            if c == "MOD": return "02" if line else "03"
            if c == "PIRI": return f"2300,217,2300,500,217,5000,5000,480,460,540,420,564,540,2,{self.ac},80,0,{self.out},{self.chg},9,0,0,1,1,0"
            if c == "MUCHGCR": return "002,010,020,030,040"
            if c.startswith("ED"): return "012300"
            return b"^0"
        if c in ("POP0", "POP1"): self.out = int(c[3])
        elif c.startswith("PCP0,"): self.chg = int(c[5])
        elif c.startswith("MUCHGC0,"): self.ac = int(c[8:])
        else: return b"^0"
        self.sets.append(c); self.sync(); return b"^1"


class Rtu:
    """Falownik Modbus za modułem: `sim` to ModbusSim (rejestry), `tick` przelicza moce przed odpowiedzią."""
    def __init__(self, sim, tick=None): self.sim, self.tick, self.mute = sim, tick, False
    def answer(self, raw):
        if self.mute or crc(raw[:-2]) != raw[-2:]: return b""
        if self.tick: self.tick()
        out = raw[:1] + self.sim.pdu(raw[0], raw[1:-2])
        if self.tick: self.tick()
        return out + crc(out)


class Module:
    """Moduł SmartESS: nie słucha na TCP, czeka na „set>server=…” po UDP i sam dzwoni. style: 'framed' albo 'at'."""
    def __init__(self, dev, ip="127.0.0.5", style="framed", routes=((1, 255),), code=1, bare=False, chunk=0):
        self.dev, self.ip, self.style, self.routes, self.code, self.bare, self.chunk = dev, ip, style, set(routes), code, bare, chunk
        self.calls = self.pings = self.beats = 0; self.w = None; self.target = None; self.stray = True
    async def start(self):
        m = self
        class U(asyncio.DatagramProtocol):
            def datagram_received(self, d, addr):
                m.pings += 1
                assert d.startswith(b"set>server=") and d.endswith(b";"), d
                host, port = d[11:-1].decode().split(":"); m.target = (host, int(port)); asyncio.ensure_future(m.dial())
        self.udp, _ = await asyncio.get_running_loop().create_datagram_endpoint(U, local_addr=(self.ip, 58899))
        return self
    async def dial(self):
        if self.w: self.w.close()
        self.calls += 1
        r, self.w = await asyncio.open_connection(*self.target, local_addr=(self.ip, 0))
        asyncio.ensure_future(self.run(r, self.w))
    def frame(self, tid, addr, fc, body): return struct.pack(">HHHBB", tid, self.code, len(body) + (0 if self.bare else 2), addr, fc) + body
    async def out(self, w, data):
        for k in range(0, len(data), self.chunk or max(1, len(data))): w.write(data[k:k + (self.chunk or len(data))]); await w.drain(); await asyncio.sleep(0)
    async def run(self, r, w):
        buf = b""
        try:
            while d := await r.read(1024):
                if self.style == "at":
                    if d.startswith(b"AT+DTUPN?"): await self.out(w, b"AT+DTUPN:Q0012345678901\r\n")
                    elif d[2:3] == b"\0" and len(d) == 16: pass          # ramka „żyję” starszego typu: ignorowana
                    else: await self.out(w, self.dev.answer(d))
                    continue
                buf += d
                while len(buf) >= 8:
                    tid, code, n, addr, fc = struct.unpack(">HHHBB", buf[:8])
                    if len(buf) < 6 + n: break
                    body, buf = buf[8:6 + n], buf[6 + n:]
                    if fc == 1:
                        self.beats += 1; await self.out(w, self.frame(tid, 1, 1, b"W0012345678901"))
                    elif fc == 4:
                        ok = (code, addr) in self.routes
                        if self.stray: await self.out(w, self.frame(tid + 7 & 0xFFFF, addr, 4, b"stare"))        # spóźniona odpowiedź na cudze pytanie
                        await self.out(w, self.frame(tid, addr, 4, self.dev.answer(body) if ok else b""))
        except (ConnectionError, OSError): pass
        finally: w.close()
    def stop(self):
        self.udp.close()
        if self.w: self.w.close()


class RawTcp:
    """Konwerter RS232 → Wi-Fi w trybie przezroczystym."""
    def __init__(self, dev): self.dev = dev
    async def start(self):
        async def c(r, w):
            buf = b""
            while d := await r.read(256):
                buf += d
                while b"\r" in buf:
                    one, buf = buf[:buf.index(b"\r") + 1], buf[buf.index(b"\r") + 1:]
                    for b in self.dev.answer(one): w.write(bytes([b]))
                    await w.drain()
        self.server = await asyncio.start_server(c, "127.0.0.1", 0); self.port = self.server.sockets[0].getsockname()[1]; return self
    def stop(self): self.server.close()


class Lux:
    """Moduł LuxPower / EG4: rejestry w ramkach A1 1A; dosyła też ramki przeznaczone dla chmury producenta."""
    def __init__(self, sim, tick=None, dongle=b"BA12345678", inv=b"1234567890", push=True): self.sim, self.tick, self.dongle, self.inv, self.push = sim, tick, dongle, inv, push
    def frame(self, body, proto=2):
        d = self.dongle + struct.pack("<H", len(body) + 2) + body + crc(body)
        return b"\xa1\x1a" + struct.pack("<HHBB", proto, len(d) + 2, 1, 194) + d
    async def start(self):
        async def c(r, w):
            try:
                while True:
                    f = await r.readexactly(38); assert f[:2] == b"\xa1\x1a" and f[7] == 194 and crc(f[20:36]) == f[36:38]
                    if f[8:18] != self.dongle or f[22:32] != self.inv: continue
                    fc = f[21]; a, n = struct.unpack("<HH", f[32:36])
                    if self.tick: self.tick()
                    if self.push:            # cudze: heartbeat i odczyt innego zakresu
                        w.write(b"\xa1\x1a" + struct.pack("<HHBB", 2, 13, 1, 193) + self.dongle + b"\0")
                        w.write(self.frame(bytes([1, 4]) + self.inv + struct.pack("<H", 40) + bytes([4, 1, 0, 2, 0])))
                    p = self.sim.pdu(1, struct.pack(">BHH", fc, a, n))
                    if self.tick: self.tick()
                    head = bytes([1, p[0]]) + self.inv + struct.pack("<H", a)
                    if p[0] & 0x80: body = head + p[1:2]
                    elif fc == 6: body = head + struct.pack("<H", n)
                    else:
                        regs = struct.unpack(f">{n}H", p[2:]); body = head + bytes([2 * n]) + struct.pack(f"<{n}H", *regs)
                    out = self.frame(body); w.write(out[:9]); await w.drain(); w.write(out[9:]); await w.drain()
            except (asyncio.IncompleteReadError, ConnectionError): w.close()
        self.server = await asyncio.start_server(c, "127.0.0.1", 0); self.port = self.server.sockets[0].getsockname()[1]; return self
    def stop(self): self.server.close()


# ------------------------------------------------------------------ rejestry poszczególnych rodzin + fizyka
def _set(sim, u, kind, d):
    for a, v in d.items(): sim.put(u, kind, a, v)

def smg(sim, h, proto=1):
    _set(sim, 1, "H", {**{a: 0 for a in range(201, 235)}, 184: proto, 643: 6200, 301: 2, 331: 3, 333: 300})
    def tick():
        r = sim.h[1]; h.out, h.chg, h.ac = {0: "util", 1: "solar", 2: "sbu", 3: "solar"}[r[301]], "both" if r[331] == 2 else "solar", r[333] / 10
        pv, b, g, line = h.flows(); v = h.volts
        _set(sim, 1, "H", {201: 2 if line else 3, 202: 2301, 203: 5000, 204: s16(int(g)), 213: int(h.load), 215: int(v * 10), 216: s16(int(-b / v * 10)), 217: s16(int(-b)), 219: 2500, 220: int(pv / 25), 223: int(pv), 226: 41, 229: int(h.soc)})
    tick(); return tick

def srne(sim, h):
    _set(sim, 1, "H", {**{a: 0 for a in (*range(256, 275), *range(528, 564))}, 57860: 2, 57861: 300, 57871: 3})
    def tick():
        r = sim.h[1]; h.out, h.chg, h.ac = {0: "solar", 1: "util", 2: "sbu"}[r[57860]], "both" if r[57871] == 2 else "solar", r[57861] / 10
        pv, b, g, line = h.flows(); v = h.volts
        _set(sim, 1, "H", {256: int(h.soc), 257: int(v * 10), 258: s16(round(b / v * 10)), 263: 2500, 264: int(pv / 25), 265: int(pv), 528: 4 if line else 5, 531: 2301, 539: int(h.load), 544: 410})
    tick(); return tick

def must(sim, h, bms=True):
    u = 4; _set(sim, u, "H", {**({a: 0 for a in range(109, 114)} if bms else {}), **{a: 0 for a in (*range(15201, 15222), *range(25201, 25235), *range(25273, 25276))}, 20106: 0, 20109: 1, 20125: 300, 20143: 3})
    def tick():
        r = sim.h[u]; h.out, h.chg, h.ac = {1: "sbu", 2: "solar", 3: "util", 4: "solar"}[r[20109]], "both" if r[20143] == 2 and r[20106] else "solar", r[20125] / 10
        pv, b, g, line = h.flows(); v = h.volts
        _set(sim, u, "H", {**({113: int(h.soc)} if bms else {}), 15205: 2500, 15207: int(pv / 25), 15208: int(pv), 25205: int(v * 10), 25207: 2301, 25214: s16(int(-g)), 25215: int(h.load), 25233: 41, 25273: s16(int(b)), 25274: s16(int(b / v))})
    tick(); return tick

def spf(sim, h):
    _set(sim, 1, "I", {a: 0 for a in range(0, 90)}); _set(sim, 1, "H", {1: 0, 2: 2, 38: 30})
    def tick():
        r = sim.h[1]; h.out, h.chg, h.ac = {0: "sbu", 1: "solar", 2: "util", 3: "solar"}[r[1]], "both" if r[2] == 1 else "solar", r[38]
        pv, b, g, line = h.flows()
        _set(sim, 1, "I", {1: 2500, 3: be32(int(pv * 10)), 9: be32(int(h.load * 10)), 17: int(h.volts * 100), 18: int(h.soc), 20: 2301, 25: 410, 36: be32(int(g * 10)), 48: be32(123), 77: be32(int(b * 10) & 0xFFFFFFFF)})
    tick(); return tick

def lux(sim, h):
    _set(sim, 1, "I", {a: 0 for a in range(0, 127)}); _set(sim, 1, "H", {**{a: 0 for a in range(0, 200)}, 21: 0x8201, 67: 80, 68: 0x0001, 69: 0x0005, 120: 0x0116, 125: 15, 152: 0, 153: 0, 168: 30})
    def tick():
        r = sim.h[1]; allday = lambda a, b: r[a] == 0 and r[b] == 59 << 8 | 23
        ac = r[21] & 128 and allday(68, 69) and (r[120] >> 1 & 7) == 1 and h.soc < r[67]
        h.out = "util" if ac or allday(152, 153) else "sbu"; h.chg = "both" if ac else "solar"; h.ac = r[168]
        pv, b, g, line = h.flows()
        _set(sim, 1, "I", {1: 2500, 4: int(h.volts * 10), 5: 99 << 8 | int(h.soc), 7: int(pv), 10: int(max(0, -b)), 11: int(max(0, b)), 12: 2301, 27: int(g), 28: 123, 64: 41, 67: 22})
    tick(); return tick
