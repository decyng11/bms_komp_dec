"""Zarządzanie bateriami BMS: lista, odczyt w tle z ponownym łączeniem, statystyki, historia, alarmy, udostępnianie.

EMS nigdy niczego do BMS-ów nie zapisuje i nie steruje falownikiem na podstawie tych danych — to podgląd i ostrzeżenia."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import secrets
import time
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..helpers import ThrottledStore
from . import cable, link, sample
from .mqttlink import MqttLink
from .sources import MAC, SOURCES, Ble, EntitySource, SourceError, explain

_LOGGER = logging.getLogger(__name__)
MAX_BATS = 32
POLLS = (3, 5, 10, 30, 60)
LOST_S = 30.0                       # po tylu sekundach bez odczytu bateria jest „bez połączenia”
GAP_S = 90.0                        # dłuższej przerwy nie doliczamy do energii
BUCKET_S = 300
HIST_N = 3 * 288
DAYS_N = 400
TOKEN_S = 600.0
DEF_OPTS = {"poll": 3, "ent_s": 3, "share": False, "gw_name": "EMS"}
_ID = re.compile(r"[a-z0-9]{4,16}")


def _f(v: Any, lo: float, hi: float) -> float | None:
    x = sample.num(v)
    return x if x is not None and lo <= x <= hi else None


def _lan(host: str, cloud: bool) -> bool:
    """Konwerter ma stać w sieci domowej. Z chmury: tylko adres IP z tej sieci (bez nazw i bez tego urządzenia)."""
    if not link.valid_host(host):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return not cloud and not re.fullmatch(r"[\d.]+", host)
    return ip.is_private and not ip.is_unspecified and not ip.is_multicast and not (cloud and (ip.is_loopback or ip.is_link_local))


def clean_cfg(raw: dict[str, Any]) -> dict[str, Any]:
    """Sprawdza ustawienia baterii (z panelu albo z pliku). ValueError z tekstem dla użytkownika."""
    src = raw.get("src")
    if src not in SOURCES:
        raise ValueError("Nieznany sposób połączenia")
    out: dict[str, Any] = {"src": src, "name": " ".join(str(raw.get("name") or "").split())[:40] or "Bateria", "total": raw.get("total") is not False,
                           "on": raw.get("on") is not False, "kwh": None}
    if raw.get("kwh") not in (None, "", 0, "0"):
        out["kwh"] = _f(raw["kwh"], 0.1, 2000)
        if out["kwh"] is None:
            raise ValueError("Pojemność musi być liczbą od 0,1 do 2000 kWh")
    if src == "ble":
        mac = str(raw.get("mac") or "").upper().replace("-", ":")
        if not MAC.fullmatch(mac):
            raise ValueError("Nieprawidłowy adres Bluetooth")
        typ = str(raw.get("type") or "")
        if not re.fullmatch(r"[a-z0-9_]{2,40}_bms", typ):
            raise ValueError("Wybierz rodzaj BMS")
        out.update(mac=mac, type=typ, pin=str(raw.get("pin") or "")[:32], release=bool(raw.get("release")))
    elif src == "cable":
        drv = cable.DRIVERS.get(str(raw.get("proto") or ""))
        if drv is None:
            raise ValueError("Wybierz rodzaj BMS")
        via = "tcp" if raw.get("via") == "tcp" else "serial"
        addr = _f(raw.get("addr") if raw.get("addr") not in (None, "") else drv.addrs[0], drv.addr_min, drv.addr_max) if drv.has_addr else 0
        if addr is None:
            raise ValueError(f"Numer baterii musi być od {drv.addr_min} do {drv.addr_max}")
        out.update(via=via, proto=drv.key, addr=int(addr))
        if via == "tcp":
            host = str(raw.get("host") or "").strip()
            port = _f(raw.get("port"), 1, 65535)
            if not _lan(host, bool(raw.get("cloud"))) or port is None:
                raise ValueError("Nieprawidłowy adres albo port konwertera")
            out.update(host=host, port=int(port))
        else:
            port = str(raw.get("port") or "")
            if not link.valid_port(port):
                raise ValueError("Wybierz port USB")
            baud = int(_f(raw.get("baud"), 1200, 1_000_000) or drv.bauds[0])
            if baud not in (2400, 4800, 9600, 19200, 38400, 57600, 115200):
                raise ValueError("Nieprawidłowa prędkość")
            out.update(port=port, baud=baud)
    elif src == "ha":
        did = str(raw.get("device_id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", did):
            raise ValueError("Wybierz urządzenie")
        out.update(device_id=did, invert=bool(raw.get("invert")))
    else:
        gw, bid = str(raw.get("gw") or ""), str(raw.get("bid") or "")
        if not re.fullmatch(r"[a-z0-9]{6,32}", gw) or not re.fullmatch(r"[a-z0-9]{1,32}", bid):
            raise ValueError("Wybierz baterię z drugiego EMS")
        out.update(gw=gw, bid=bid)
    return out


def same_device(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["src"] != b["src"]:
        return False
    if a["src"] == "ble":
        return a["mac"] == b["mac"]
    if a["src"] == "ha":
        return a["device_id"] == b["device_id"]
    if a["src"] == "mqtt":
        return (a["gw"], a["bid"]) == (b["gw"], b["bid"])
    if a["via"] != b["via"] or link.Links.key(a) != link.Links.key(b):
        return False
    return not cable.DRIVERS[a["proto"]].has_addr or a["addr"] == b["addr"]


class Battery:
    """Jedna bateria: ostatni odczyt, stan połączenia, pętla odczytu."""

    def __init__(self, mgr: Manager, bid: str, cfg: dict[str, Any]) -> None:
        self.mgr, self.id, self.cfg = mgr, bid, cfg
        self.s: dict[str, Any] | None = None
        self.at = 0.0                                       # monotonic ostatniego udanego odczytu
        self.err = ""
        self.fails = 0
        self.reconnects = 0
        self.paused = 0.0                                   # do kiedy (monotonic) EMS nie zajmuje Bluetooth
        self.info: dict[str, str] = {}
        self.avg_p: float | None = None                     # wygładzona moc do szacowania czasu
        self.src = None
        self.task: asyncio.Task | None = None
        self._cell_at = 0.0
        self._wake = asyncio.Event()

    @property
    def ok(self) -> bool:
        return self.s is not None and bool(self.at) and time.monotonic() - self.at <= max(LOST_S, 2.5 * self.period)

    @property
    def period(self) -> float:
        p = float(self.mgr.opts["poll"])
        return max(p, 30.0) if self.cfg.get("release") else p

    @property
    def state(self) -> str:
        if not self.cfg["on"]:
            return "off"
        if self.paused > time.monotonic():
            return "paused"
        if self.ok:
            return "ok"
        return "lost" if self.at or self.fails >= 2 else "connecting"

    def cap(self) -> float | None:
        return sample.capacity_kwh(self.s or {}, self.cfg.get("kwh"))

    async def run(self) -> None:
        self.src = SOURCES[self.cfg["src"]](self.mgr, self.cfg)
        try:
            while True:
                t0 = time.monotonic()
                if self.paused > t0:
                    await self._close()
                    await self._sleep(self.paused - t0)
                    continue
                try:
                    async with asyncio.timeout(self.src.timeout):
                        s = await self.src.read()
                except asyncio.CancelledError:
                    raise
                except Exception as err:  # noqa: BLE001 — każdy błąd źródła = brak odczytu i ponowne łączenie
                    self._failed(err)
                    if self.cfg["src"] != "ha":
                        await self._close()
                    await self._sleep(min(60.0, max(self.period, 3.0 * 2 ** min(self.fails - 1, 5))) if self.cfg["src"] in ("ble", "cable") else 5.0)
                    continue
                if self.fails >= 2 and self.at:
                    self.reconnects += 1
                self.fails, self.err = 0, ""
                self.info = self.src.info or self.info
                self.mgr.apply(self, s)
                await self._sleep(max(0.2, self.period - (time.monotonic() - t0)))
        finally:
            await self._close()

    def _failed(self, err: Exception) -> None:
        self.fails += 1
        self.err = explain(err, self.cfg["src"])
        if not isinstance(err, (SourceError, TimeoutError, OSError, ValueError)) and self.fails == 1:
            _LOGGER.debug("EMS BMS %s: %r", self.cfg["name"], err)
        self.mgr.changed(self)

    async def _sleep(self, seconds: float) -> None:
        self._wake.clear()
        try:
            await asyncio.wait_for(self._wake.wait(), seconds)
        except TimeoutError:
            pass

    async def _close(self) -> None:
        if self.src is not None:
            try:
                await self.src.close()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS BMS %s: zamykanie: %r", self.cfg["name"], err)

    def start(self) -> None:
        if self.task is None and self.cfg["on"]:
            self.task = self.mgr.hass.async_create_background_task(self.run(), f"ems-bms-{self.id}") if hasattr(self.mgr.hass, "async_create_background_task") \
                else asyncio.get_running_loop().create_task(self.run())

    async def stop(self) -> None:
        t, self.task = self.task, None
        if t is not None:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)

    def pause(self, minutes: float) -> None:
        self.paused = time.monotonic() + minutes * 60 if minutes else 0.0
        self._wake.set()

    def row(self) -> dict[str, Any]:
        """Dane do panelu, Gatewaya i encji."""
        ok = self.ok
        return {"id": self.id, "name": self.cfg["name"], "src": self.cfg["src"], "total": self.cfg["total"], "state": self.state, "ok": ok, "s": self.s if self.s else None,
                "age": round(time.monotonic() - self.at, 1) if self.at else None, "err": "" if ok else self.err, "cap_kwh": self.cap(), "info": self.info,
                "reconnects": self.reconnects}


class Manager:
    def __init__(self, rt) -> None:
        self.rt, self.hass = rt, rt.hass
        self.store = ThrottledStore(rt.hass, 1, "bms_komp_dec_batteries", delay=300)
        self.hist_store = ThrottledStore(rt.hass, 1, "bms_komp_dec_batteries_hist", delay=900)
        self.bats: dict[str, Battery] = {}
        self.stats: dict[str, dict[str, Any]] = {}
        self.hist: dict[str, list[list[Any]]] = {}
        self.opts: dict[str, Any] = dict(DEF_OPTS)
        self.gw_id = ""
        self.links = link.Links()
        self.ble = Ble(rt.hass)
        self.mq = MqttLink(self)
        self._tokens: dict[str, tuple[float, dict[str, Any], dict[str, Any]]] = {}
        self._probing = False
        self._acc: dict[str, dict[str, Any]] = {}
        self._warn: dict[str, float] = {}
        self._listeners: list[Any] = []                      # encje: wołane przy każdej zmianie
        self._platforms: dict[str, Any] = {}
        self._share_task: asyncio.Task | None = None
        self._ops = asyncio.Lock()
        self._down = False

    # -------------------------------------------------------------- zapis
    def _dump(self) -> dict[str, Any]:
        return {"gw": self.gw_id, "opts": self.opts, "list": [{"id": b.id, **b.cfg} for b in self.bats.values()], "stats": self.stats}

    def _save(self) -> None:
        self.store.request_save(self._dump)

    async def _save_now(self) -> None:
        await self.store.async_save_now(self._dump())

    async def async_load(self) -> None:
        d = await self.store.async_load()
        d = d if isinstance(d, dict) else {}
        gw = d.get("gw")
        self.gw_id = gw if isinstance(gw, str) and re.fullmatch(r"[a-z0-9]{6,32}", gw) else secrets.token_hex(5)
        self.opts = self._clean_opts(d.get("opts") if isinstance(d.get("opts"), dict) else {})
        for raw in (d.get("list") if isinstance(d.get("list"), list) else [])[:MAX_BATS]:
            try:
                bid = str(raw["id"])
                if _ID.fullmatch(bid) and bid not in self.bats:
                    self.bats[bid] = Battery(self, bid, clean_cfg(raw))
            except (ValueError, KeyError, TypeError) as err:
                _LOGGER.warning("EMS BMS: pominięto uszkodzony wpis baterii: %s", err)
        st = d.get("stats") if isinstance(d.get("stats"), dict) else {}
        self.stats = {k: self._clean_stats(v) for k, v in st.items() if k in self.bats}
        h = await self.hist_store.async_load()
        if isinstance(h, dict):
            self.hist = {k: [r for r in v if isinstance(r, list) and len(r) == 6 and isinstance(r[0], (int, float))][-HIST_N:]
                         for k, v in h.items() if k in self.bats and isinstance(v, list)}

    @staticmethod
    def _clean_opts(o: dict[str, Any]) -> dict[str, Any]:
        out = dict(DEF_OPTS)
        for k in ("poll", "ent_s"):
            v = sample.num(o.get(k))
            if v in POLLS:
                out[k] = int(v)
        out["share"] = o.get("share") is True
        out["gw_name"] = " ".join(str(o.get("gw_name") or "").split())[:40] or DEF_OPTS["gw_name"]
        return out

    @staticmethod
    def _clean_stats(v: Any) -> dict[str, Any]:
        out: dict[str, Any] = {"days": {}, "months": {}, "tot": [0.0, 0.0], "since": None, "lo": [], "hi": [], "n": 0}
        if not isinstance(v, dict):
            return out
        for k, r in (v.get("days") or {}).items() if isinstance(v.get("days"), dict) else ():
            if re.fullmatch(r"\d{4}-\d\d-\d\d", str(k)) and isinstance(r, list) and len(r) == 7:
                out["days"][k] = [sample.num(x) for x in r]
        for k, r in (v.get("months") or {}).items() if isinstance(v.get("months"), dict) else ():
            if re.fullmatch(r"\d{4}-\d\d", str(k)) and isinstance(r, list) and len(r) == 2:
                out["months"][k] = [max(0.0, sample.num(x) or 0.0) for x in r]
        t = v.get("tot")
        if isinstance(t, list) and len(t) == 2:
            out["tot"] = [max(0.0, sample.num(x) or 0.0) for x in t]
        out["since"] = v["since"] if isinstance(v.get("since"), str) else None
        for k in ("lo", "hi"):
            if isinstance(v.get(k), list):
                out[k] = [int(sample.num(x) or 0) for x in v[k][:64]]
        out["n"] = int(sample.num(v.get("n")) or 0)
        return out

    # -------------------------------------------------------------- praca w tle
    async def start(self) -> None:
        self._down = False
        if self.opts["share"] or any(b.cfg["src"] == "mqtt" for b in self.bats.values()):
            await self._mq_on()
        for b in self.bats.values():
            b.start()
        if self.bats:
            self._share_loop()

    async def _mq_on(self) -> None:
        try:
            await self.mq.ensure()
        except Exception as err:  # noqa: BLE001 — broker jeszcze nie gotowy: tick spróbuje ponownie
            _LOGGER.debug("EMS BMS: MQTT: %s", err)

    def _share_loop(self) -> None:
        if self._share_task is None or self._share_task.done():
            self._share_task = asyncio.get_running_loop().create_task(self._share_run(), name="ems-bms-share")

    async def _share_run(self) -> None:
        """Co sekundę: Gateway i odświeżenie encji (także wtedy, gdy bateria zamilkła)."""
        while not self._down:
            try:
                await self.mq.share([b.row() for b in self.bats.values()], max(3.0, float(self.opts["poll"])))
                self.notify()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS BMS: %r", err)
            await asyncio.sleep(1)

    async def shutdown(self) -> None:
        self._down = True
        t, self._share_task = self._share_task, None
        if t is not None:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
        await asyncio.gather(*(b.stop() for b in self.bats.values()), return_exceptions=True)
        await self.mq.stop()
        self._listeners.clear()

    def notify(self) -> None:
        for fn in list(self._listeners):
            try:
                fn()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS BMS encja: %r", err)

    def changed(self, _b: Battery) -> None:
        """Miejsce na reakcję po zmianie stanu połączenia (encje odświeża pętla co sekundę)."""

    # -------------------------------------------------------------- statystyki
    def apply(self, b: Battery, s: dict[str, Any], now: datetime | None = None, mono: float | None = None) -> None:
        now = dt_util.as_local(now or dt_util.now())
        mono = time.monotonic() if mono is None else mono
        prev, prev_at = b.s, b.at
        b.s, b.at = s, mono
        st = self.stats.setdefault(b.id, self._clean_stats(None))
        day, mon = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        if st["since"] is None:
            st["since"] = day
        p = s.get("power")
        if p is not None:
            b.avg_p = p if b.avg_p is None or not prev_at or mono - prev_at > GAP_S else b.avg_p + (p - b.avg_p) * min(1.0, (mono - prev_at) / 180.0)
        d = st["days"].setdefault(day, [0.0, 0.0, None, None, None, None, None])      # ładowanie, rozładowanie, SOC min, max, różnica ogniw max, temp. min, max
        dt = mono - prev_at if prev_at else 0.0
        if p is not None and prev is not None and prev.get("power") is not None and 0 < dt <= GAP_S:
            kwh = (p + prev["power"]) / 2 * dt / 3.6e6
            i = 0 if kwh >= 0 else 1
            for row in (d, st["months"].setdefault(mon, [0.0, 0.0]), st["tot"]):
                row[i] = row[i] + abs(kwh)
        for i, k, fn in ((2, "soc", min), (3, "soc", max), (4, "delta_mv", max), (5, "temp_min", min), (6, "temp_max", max)):
            if s.get(k) is not None:
                d[i] = s[k] if d[i] is None else fn(d[i], s[k])
        if len(st["days"]) > DAYS_N:
            for k in sorted(st["days"])[: len(st["days"]) - DAYS_N]:
                del st["days"][k]
        self._weak(b, s, st, mono)
        self._bucket(b, s, now)
        self._save()

    @staticmethod
    def _weak(b: Battery, s: dict[str, Any], st: dict[str, Any], mono: float) -> None:
        """Raz na minutę: które ogniwo jest skrajne (tylko przy różnicy, której nie robi sam pomiar)."""
        n = len(s["cells"])
        if mono - b._cell_at < 60 or n < 2 or (s.get("delta_mv") or 0) < 8 or None in s["cells"]:
            return
        b._cell_at = mono
        for k, no in (("lo", s["cell_min_no"]), ("hi", s["cell_max_no"])):
            if len(st[k]) != n:
                st["lo"], st["hi"], st["n"] = [0] * n, [0] * n, 0
            st[k][no - 1] += 1
        st["n"] += 1
        if st["n"] >= 20000:                                 # starsze obserwacje ważą coraz mniej
            st["lo"], st["hi"], st["n"] = [x // 2 for x in st["lo"]], [x // 2 for x in st["hi"]], st["n"] // 2

    def _bucket(self, b: Battery, s: dict[str, Any], now: datetime) -> None:
        t = int(now.timestamp()) // BUCKET_S * BUCKET_S
        a = self._acc.get(b.id)
        if a is None or a["t"] != t:
            a = self._acc[b.id] = {"t": t, "p": 0.0, "n": 0, "d": None}
        if s.get("power") is not None:
            a["p"] += s["power"]
            a["n"] += 1
        if s.get("delta_mv") is not None:
            a["d"] = max(a["d"] or 0, s["delta_mv"])
        row = [t, s.get("soc"), round(a["p"] / a["n"]) if a["n"] else None, a["d"], s.get("temp_max"), s.get("voltage")]
        h = self.hist.setdefault(b.id, [])
        if h and h[-1][0] == t:
            h[-1] = row
        else:
            h.append(row)
            del h[:-HIST_N]
            self.hist_store.request_save(lambda: self.hist)

    def weak_cells(self, bid: str) -> dict[str, Any] | None:
        st = self.stats.get(bid)
        if not st or st["n"] < 60 or not st["lo"]:
            return None
        lo, hi = max(st["lo"]), max(st["hi"])
        return {"lo": st["lo"].index(lo) + 1, "lo_pct": round(lo / st["n"] * 100), "hi": st["hi"].index(hi) + 1, "hi_pct": round(hi / st["n"] * 100), "n": st["n"]}

    def eta(self, b: Battery, row: dict[str, Any]) -> dict[str, Any] | None:
        """Ile godzin do pełna albo do pusta przy obecnej (wygładzonej) mocy."""
        s, cap, p = row["s"] or {}, row["cap_kwh"], b.avg_p
        if not row["ok"] or not cap or s.get("soc") is None or p is None or abs(p) < max(30.0, cap * 5):
            return None
        kwh = cap * ((100 - s["soc"]) if p > 0 else s["soc"]) / 100
        h = kwh / (abs(p) / 1000)
        return {"to": "full" if p > 0 else "empty", "h": round(h, 1)} if h < 200 else None

    # -------------------------------------------------------------- widoki
    def energy(self, bid: str) -> dict[str, list[float]]:
        st = self.stats.get(bid) or self._clean_stats(None)
        now = dt_util.as_local(dt_util.now())
        day = st["days"].get(now.strftime("%Y-%m-%d")) or [0.0, 0.0]
        return {"day": [round(day[0] or 0, 3), round(day[1] or 0, 3)], "month": [round(x, 2) for x in st["months"].get(now.strftime("%Y-%m"), [0.0, 0.0])],
                "tot": [round(x, 2) for x in st["tot"]]}

    def total(self, rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        rows = rows if rows is not None else [b.row() for b in self.bats.values()]
        t = sample.combine(rows)
        for k in ("day", "month", "tot"):
            t[k] = [round(sum(self.energy(r["id"])[k][i] for r in rows if r["total"]), 3) for i in (0, 1)]
        return t

    def _public_cfg(self, cfg: dict[str, Any]) -> dict[str, Any]:
        out = {k: v for k, v in cfg.items() if k != "pin"}
        if cfg["src"] == "ble":
            out["pin_set"] = bool(cfg.get("pin"))
        return out

    def live(self) -> dict[str, Any]:
        """Bieżące dane do zakładki (panel pyta co kilka sekund tylko wtedy, gdy zakładka jest otwarta)."""
        rows = []
        for b in self.bats.values():
            r = b.row()
            r.update(cfg=self._public_cfg(b.cfg), energy=self.energy(b.id), weak=self.weak_cells(b.id), eta=self.eta(b, r),
                     pause_s=max(0, round(b.paused - time.monotonic())) if b.paused else 0)
            rows.append(r)
        inv = self.rt.soc()
        return {"bats": rows, "total": self.total(rows), "inv_soc": round(inv, 1) if inv is not None else None, "opts": self.opts, "polls": list(POLLS),
                "mqtt": self.mq.reason(), "now": int(time.time())}

    def history(self, bid: str | None = None) -> dict[str, Any]:
        """Dane wykresów: ostatnie 3 dni co 5 minut, dni i miesiące."""
        out = []
        for b in self.bats.values():
            if bid and b.id != bid:
                continue
            st = self.stats.get(b.id) or self._clean_stats(None)
            out.append({"id": b.id, "name": b.cfg["name"], "total": b.cfg["total"], "since": st["since"], "h": self.hist.get(b.id, []),
                        "days": {k: [round(x, 3) if x is not None else None for x in v] for k, v in sorted(st["days"].items())},
                        "months": {k: [round(x, 2) for x in v] for k, v in sorted(st["months"].items())}})
        return {"bats": out, "now": int(time.time())}

    # -------------------------------------------------------------- skan, próba, zmiany
    async def scan(self, src: str) -> dict[str, Any]:
        """Lista tego, co można dodać danym sposobem. Zawsze zwraca powód, gdy lista jest pusta."""
        out: dict[str, Any] = {"src": src, "rows": [], "why": ""}
        mine = [b.cfg for b in self.bats.values()]
        try:
            if src == "ble":
                rows = await self.ble.scan()
                for r in rows:
                    r["added"] = any(c["src"] == "ble" and c["mac"] == r["mac"] for c in mine)
                    if r["added"] and not r["type"]:
                        r["type"] = next(c["type"] for c in mine if c["src"] == "ble" and c["mac"] == r["mac"])
                out["rows"], out["types"] = rows, await self.ble.types()
                if not rows:
                    out["why"] = "Nie widzę żadnych urządzeń Bluetooth. Podejdź bliżej z odbiornikiem i zamknij aplikację BMS w telefonie."
            elif src == "cable":
                from ..direct.port import list_ports
                out["rows"] = await self.hass.async_add_executor_job(list_ports)
                out["drivers"] = cable.catalog()
                used = {link.port_key(c["port"]) for c in mine if c["src"] == "cable" and c["via"] == "serial"}
                for r in out["rows"]:
                    r["added"] = link.port_key(r["path"]) in used
            elif src == "ha":
                out["rows"] = EntitySource.scan(self.hass)
                for r in out["rows"]:
                    r["added"] = any(c["src"] == "ha" and c["device_id"] == r["device_id"] for c in mine)
                if not out["rows"]:
                    out["why"] = "Nie znalazłem w Home Assistancie urządzenia z napięciem, prądem, stanem naładowania i ogniwami."
            elif src == "mqtt":
                out["why"] = self.mq.reason()
                if not out["why"]:
                    await self.mq.ensure()
                    for _ in range(12):                      # bramka nadaje co kilka sekund, a broker oddaje ostatnią wiadomość od razu
                        if any(r["live"] for r in self.mq.scan()):
                            break
                        await asyncio.sleep(0.5)
                    out["rows"] = self.mq.scan()
                    for r in out["rows"]:
                        r["added"] = any(c["src"] == "mqtt" and (c["gw"], c["bid"]) == (r["gw"], r["bid"]) for c in mine)
                    if not out["rows"]:
                        out["why"] = "Nie widzę innego EMS, który udostępnia baterie. Włącz tam „Gateway” i podłącz ten sam broker MQTT."
            else:
                raise ValueError("Nieznany sposób połączenia")
        except (SourceError, link.LinkError) as err:
            out["why"] = str(err)
        return out

    def _conflict(self, cfg: dict[str, Any], skip: str | None = None) -> None:
        for b in self.bats.values():
            if b.id != skip and same_device(b.cfg, cfg):
                raise ValueError(f"Ta bateria jest już dodana jako „{b.cfg['name']}”.")
        if cfg["src"] == "cable" and cfg["via"] == "serial":
            key = link.port_key(cfg["port"])
            for port, name in self._inverter_ports():
                if link.port_key(port) == key:
                    raise ValueError(f"Na tym kablu pracuje falownik „{name}”. Bateria potrzebuje osobnego kabla.")

    def _inverter_ports(self) -> list[tuple[str, str]]:
        out = []
        try:
            from ..const import DOMAIN
            for e in self.hass.config_entries.async_entries(DOMAIN):
                o = {**dict(e.data or {}), **dict(getattr(e, "options", None) or {})}
                if o.get("transport") == "serial" and o.get("host"):
                    out.append((str(o["host"]), str(getattr(e, "title", "") or "falownik")))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS BMS: porty falowników: %r", err)
        return out

    async def _try(self, cfg: dict[str, Any], tries: int = 2) -> tuple[dict[str, Any], dict[str, str]]:
        src = SOURCES[cfg["src"]](self, cfg)
        t0 = time.monotonic()
        try:
            for n in range(tries):
                try:
                    async with asyncio.timeout(src.timeout):
                        return await src.read(), src.info
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001
                    if n + 1 >= tries or time.monotonic() - t0 > 30:
                        raise
                    await src.close()
        finally:
            await src.close()
        raise SourceError("brak odczytu")

    async def _detect(self, cfg: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
        """Kabel bez podanego rodzaju BMS: próbuje kolejno sterowniki, prędkości i numery (samymi zapytaniami o odczyt)."""
        base = {**cfg, "src": "cable"}
        plan = []
        bauds = [None] if base.get("via") == "tcp" else [115200, 9600, 19200]
        for baud in bauds:
            for d in cable.DRIVERS.values():
                if baud is None or baud in d.bauds:
                    plan += [(n, baud, d, a) for n, a in enumerate(d.addrs)]
        plan.sort(key=lambda x: (min(x[0], 1), bauds.index(x[1])))           # najpierw pierwszy numer każdego rodzaju, potem dalsze
        lk: link.Link | None = None
        last_baud: Any = object()
        end = time.monotonic() + 75                             # chmura czeka na odpowiedź najwyżej 85 s
        try:
            for _, baud, d, addr in plan:
                if time.monotonic() > end:
                    break
                if baud != last_baud:
                    if lk is not None:
                        await self.links.release(lk)
                    lk, last_baud = self.links.acquire({**base, "baud": baud}), baud
                drv = d(_Quick(lk), addr)
                try:
                    s = await drv.read()
                except (link.NoReply, cable.WrongData):
                    continue
                return {**cfg, "proto": d.key, "baud": baud, "addr": addr}, s, {"maker": d.name.split(" — ")[0]}
        finally:
            if lk is not None:
                await self.links.release(lk)
        raise SourceError("Żaden znany BMS nie odpowiedział na tym kablu. Zamień przewody A i B, sprawdź gniazdo i czy BMS jest obudzony.")

    async def probe(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Próbny odczyt przed dodaniem. Zwraca wartości i jednorazowy token do `add`."""
        if self._probing:
            raise ValueError("Trwa już sprawdzanie innej baterii — poczekaj chwilę.")
        self._probing = True
        try:
            auto = raw.get("src") == "cable" and raw.get("proto") in (None, "", "auto")
            cfg = clean_cfg({**raw, "proto": "jbd"} if auto else raw)
            if not auto:
                self._conflict(cfg)
            elif any(b.cfg["src"] == "cable" and link.Links.key(b.cfg) == link.Links.key(cfg) for b in self.bats.values()):
                raise ValueError("Na tym kablu pracuje już bateria. Wybierz ten sam rodzaj BMS i podaj numer następnej.")
            else:
                self._conflict({**cfg, "proto": "jk_pb", "addr": 0})
            if cfg["src"] == "mqtt":
                await self.mq.ensure()
            try:
                if auto:
                    cfg, s, info = await self._detect(cfg)
                    cfg = clean_cfg(cfg)
                else:
                    s, info = await self._try(cfg)
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001
                return {"ok": False, "why": explain(err, cfg["src"])}
            now = time.monotonic()
            self._tokens = {k: v for k, v in self._tokens.items() if now - v[0] < TOKEN_S}
            token = secrets.token_hex(8)
            self._tokens[token] = (now, cfg, s)
            return {"ok": True, "token": token, "s": s, "info": info, "cfg": self._public_cfg(cfg), "cap_kwh": sample.capacity_kwh(s)}
        finally:
            self._probing = False

    async def add(self, raw: dict[str, Any]) -> dict[str, Any]:
        async with self._ops:
            hit = self._tokens.get(str(raw.get("token") or ""))
            if hit is None or time.monotonic() - hit[0] > TOKEN_S:
                raise ValueError("Sprawdzenie wygasło — sprawdź baterię jeszcze raz.")
            if len(self.bats) >= MAX_BATS:
                raise ValueError(f"Można dodać najwyżej {MAX_BATS} baterii.")
            cfg = clean_cfg({**hit[1], **{k: raw[k] for k in ("name", "kwh", "total", "release", "invert") if k in raw}})
            self._conflict(cfg)
            self._tokens.pop(str(raw["token"]), None)
            while (bid := secrets.token_hex(3)) in self.bats:
                pass
            b = self.bats[bid] = Battery(self, bid, cfg)
            await self._save_now()
            if cfg["src"] == "mqtt":
                await self._mq_on()
            b.start()
            self._share_loop()
            self._sync_entities()
            self.rt.log.add("system", f"Dodano baterię BMS „{cfg['name']}” (tylko odczyt)", "ok")
            return {"ok": True, "id": bid}

    def _get(self, bid: Any) -> Battery:
        b = self.bats.get(str(bid or ""))
        if b is None:
            raise ValueError("Nie ma takiej baterii")
        return b

    async def edit(self, raw: dict[str, Any]) -> dict[str, Any]:
        async with self._ops:
            b = self._get(raw.get("id"))
            keep = {k: raw[k] for k in ("name", "kwh", "total", "on", "release", "invert", "addr", "baud", "port", "host", "pin", "cloud") if k in raw}
            cfg = clean_cfg({**b.cfg, **keep})
            self._conflict(cfg, skip=b.id)
            restart = any(cfg.get(k) != b.cfg.get(k) for k in cfg if k not in ("name", "kwh", "total"))
            if restart:
                await b.stop()
                b.src, b.fails, b.err = None, 0, ""
                if not cfg["on"]:
                    b.at = 0.0
            b.cfg = cfg
            await self._save_now()
            b.start()
            self._share_loop()
            self._sync_entities()
            return {"ok": True}

    async def remove(self, bid: Any) -> dict[str, Any]:
        async with self._ops:
            b = self._get(bid)
            await b.stop()
            del self.bats[b.id]
            for d in (self.stats, self.hist, self._acc):
                d.pop(b.id, None)
            await self._save_now()
            await self.hist_store.async_save_now(self.hist)
            self._sync_entities(gone=b.id)
            self.rt.log.add("system", f"Usunięto baterię BMS „{b.cfg['name']}” razem ze statystykami", "ok")
            return {"ok": True}

    def pause(self, bid: Any, minutes: Any) -> dict[str, Any]:
        b = self._get(bid)
        m = _f(minutes, 0, 120)
        if m is None:
            raise ValueError("Przerwa może trwać do 120 minut")
        b.pause(m)
        return {"ok": True}

    async def set_opts(self, raw: dict[str, Any]) -> dict[str, Any]:
        async with self._ops:
            self.opts = self._clean_opts({**self.opts, **{k: raw[k] for k in DEF_OPTS if k in raw}})
            await self._save_now()
            if self.opts["share"]:
                if why := self.mq.reason():
                    self.opts["share"] = False
                    await self._save_now()
                    raise ValueError(why)
                await self._mq_on()
            self._share_loop()
            return {"ok": True, "opts": self.opts}

    async def op(self, data: dict[str, Any]) -> dict[str, Any]:
        """Usługa bms_komp_dec.batteries."""
        op = str(data.get("op") or "live")
        if op == "live":
            return self.live()
        if op == "history":
            return self.history(str(data["id"]) if data.get("id") else None)
        if op == "scan":
            return await self.scan(str(data.get("src") or ""))
        if op == "probe":
            return await self.probe(data)
        if op == "add":
            return await self.add(data)
        if op == "edit":
            return await self.edit(data)
        if op == "remove":
            return await self.remove(data.get("id"))
        if op == "pause":
            return self.pause(data.get("id"), data.get("minutes"))
        if op == "options":
            return await self.set_opts(data)
        raise ValueError("Nieznane polecenie")

    # -------------------------------------------------------------- encje
    def attach(self, platform: str, build, add) -> None:
        """Platforma encji podaje, jak zbudować encje jednej baterii i jak je dodać; nowe baterie dostają je od razu."""
        self._platforms[platform] = (build, add, set())
        self._sync_entities()

    def _sync_entities(self, gone: str | None = None) -> None:
        for build, add, done in self._platforms.values():
            new = [bid for bid in ([*self.bats, "sum"] if self.bats else []) if bid not in done]
            if gone:
                done.discard(gone)
            if not self.bats:
                done.discard("sum")
            if new:
                done.update(new)
                add([e for bid in new for e in build(self, bid)])
        if gone:
            self._drop_device(gone)
            if not self.bats:
                self._drop_device("sum")
        self._rename()

    def _drop_device(self, bid: str) -> None:
        try:
            from homeassistant.helpers import device_registry as dr, entity_registry as er
            from ..const import DOMAIN
            reg = er.async_get(self.hass)
            for e in list(reg.entities.values()):
                if e.platform == DOMAIN and str(e.unique_id).startswith(f"bms_komp_dec_v7_bat_{bid}_"):
                    reg.async_remove(e.entity_id)
            devs = dr.async_get(self.hass)
            dev = devs.async_get_device(identifiers={(DOMAIN, f"bat_{bid}")}) if hasattr(devs, "async_get_device") else None
            if dev is not None:
                devs.async_remove_device(dev.id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS BMS: usuwanie encji: %r", err)

    def _rename(self) -> None:
        try:
            from homeassistant.helpers import device_registry as dr
            from ..const import DOMAIN
            devs = dr.async_get(self.hass)
            if not hasattr(devs, "async_get_device"):
                return
            for b in self.bats.values():
                dev = devs.async_get_device(identifiers={(DOMAIN, f"bat_{b.id}")})
                if dev is not None and dev.name != f"BMS {b.cfg['name']}":
                    devs.async_update_device(dev.id, name=f"BMS {b.cfg['name']}")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS BMS: nazwa urządzenia: %r", err)

    # -------------------------------------------------------------- alarmy (co 30 s)
    async def tick(self, now: datetime) -> None:
        if not self.bats:
            return
        if (self.opts["share"] or any(b.cfg["src"] == "mqtt" for b in self.bats.values())) and self.mq.available:
            await self._mq_on()
        n = self.rt.monitor.notifier
        cfg = n.cfg()
        from .. import notify_cfg as nc
        mono = time.monotonic()
        for b in list(self.bats.values()):
            if not b.cfg["on"] or b.state == "paused":
                continue
            name = b.cfg["name"]
            if not b.ok:
                since = self._held(f"lost_{b.id}", True, mono)
                if b.at and since >= 600:
                    await n.send("bms_lost", f"Bateria „{name}”: brak połączenia", b.err or "Od 10 minut nie ma odczytu z BMS.", key=f"bms_lost_{b.id}")
                for k in ("delta", "hot", "cold"):
                    self._held(f"{k}_{b.id}", False, mono)
                continue
            self._held(f"lost_{b.id}", False, mono)
            s = b.s
            bad = [p for p in s["problems"] if p["level"] in ("protect", "fault")] or [p for p in s["problems"] if p["level"] == "warn"]
            if self._held(f"alarm_{b.id}", bool(bad), mono) >= (0 if any(p["level"] != "warn" for p in bad) else 60) and bad:
                key = "_".join(sorted({p["k"] for p in bad}))
                await n.send("bms_alarm", f"Bateria „{name}”: {bad[0]['text']}", "BMS zgłasza: " + ", ".join(dict.fromkeys(p["text"] for p in bad)) + ".",
                             key=f"bms_alarm_{b.id}_{key}", level="error" if any(p["level"] != "warn" for p in bad) else "warn")
            lim = nc.threshold(cfg, "bms_delta")
            if self._held(f"delta_{b.id}", s.get("delta_mv") is not None and s["delta_mv"] >= lim, mono) >= 300:
                await n.send("bms_delta", f"Bateria „{name}”: duża różnica napięć ogniw",
                             f"Różnica {s['delta_mv']} mV: ogniwo {s['cell_min_no']} ma {_v(s['cell_min'])}, ogniwo {s['cell_max_no']} ma {_v(s['cell_max'])}.", key=f"bms_delta_{b.id}")
            hot, cold = nc.threshold(cfg, "bms_temp_high"), nc.threshold(cfg, "bms_temp_low")
            if self._held(f"hot_{b.id}", s.get("temp_max") is not None and s["temp_max"] >= hot, mono) >= 60:
                await n.send("bms_temp_high", f"Bateria „{name}” jest gorąca", f"Czujnik w baterii pokazuje {_t(s['temp_max'])}.", key=f"bms_hot_{b.id}", level="error")
            if self._held(f"cold_{b.id}", s.get("temp_min") is not None and s["temp_min"] <= cold, mono) >= 300:
                await n.send("bms_temp_low", f"Bateria „{name}” jest zimna", f"Czujnik w baterii pokazuje {_t(s['temp_min'])}. Ładowanie LiFePO4 poniżej 0 °C ją niszczy.", key=f"bms_cold_{b.id}")

    def _held(self, key: str, on: bool, mono: float) -> float:
        """Od ilu sekund warunek trwa (0 = właśnie się zaczął albo nie trwa)."""
        if not on:
            self._warn.pop(key, None)
            return -1.0
        return mono - self._warn.setdefault(key, mono)


class _Quick:
    """Łącze z krótkim czekaniem do wykrywania rodzaju BMS."""

    def __init__(self, lk: link.Link) -> None:
        self._lk = lk

    async def xfer(self, req, done, **kw):
        return await self._lk.xfer(req, done, reply_s=0.35, size=kw.get("size", 64), attempts=1)


def _v(x: float) -> str:
    return f"{x:.3f} V".replace(".", ",")


def _t(x: float) -> str:
    return f"{x:.1f} °C".replace(".", ",")
