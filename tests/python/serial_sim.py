"""Symulator falownika na kablu USB-RS485: pseudoterminal z Modbus RTU, odpowiedzi w kawałkach jak na prawdziwym łączu.

Umie echo zapytania, śmieci przed ramką, zepsute CRC, ciszę i inną prędkość. Nie dowodzi zgodności z prawdziwym kablem."""
import asyncio, os, struct, termios, tty
from logger_sim import LoggerSim, get_crc


class CableSim(LoggerSim):
    def __init__(self, slave=1, baud=9600, chunk=16):
        super().__init__(slave=slave)
        self.baud, self.chunk = baud, chunk
        self.echo = False; self.noise = b""; self.bad_crc = 0; self.path = None; self.seen = []
        self._buf = bytearray(); self._tasks = set()

    async def start(self):
        self.m, self.s = os.openpty()
        tty.setraw(self.s); self.path = os.ttyname(self.s); os.set_blocking(self.m, False)
        asyncio.get_running_loop().add_reader(self.m, self._read)
        return self

    async def stop(self):
        asyncio.get_running_loop().remove_reader(self.m)
        for t in list(self._tasks): t.cancel()
        for fd in (self.m, self.s):
            try: os.close(fd)
            except OSError: pass

    def _read(self):
        try: self._buf += os.read(self.m, 4096)
        except OSError: return
        speed = termios.tcgetattr(self.s)[5]
        if speed != getattr(termios, f"B{self.baud}"):      # inna prędkość: falownik widzi bełkot i milczy
            self._buf.clear(); return
        while len(self._buf) >= 8:
            fc = self._buf[1]; n = 9 + self._buf[6] if fc == 16 else 8
            if len(self._buf) < n: return
            req = bytes(self._buf[:n]); del self._buf[:n]
            assert get_crc(req[:-2]) == req[-2:], req.hex(" ")
            self.seen.append(req[0])
            if req[0] != self.slave: continue
            if self.drop_next: self.drop_next -= 1; continue
            r = bytes([self.slave]) + self._pdu(fc, req[2:-2]); r += get_crc(r)
            if self.bad_crc: self.bad_crc -= 1; r = r[:-1] + bytes([r[-1] ^ 0xFF])
            t = asyncio.get_running_loop().create_task(self._reply((req if self.echo else b"") + self.noise + r))
            self._tasks.add(t); t.add_done_callback(self._tasks.discard)

    async def _reply(self, data):
        for i in range(0, len(data), self.chunk):
            os.write(self.m, data[i:i + self.chunk]); await asyncio.sleep(0.001)
