"""Symulator falownika po Modbus TCP / RTU-over-TCP / GoodWe UDP: osobne rejestry holding i input dla każdego numeru urządzenia.

Jest „surowy”: nieznany adres zwraca wyjątek 2, jak większość prawdziwych falowników. Sprawdza nasz kod, a nie zgodność z prawdziwym sprzętem."""
import asyncio, struct


def crc(msg):
    r = 0xFFFF
    for b in msg:
        r ^= b
        for _ in range(8):
            r = (r >> 1) ^ 0xA001 if r & 1 else r >> 1
    return struct.pack("<H", r)


def s16(v): return v & 0xFFFF
def be32(v): return [(v >> 16) & 0xFFFF, v & 0xFFFF]
def le32(v): return be32(v)[::-1]
def be64(v): return [(v >> s) & 0xFFFF for s in (48, 32, 16, 0)]
def f32be(v): return list(struct.unpack(">HH", struct.pack(">f", v)))
def f32le(v): return f32be(v)[::-1]
def text(t, n): b = t.encode().ljust(2 * n, b"\0"); return list(struct.unpack(f">{n}H", b))


class ModbusSim:
    def __init__(self, mode="tcp"):
        self.mode, self.h, self.i = mode, {}, {}         # unit -> {adres: słowo}
        self.log, self.readonly, self.chunk = [], set(), 0
        self.mute = False
        self.server = self.port = None
        self.connections = 0

    def put(self, unit, kind, start, words):
        t = (self.h if kind == "H" else self.i).setdefault(unit, {})
        for k, w in enumerate(words if isinstance(words, list) else [words]):
            t[start + k] = w & 0xFFFF

    def writes(self): return [x for x in self.log if x[0] in (6, 16)]

    def pdu(self, unit, req):
        fc = req[0]; t = (self.i if fc == 4 else self.h).get(unit)
        if t is None:
            return bytes([fc | 0x80, 2 if unit in self.h or unit in self.i else 11])
        if fc in (3, 4):
            a, n = struct.unpack(">HH", req[1:5]); self.log.append((fc, unit, a, n))
            if any(x not in t for x in range(a, a + n)):
                return bytes([fc | 0x80, 2])
            return bytes([fc, 2 * n]) + b"".join(struct.pack(">H", t[x]) for x in range(a, a + n))
        if fc == 6:
            a, v = struct.unpack(">HH", req[1:5]); vals = [v]
        elif fc == 16:
            a, n, _b = struct.unpack(">HHB", req[1:6]); vals = list(struct.unpack(f">{n}H", req[6:6 + 2 * n]))
        else:
            return bytes([fc | 0x80, 1])
        self.log.append((fc, unit, a, vals))
        if a in self.readonly:
            return bytes([fc | 0x80, 3])
        for k, v in enumerate(vals):
            t[a + k] = v
        return req[:5]

    async def _send(self, w, data):
        if not self.chunk:
            w.write(data); await w.drain(); return
        for k in range(0, len(data), self.chunk):         # odpowiedź pocięta na kawałki, jak w wolnych modułach
            w.write(data[k:k + self.chunk]); await w.drain(); await asyncio.sleep(0.001)

    async def _client(self, r, w):
        self.connections += 1
        try:
            while True:
                if self.mode == "rtu":
                    head = await r.readexactly(2)
                    rest = await r.readexactly(6 if head[1] in (3, 4, 6) else 5)
                    if head[1] == 16: rest += await r.readexactly(rest[4] + 2)
                    adu = head + rest; assert crc(adu[:-2]) == adu[-2:]
                    out = adu[:1] + self.pdu(adu[0], adu[1:-2]); out += crc(out)
                else:
                    tid, _p, n = struct.unpack(">HHH", await r.readexactly(6)); body = await r.readexactly(n)
                    p = self.pdu(body[0], body[1:]); out = struct.pack(">HHHB", tid, 0, len(p) + 1, body[0]) + p
                if self.mute: continue
                await self._send(w, out)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            w.close()

    async def start(self):
        if self.mode == "udp":
            sim = self
            class P(asyncio.DatagramProtocol):
                def connection_made(self, t): self.t = t
                def datagram_received(self, d, addr):
                    if sim.mute: return
                    assert crc(d[:-2]) == d[-2:]
                    out = d[:1] + sim.pdu(d[0], d[1:-2]); out = b"\xaa\x55" + out + crc(out)
                    cut = sim.chunk or len(out)
                    for k in range(0, len(out), cut): self.t.sendto(out[k:k + cut], addr)
            t, _ = await asyncio.get_running_loop().create_datagram_endpoint(P, local_addr=("127.0.0.1", 0))
            self.server, self.port = t, t.get_extra_info("sockname")[1]
        else:
            self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
            self.port = self.server.sockets[0].getsockname()[1]
        return self

    def stop(self): self.server.close()


def sunspec(sim, unit, models, base=40000):
    """models: [(numer, [słowa po nagłówku])] — układa łańcuch modeli SunSpec i zwraca {numer: adres}."""
    at, where = base + 2, {}
    sim.put(unit, "H", base, [0x5375, 0x6E53])
    for num, words in models:
        where.setdefault(num, at); sim.put(unit, "H", at, [num, len(words), *words]); at += 2 + len(words)
    sim.put(unit, "H", at, [0xFFFF, 0])
    return where
