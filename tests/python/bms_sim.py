"""Symulator BMS-ów na kablu: odpowiada prawdziwymi ramkami zapisanymi z urządzeń (bms_frames.json) albo ramkami złożonymi według
oficjalnych opisów (Daly UART, Pace, rejestry JK). Działa na pseudoterminalu i jako konwerter TCP. Ramki pochodzą z projektów
esphome-*-bms (Apache-2.0), aiobmsble (Apache-2.0) i przykładu z dokumentu Pylontech."""
import asyncio, json, os, pathlib, struct, termios, tty

F = {k: ([bytes.fromhex(x) for x in v] if isinstance(v, list) else bytes.fromhex(v)) for k, v in json.loads((pathlib.Path(__file__).parent / "bms_frames.json").read_text()).items()}


def crc16(b):
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8): c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return struct.pack("<H", c)

def mb(slave, fc, data): b = bytes([slave, fc, len(data)]) + data; return b + crc16(b)
def ln(n): return f"{(-((n >> 8 & 15) + (n >> 4 & 15) + (n & 15))) & 15:X}{n:03X}"
def asc(ver, adr, rtn, info):
    h = info.hex().upper(); b = f"{ver:02X}{adr:02X}46{rtn:02X}{ln(len(h))}{h}"
    return f"~{b}{(-sum(b.encode())) & 0xFFFF:04X}\r".encode()


def jk_regs():
    """Te same dane co ramka JK, ułożone jak rejestry 0x1200 (słowa starszym bajtem do przodu)."""
    f = F["jk_frame"][6:6 + 0xF0]; o = bytearray(f)
    i32 = [0x90, 0x94, 0x98, 0xA0, 0xA8, 0xAC, 0xB0, 0xB4, 0xBC]; u8 = [0xA6, 0xB8, 0xC0, 0xD0]
    for p in range(0, 0xF0, 2):
        if p in u8: continue
        o[p:p + 2] = f[p:p + 2][::-1]
    for p in i32: o[p:p + 4] = f[p:p + 4][::-1]
    return bytes(o)


class Bms:
    """answer(bufor) -> (ile bajtów zjeść, odpowiedź albo b"")"""
    def __init__(self, kind, addr=1): self.kind, self.addr, self.mute, self.bad, self.log = kind, addr, False, 0, []; self.edit = None

    def answer(self, b):
        k = self.kind
        if k == "jbd":
            if len(b) < 7: return 0, b""
            r = {3: F["jbd_info"], 4: F["jbd_cells"], 5: F["jbd_name"]}.get(b[2])
            if b[0] != 0xDD or b[1] != 0xA5 or r is None: return len(b), b""
            if self.edit: r = self.edit(b[2], r)
            x = bytes([0, len(r)]) + r
            return 7, bytes([0xDD, b[2]]) + x + struct.pack(">H", (-sum(x)) & 0xFFFF) + b"\x77"
        if k == "jk_uart": return (0, b"") if len(b) < 21 else (len(b), F["jk_uart"] if b[:2] == b"NW" else b"")
        if k == "ant": return (0, b"") if len(b) < 6 else (6, F["ant"][0] if b[:6].hex() == "dbdb00000000" else b"")
        if k in ("daly_uart", "daly_uart80"):
            if len(b) < 13: return 0, b""
            if b[0] != 0xA5 or b[1] != (0x80 if k.endswith("80") else 0x40): return len(b), b""
            n = 16
            vals = {0x90: [struct.pack(">HHHH", 531, 0, 30000 - 123, 874)], 0x94: [bytes([n, 2, 1, 1, 0]) + struct.pack(">H", 57) + b"\0"],
                    0x50: [struct.pack(">II", 280000, 3200)], 0x93: [bytes([2, 1, 0, 9]) + struct.pack(">I", 244720)],
                    0x95: [bytes([i + 1]) + b"".join(struct.pack(">H", 3310 + 3 * i + j if 3 * i + j < n else 0) for j in range(3)) + b"\0" for i in range(6)],
                    0x96: [bytes([1, 62, 64, 0, 0, 0, 0, 0])], 0x98: [bytes([0x01, 0, 0x40, 0, 0, 0, 0, 0])]}.get(b[2])
            out = b""
            for v in vals or []:
                x = bytes([0xA5, 1, b[2], 8]) + v; out += x + bytes([sum(x) & 255])
            return 13, out
        if k in ("pylontech", "seplos_v2", "pace"):
            j = b.find(b"\r")
            if j < 0: return 0, b""
            t = b[:j].decode("ascii", "ignore"); ver, adr, cid = int(t[1:3], 16), int(t[3:5], 16), int(t[7:9], 16)
            if adr != self.addr or ver != (0x25 if k == "pace" else 0x20): return j + 1, b""
            if k == "pylontech":
                r = {0x42: F["pylon"], 0x93: asc(0x20, adr, 0, bytes([adr]) + b"K180101C12345678"),
                     0x44: asc(0x20, adr, 0, bytes([0, adr, 15]) + bytes(15) + bytes([5]) + bytes(5) + bytes(3) + bytes([0x40, 6, 0, 0, 0]))}.get(cid, asc(0x20, adr, 4, b""))
            elif k == "seplos_v2":
                f = F["seplos2"] if cid == 0x42 else F["seplos2_al"]; r = asc(0x20, adr, 0, f[6:])
            else:
                cells = b"".join(struct.pack(">H", 3301 + i) for i in range(16)); temps = b"".join(struct.pack(">H", 2731 + t) for t in (212, 213, 214, 215, 301, 256))
                r = asc(0x25, adr, 0, b"V1.00-BMS PACE      " if cid == 0xC1 else bytes([0, adr, 16]) + cells + b"\x06" + temps + struct.pack(">hHHBHHH", -1525, 52936, 7600, 3, 10000, 211, 10000) if cid == 0x42
                        else bytes([0, adr, 16]) + bytes(16) + b"\x06" + bytes(9) + bytes([0x02, 0, 6, 0, 0, 0, 1, 0x02, 0x80]))
            return j + 1, r
        # Modbus
        if len(b) < 8: return 0, b""
        if b[1] == 0x10:
            if len(b) < 11: return 0, b""
            ok = b[:9] == bytes([self.addr]) + bytes.fromhex("1016200001020000") and crc16(b[:9]) == b[9:11]
            ack = bytes([self.addr]) + bytes.fromhex("1016200001")
            return 11, (F["jk_frame"] + b"\0" + ack + crc16(ack) if ok and k == "jk_frame" else b"")
        q, s, fc, a, n = b[:8], b[0], b[1], int.from_bytes(b[2:4], "big"), int.from_bytes(b[4:6], "big")
        if crc16(q[:6]) != q[6:]: return len(b), b""
        r = b""
        if k == "jk_regs" and s == self.addr and fc == 3:
            if 0x1200 <= a < 0x1300: d = jk_regs(); r = mb(s, 3, d[a - 0x1200:a - 0x1200 + 2 * n])
            elif a == 0x1400: r = mb(s, 3, b"JK_PB2A16S15P\0\0\0" + b"15A\0\0\0\0\0" + b"15.38\0\0\0" + bytes(8))
        elif k == "daly_d2" and s == 0xD2 and fc == 3: r = mb(0xD2, 3, F["daly_d2_80"][3:3 + 2 * n])
        elif k == "daly_81" and s == 0x81: r = {0: F["daly_81a"], 0x41: F["daly_81b"]}.get(a, b"")
        elif k == "seplos_v3" and s == self.addr: r = {(4, 0x1000): F["seplos3_pia"], (4, 0x1100): F["seplos3_pib"], (1, 0x1200): F["seplos3_pic"]}.get((fc, a), b"")
        elif k == "renogy" and s == self.addr: r = {0x13B2: F["renogy_v"], 0x1388: F["renogy"][0]}.get(a, b"")
        elif k == "pace_modbus" and s == self.addr and fc == 3 and a == 0:
            w = [-1525 & 0xFFFF, 5294, 76, 99, 7600, 10000, 10000, 211, 0, 0x8000, 0, 0x0E00, 1, 0, 0] + [3301 + i for i in range(16)] + [212, 213, 214, 65531, 301, 256]
            r = mb(s, 3, struct.pack(f">{n}H", *w[:n]))
        return 8, r


class Bus:
    """Jeden kabel z kilkoma BMS-ami."""
    def __init__(self, *bms, baud=9600, chunk=24, echo=False, noise=b""):
        self.bms, self.baud, self.chunk, self.echo, self.noise = list(bms), baud, chunk, echo, noise
        self.path = None; self._buf = bytearray(); self._tasks = set(); self.reqs = []; self.port = None; self._srv = None

    async def pty(self):
        self.m, self.s = os.openpty(); tty.setraw(self.s); self.path = os.ttyname(self.s); os.set_blocking(self.m, False)
        asyncio.get_running_loop().add_reader(self.m, self._read); return self

    async def tcp(self):
        self._w = []
        async def on(r, w):
            self._w.append(w)
            try:
                while d := await r.read(1024):
                    self._buf += d; await self._serve(w.write)
            except OSError: pass
        self._srv = await asyncio.start_server(on, "127.0.0.1", 0); self.port = self._srv.sockets[0].getsockname()[1]; return self

    async def stop(self):
        for t in list(self._tasks): t.cancel()
        if self._srv:
            self._srv.close()
            for w in self._w: w.close()
        else:
            asyncio.get_running_loop().remove_reader(self.m)
            for fd in (self.m, self.s):
                try: os.close(fd)
                except OSError: pass

    def _read(self):
        try: self._buf += os.read(self.m, 4096)
        except OSError: return
        if termios.tcgetattr(self.s)[5] != getattr(termios, f"B{self.baud}"): self._buf.clear(); return
        t = asyncio.get_running_loop().create_task(self._serve(lambda d: os.write(self.m, d))); self._tasks.add(t); t.add_done_callback(self._tasks.discard)

    async def _serve(self, write):
        b = bytes(self._buf)
        if not b: return
        eat = 0
        for x in self.bms:
            try: n, r = x.answer(b)
            except Exception: n, r = len(b), b""          # obcy protokół
            eat = max(eat, n)
            if r and not x.mute:
                self.reqs.append((x.addr, b[:n]))
                if x.bad: x.bad -= 1; r = r[:-3] + bytes([r[-3] ^ 0x5A]) + r[-2:]
                r = (b[:n] if self.echo else b"") + self.noise + r
                self._buf.clear()
                for i in range(0, len(r), self.chunk): write(r[i:i + self.chunk]); await asyncio.sleep(0.0005)
                return
        if eat: del self._buf[:eat]
