"""Mapa cieni i radar chmur. Oba są podglądem: na plan wpływają dopiero po włączeniu przełącznika przez użytkownika.

MAPA CIENI. Dla każdej godziny z pogodnych dni porównujemy produkcję z prognozą, odniesioną do najlepszych godzin tego samego dnia, i
zapisujemy pod pozycją słońca (azymut × wysokość). Cień drzewa czy komina wraca przy tej samej pozycji słońca, a nie o tej samej
godzinie zegarowej, więc mapa działa też po zmianie pory roku.

RADAR CHMUR. Chmury widziane przez satelitę (Open-Meteo, dane DWD/EUMETSAT co 10 min, opóźnienie ok. 20 min) przesuwamy z wiatrem z wysokości
ok. 3 km: to, co jest teraz 40 km pod wiatr, przy 11 m/s będzie nad domem za godzinę. Prognoza na 2 h powstaje z bieżącej mocy paneli.

Funkcje liczące są czyste (bez Home Assistanta); sieć i zapis są w klasie na końcu pliku."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

from homeassistant.util import dt as dt_util

from .helpers import ThrottledStore

_LOGGER = logging.getLogger(__name__)

# ------------------------------------------------------------------ słońce


def sun_position(t: datetime, lat: float, lon: float) -> tuple[float, float]:
    """(wysokość, azymut) słońca w stopniach; azymut od północy przez wschód. Dokładność ok. 0,3°."""
    t = t.astimezone(timezone.utc)
    n = (t - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400.0
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians((280.460 + 0.9856474 * n + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360)
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    gmst = (18.697374558 + 24.06570982441908 * n) % 24
    ha = math.radians(gmst * 15 + lon) - ra
    la = math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(ha))
    return math.degrees(el), math.degrees(az) % 360


def clear_sky(el: float) -> float:
    """Promieniowanie na płaską powierzchnię przy czystym niebie (Haurwitz), W/m²."""
    c = math.sin(math.radians(el))
    return 1098.0 * c * math.exp(-0.057 / c) if c > 0.01 else 0.0


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


# ------------------------------------------------------------------ mapa cieni
AZ_STEP, EL_STEP = 10, 5
MIN_EL = 3.0
BIN_KEEP = 24                 # tyle ostatnich próbek na pole mapy
MIN_SAMPLES = 4               # od tylu próbek pole jest wiarygodne
MIN_CLEAR_HOURS = 4           # pogodny dzień: tyle godzin zgodnych z prognozą
SHADE_LIMIT = 0.88            # poniżej tej części normalnej produkcji mówimy o cieniu


def bin_key(el: float, az: float) -> str:
    return f"{int(az // AZ_STEP) * AZ_STEP}:{int(el // EL_STEP) * EL_STEP}"


def day_samples(d: date, fc: list, act: list, skip: set[int], lat: float, lon: float, tz) -> list[tuple[str, float]]:
    """Próbki z jednej doby: [(pole mapy, część normalnej produkcji)]. Dzień pochmurny lub niepewny → pusta lista.

    `fc`/`act` = 24 godziny (kWh); `skip` = godziny, w których falownik ograniczał produkcję (bateria pełna)."""
    pts = []
    for h in range(24):
        f, a = (fc[h] if h < len(fc) else None), (act[h] if h < len(act) else None)
        if h in skip or not isinstance(f, (int, float)) or not isinstance(a, (int, float)) or f < 0.1 or a < 0:
            continue
        el, az = sun_position(datetime(d.year, d.month, d.day, h, 30, tzinfo=tz), lat, lon)
        if el >= MIN_EL:
            pts.append((h, f, a / f, el, az))
    if len(pts) < MIN_CLEAR_HOURS:
        return []
    peak = max(p[1] for p in pts)
    strong = sorted((p[2] for p in pts if p[1] >= 0.25 * peak), reverse=True)
    top = strong[:max(3, len(strong) // 2)]
    ref = _median(top)
    # pogodny dzień: najlepsze godziny są zgodne między sobą, a prognoza nie była zupełnie chybiona
    if len(top) < 3 or not 0.5 <= ref <= 1.6 or (top[0] - top[-1]) / ref > 0.35:
        return []
    # czyste niebo wg prognozy: gdy prognozowane godziny skaczą, to chmury, a nie cień
    fs = [p[1] for p in pts]
    turns = sum(1 for i in range(1, len(fs) - 1) if fs[i] < fs[i - 1] * 0.9 and fs[i] < fs[i + 1] * 0.9)
    if turns:
        return []
    return [(bin_key(el, az), round(min(1.15, r / ref), 3)) for _h, _f, r, el, az in pts]


def learn(bins: dict[str, list], samples: list[tuple[str, float]]) -> int:
    for k, r in samples:
        lst = bins.setdefault(k, [])
        lst.append(r)
        del lst[:-BIN_KEEP]
    return len(samples)


def factor(bins: dict[str, list], el: float, az: float) -> float | None:
    """Ile produkcji zostaje przy tej pozycji słońca (1 = brak cienia); None = mapa jeszcze nie wie."""
    lst = bins.get(bin_key(el, az))
    if not isinstance(lst, list) or len(lst) < MIN_SAMPLES:
        return None
    m = _median([float(x) for x in lst])
    # niezgodne próbki (raz cień, raz pełne słońce) to raczej chmury: zaufanie maleje
    spread = _median([abs(float(x) - m) for x in lst])
    if spread > 0.2:
        return None
    return max(0.05, min(1.0, m))


def day_factors(bins: dict[str, list], d: date, lat: float, lon: float, tz) -> list[float | None]:
    out: list[float | None] = []
    for h in range(24):
        el, az = sun_position(datetime(d.year, d.month, d.day, h, 30, tzinfo=tz), lat, lon)
        out.append(factor(bins, el, az) if el >= MIN_EL else None)
    return out


def reshape(raw: list, shape: list[float]) -> list[float]:
    """Prognoza po rozłożeniu wg `shape` (24 mnożniki) z zachowaną sumą dnia: cień jest już w ogólnym współczynniku korekty."""
    vals = [float(v) if isinstance(v, (int, float)) else 0.0 for v in (list(raw or []) + [0.0] * 24)[:24]]
    tot, w = sum(vals), sum(v * s for v, s in zip(vals, shape))
    if tot <= 0 or w <= 0:
        return vals
    return [v * s * tot / w for v, s in zip(vals, shape)]


def day_error(fc: list[float], act: list, skip: set[int]) -> float | None:
    """Średni błąd godzinowy (kWh) rozkładu produkcji w ciągu dnia, po zrównaniu sum (oceniamy kształt, nie pogodę)."""
    hrs = [h for h in range(24) if h not in skip and isinstance(act[h], (int, float)) and (fc[h] > 0.05 or act[h] > 0.05)]
    sf, sa = sum(fc[h] for h in hrs), sum(act[h] for h in hrs)
    if len(hrs) < MIN_CLEAR_HOURS or sf <= 0 or sa < 1.0:
        return None
    return sum(abs(fc[h] * sa / sf - act[h]) for h in hrs) / len(hrs)


# ------------------------------------------------------------------ radar chmur
STEP_MIN = 15
LEADS = tuple(range(0, 135, STEP_MIN))          # 0…120 min
POINTS = 11                                      # punkty pod wiatr: 0…150 min lotu chmury (2 h + opóźnienie danych)
MAX_AGE_MIN = 60
MIN_EL_RADAR = 8.0                               # niżej satelita nie daje wiarygodnego promieniowania
EARTH = 6371.0


def upwind(lat: float, lon: float, wind_from: float, km: float) -> tuple[float, float]:
    """Punkt `km` od domu w stronę, z której wieje wiatr."""
    b, d, la = math.radians(wind_from), km / EARTH, math.radians(lat)
    la2 = math.asin(math.sin(la) * math.cos(d) + math.cos(la) * math.sin(d) * math.cos(b))
    lo2 = math.radians(lon) + math.atan2(math.sin(b) * math.sin(d) * math.cos(la), math.cos(d) - math.sin(la) * math.sin(la2))
    return math.degrees(la2), math.degrees(lo2)


def track(lat: float, lon: float, wind_ms: float, wind_from: float) -> list[tuple[float, float]]:
    return [upwind(lat, lon, wind_from, wind_ms * i * STEP_MIN * 60 / 1000.0) for i in range(POINTS)]


def clearness(loc: dict, lat: float, lon: float, now_ts: float) -> tuple[float, float] | None:
    """(czas pomiaru, przejrzystość nieba 0…1) z ostatniego odczytu satelity dla punktu; None = brak świeżych danych."""
    h = loc.get("hourly") if isinstance(loc, dict) else None
    if not isinstance(h, dict):
        return None
    times, ghi, cs = h.get("time") or [], h.get("shortwave_radiation") or [], h.get("shortwave_radiation_clear_sky") or []
    for i in range(min(len(times), len(ghi)) - 1, -1, -1):
        t, g = times[i], ghi[i]
        if not isinstance(t, (int, float)) or not isinstance(g, (int, float)) or t > now_ts + 60:
            continue
        if now_ts - t > MAX_AGE_MIN * 60:
            return None
        el, _az = sun_position(datetime.fromtimestamp(t, timezone.utc), lat, lon)
        c = cs[i] if i < len(cs) and isinstance(cs[i], (int, float)) and cs[i] > 20 else clear_sky(el)
        if el < MIN_EL_RADAR - 3 or c <= 20:
            return None
        return float(t), max(0.02, min(1.1, g / c))
    return None


def _plane(el: float, az: float, kt: float, tilt: float, plane_az: float) -> float:
    """Względne promieniowanie na panel: część rozproszona rośnie z zachmurzeniem, reszta wg kąta padania."""
    ghi = clear_sky(el) * kt
    diff = max(0.15, min(1.0, 1.25 - 1.1 * kt))
    ti, e = math.radians(tilt), math.radians(el)
    inc = math.sin(e) * math.cos(ti) + math.cos(e) * math.sin(ti) * math.cos(math.radians(az - plane_az))
    beam = min(4.0, max(0.0, inc) / max(0.05, math.sin(e)))
    return ghi * ((1 - diff) * beam + diff * (1 + math.cos(ti)) / 2.0)


def nowcast(now: datetime, lat: float, lon: float, sky: list[float | None], measured_at: float, pv_w: float,
            tilt: float = 35.0, plane_az: float = 180.0) -> list[dict[str, Any]]:
    """Prognoza co 15 min na 2 h: [{t, w, sky}]. `sky[i]` = przejrzystość w punkcie i·15 min pod wiatr w chwili `measured_at`."""
    ts = now.timestamp()

    def kt(at: float) -> float | None:
        x = (at - measured_at) / (STEP_MIN * 60)
        i = int(math.floor(x))
        a, b = (sky[j] if 0 <= j < len(sky) else None for j in (i, i + 1))
        if a is None or b is None:
            return a if a is not None else b
        return a + (b - a) * (x - i)

    def light(at: float) -> tuple[float, float] | None:
        k = kt(at)
        el, az = sun_position(datetime.fromtimestamp(at, timezone.utc), lat, lon)
        if k is None:
            return None
        return (_plane(el, az, k, tilt, plane_az) if el > 0.5 else 0.0), k

    base = light(ts)
    if not base or base[0] <= 5:
        return []
    eff = max(0.0, pv_w) / base[0]
    out = []
    for m in LEADS:
        v = light(ts + m * 60)
        if v is None:
            break
        out.append({"t": round(ts + m * 60), "w": round(eff * v[0]), "sky": round(min(1.0, v[1]), 2)})
    return out


def _kw(w: float) -> str:
    return f"{w / 1000:.1f} kW".replace(".", ",")


def describe(points: list[dict]) -> str:
    """Jedno zdanie: co się stanie w ciągu 2 godzin."""
    if len(points) < 3:
        return "Za mało danych, żeby coś powiedzieć."
    first, now = points[0], max(50.0, points[0]["w"])
    for p in points[1:]:
        mins = round((p["t"] - first["t"]) / 60)
        if p["w"] < now * 0.6 and p["sky"] < first["sky"] - 0.15:
            return f"Za ok. {mins} min nadciągną chmury, produkcja spadnie do ok. {_kw(p['w'])}."
        if p["w"] > now * 1.4 and p["sky"] > first["sky"] + 0.15:
            return f"Za ok. {mins} min się przejaśni, produkcja wzrośnie do ok. {_kw(p['w'])}."
    s = first["sky"]
    return "Przez 2 godziny bez większych zmian: " + ("pogodnie." if s > 0.75 else "częściowe zachmurzenie." if s > 0.4 else "pochmurno.")


# ------------------------------------------------------------------ Home Assistant: zapis, sieć, podgląd
STORAGE_KEY = "bms_komp_dec_solar"
SAT_URL = "https://satellite-api.open-meteo.com/v1/archive"
WIND_URL = "https://api.open-meteo.com/v1/forecast"
SAT_MODEL = "dwd_sis_europe_africa_v4"
RADAR_EVERY_S, WIND_EVERY_S, FAIL_WAIT_S = 600, 3600, 1800
CHECK_LEADS = (30, 60, 120)
DEFAULT_CFG = {"radar": False, "shade_plan": False, "radar_plan": False, "tilt": 35, "azimuth": 180}


def clean_cfg(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_CFG)
    for k in ("radar", "shade_plan", "radar_plan"):
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    for k, lo, hi in (("tilt", 0, 90), ("azimuth", 0, 359)):
        v = raw.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi:
            out[k] = int(v)
    return out


class SolarSense:
    def __init__(self, rt, fetch=None) -> None:
        self.rt = rt
        self._store = ThrottledStore(rt.hass, 1, STORAGE_KEY, delay=300)
        self.bins: dict[str, list] = {}
        self.learned: list[str] = []
        self.evals: list[dict] = []
        self.checks: list[dict] = []           # sprawdzone prognozy radaru: {lead, act, radar, fc}
        self.cfg = dict(DEFAULT_CFG)
        self._fetch = fetch or self._get_json
        self._power: list[tuple[float, float]] = []
        self._due: list[dict] = []
        self._wind: tuple[float, float, float] | None = None       # (ts, m/s, skąd wieje)
        self._next = 0.0
        self.radar: dict[str, Any] = {}

    async def async_load(self) -> None:
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS mapa cieni: błąd wczytywania: %s", err)
            return
        if not isinstance(raw, dict):
            return
        self.bins = {str(k): [float(x) for x in v if isinstance(x, (int, float)) and math.isfinite(x)][-BIN_KEEP:]
                     for k, v in (raw.get("bins") or {}).items() if isinstance(v, list)} if isinstance(raw.get("bins"), dict) else {}
        self.learned = [str(x) for x in raw.get("learned") or []][-120:] if isinstance(raw.get("learned"), list) else []
        self.evals = [e for e in raw.get("evals") or [] if isinstance(e, dict)][-30:] if isinstance(raw.get("evals"), list) else []
        self.checks = [e for e in raw.get("checks") or [] if isinstance(e, dict)][-300:] if isinstance(raw.get("checks"), list) else []
        self.cfg = clean_cfg(raw.get("cfg"))

    def payload(self) -> dict[str, Any]:
        return {"bins": self.bins, "learned": self.learned[-120:], "evals": self.evals[-30:], "checks": self.checks[-300:], "cfg": self.cfg}

    def save(self) -> None:
        self._store.request_save(self.payload)

    def _place(self) -> tuple[float, float] | None:
        c = getattr(self.rt.hass, "config", None)
        try:
            lat, lon = float(c.latitude), float(c.longitude)
        except (AttributeError, TypeError, ValueError):
            return None
        return (lat, lon) if (lat, lon) != (0.0, 0.0) else None

    def set_cfg(self, raw: dict[str, Any]) -> None:
        self.cfg = clean_cfg({**self.cfg, **{k: v for k, v in raw.items() if k in DEFAULT_CFG}})
        self._next = 0.0
        if not self.cfg["radar"]:
            self.radar = {}
            self._due = []
        self.save()

    def reset_map(self) -> None:
        self.bins, self.evals = {}, []
        self.learned = sorted(self.rt.insights.fc)       # dotychczasowe dni nie wracają: nauka od zera
        self.save()

    # ---------------------------------------------------------------- co 30 s
    async def tick(self, now: datetime) -> None:
        place = self._place()
        if place is None:
            return
        self._learn(now, *place)
        ts = now.timestamp()
        pv = (self.rt.coordinator.data or {}).get("pv_power")      # w W, po ujednoliceniu jednostek
        if isinstance(pv, (int, float)) and 0 <= pv < 100000:
            self._power.append((ts, float(pv)))
        self._power = [p for p in self._power if ts - p[0] <= 1800]
        self._check(ts)
        if self.cfg["radar"]:
            await self._radar_tick(now, *place)

    def _learn(self, now: datetime, lat: float, lon: float) -> None:
        ins, today = self.rt.insights, dt_util.as_local(now).date().isoformat()
        todo = [d for d in sorted(ins.fc) if d < today and d not in self.learned][:3]
        for d in todo:
            self.learned = (self.learned + [d])[-120:]
            rec = ins.fc.get(d) or {}
            fc = rec.get("pv_fc_h")
            if not isinstance(fc, list) or len(fc) != 24:
                continue
            act = [None if b is None else b[1] for b in ins._buckets(d)]  # noqa: SLF001  (b[1] = PV)
            skip, day = ins._limited_hours(d), date.fromisoformat(d)  # noqa: SLF001
            samples = day_samples(day, fc, act, skip, lat, lon, dt_util.as_local(now).tzinfo)
            if not samples:
                continue
            facs = day_factors(self.bins, day, lat, lon, dt_util.as_local(now).tzinfo)
            if any(f is not None for f in facs):                       # ocena przed nauką z tego dnia, żeby mapa nie zgadywała z odpowiedzi
                base = ins.pv_shape(day)[0]
                e0 = day_error(reshape(fc, base), act, skip)
                e1 = day_error(reshape(fc, [f if f is not None else b for f, b in zip(facs, base)]), act, skip)
                if e0 is not None and e1 is not None:
                    self.evals = (self.evals + [{"d": d, "now": round(e0, 3), "map": round(e1, 3)}])[-30:]
            learn(self.bins, samples)
        if todo:
            self.save()

    # ---------------------------------------------------------------- radar
    async def _get_json(self, url: str, params: dict[str, str]) -> Any:
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        import asyncio

        async with asyncio.timeout(20):
            async with async_get_clientsession(self.rt.hass).get(url, params=params) as r:
                if r.status != 200:
                    raise ValueError(f"serwer odpowiedział kodem {r.status}")
                return await r.json(content_type=None)

    def _mean_power(self, ts: float, half: float = 300.0) -> float | None:
        xs = [w for t, w in self._power if abs(t - ts) <= half]
        return sum(xs) / len(xs) if len(xs) >= 3 else None

    async def _radar_tick(self, now: datetime, lat: float, lon: float) -> None:
        ts = now.timestamp()
        if ts < self._next:
            return
        el, _az = sun_position(now, lat, lon)
        if el < MIN_EL_RADAR:
            self.radar = {"state": "low_sun", "text": "Słońce jest za nisko. Radar wróci, gdy podniesie się wyżej."}
            self._next = ts + 300
            return
        try:
            if self._wind is None or ts - self._wind[0] > WIND_EVERY_S:
                self._wind = (ts, *await self._read_wind(now, lat, lon))
            _t, speed, frm = self._wind
            pts = track(lat, lon, speed, frm)
            day = now.astimezone(timezone.utc).date().isoformat()
            raw = await self._fetch(SAT_URL, {
                "latitude": ",".join(f"{p[0]:.3f}" for p in pts), "longitude": ",".join(f"{p[1]:.3f}" for p in pts),
                "hourly": "shortwave_radiation,shortwave_radiation_clear_sky", "models": SAT_MODEL, "temporal_resolution": "native",
                "timeformat": "unixtime", "start_date": day, "end_date": day})
            locs = raw if isinstance(raw, list) else [raw]
            sky = [clearness(loc, p[0], p[1], ts) for loc, p in zip(locs, pts)]
            seen = [s for s in sky if s]
            if not sky or sky[0] is None or len(seen) < 3:
                raise ValueError("satelita nie ma świeżych danych dla tego miejsca")
            self._next = ts + RADAR_EVERY_S
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS radar chmur: %s", err)
            self._next = ts + FAIL_WAIT_S
            self.radar = {"state": "error", "text": f"Brak danych z satelity: {err}. Spróbuję ponownie za pół godziny."}
            return
        pv, at = self._mean_power(ts), sky[0][0]
        line = [s[1] if s else None for s in sky]
        info = {"at": round(at), "wind": round(speed, 1), "from": round(frm), "track": [None if v is None else round(v, 2) for v in line],
                "step_km": round(speed * STEP_MIN * 60 / 1000.0, 1)}
        if pv is None:                       # tuż po starcie: jeszcze nie ma średniej mocy, spróbuj za chwilę
            self._next = ts + 90
        if pv is None or pv < 50:
            self.radar = {"state": "no_pv", "text": "Panele teraz nie produkują, więc nie ma czego prognozować.", **info}
            return
        if (self.rt.soc() or 0) >= 97 and (self.rt.grid_power() or 0) > -100:
            self.radar = {"state": "limited", "text": "Bateria pełna, falownik może ograniczać panele. Prognoza mocy byłaby zaniżona.", **info}
            return
        points = nowcast(now, lat, lon, line, at, pv, self.cfg["tilt"], self.cfg["azimuth"])
        if len(points) < 3:
            self.radar = {"state": "no_pv", "text": "Za mało danych, żeby coś powiedzieć.", **info}
            return
        self.radar = {"state": "ok", "points": points, "text": describe(points), **info}
        fc = self._hour_forecast()
        for lead in CHECK_LEADS:
            p = next((x for x in points if abs(x["t"] - (ts + lead * 60)) < 60), None)
            if p:
                self._due.append({"t": p["t"], "lead": lead, "radar": p["w"], "fc": fc.get(dt_util.as_local(datetime.fromtimestamp(p["t"], timezone.utc)).hour)})
        self._due = self._due[-60:]

    async def _read_wind(self, now: datetime, lat: float, lon: float) -> tuple[float, float]:
        d = await self._fetch(WIND_URL, {"latitude": f"{lat:.3f}", "longitude": f"{lon:.3f}", "hourly": "wind_speed_700hPa,wind_direction_700hPa",
                                         "wind_speed_unit": "ms", "timeformat": "unixtime", "forecast_days": "2"})
        h = d.get("hourly") if isinstance(d, dict) else None
        rows = list(zip(h.get("time") or [], h.get("wind_speed_700hPa") or [], h.get("wind_direction_700hPa") or [])) if isinstance(h, dict) else []
        rows = [r for r in rows if all(isinstance(x, (int, float)) for x in r)]
        if not rows:
            raise ValueError("brak danych o wietrze")
        _t, v, frm = min(rows, key=lambda r: abs(r[0] - now.timestamp()))
        return max(0.0, min(60.0, float(v))), float(frm) % 360

    def _hour_forecast(self) -> dict[int, float]:
        """Dotychczasowa prognoza na dziś (kWh w godzinie = średnia moc w kW × 1000), żeby porównać ją z radarem."""
        try:
            vals = self.rt.optimizer.pv_hourly_today() or []
        except Exception:  # noqa: BLE001
            return {}
        return {h: round(float(v) * 1000) for h, v in enumerate(vals) if isinstance(v, (int, float))}

    def _check(self, ts: float) -> None:
        done = [d for d in self._due if ts >= d["t"] + 300]
        if not done:
            return
        self._due = [d for d in self._due if ts < d["t"] + 300]
        for d in done:
            act = self._mean_power(d["t"])
            if act is not None:
                self.checks.append({"t": d["t"], "lead": d["lead"], "act": round(act), "radar": d["radar"], "fc": d["fc"]})
        self.checks = self.checks[-300:]
        self.save()

    # ---------------------------------------------------------------- wpływ na plan (domyślnie wyłączony)
    def plan_shape(self, day: date) -> list[float | None] | None:
        place = self._place()
        if not self.cfg["shade_plan"] or place is None:
            return None
        f = day_factors(self.bins, day, *place, dt_util.now().tzinfo)
        return f if any(x is not None for x in f) else None

    def plan_hours(self) -> dict[int, float]:
        """Godziny dzisiejsze w całości objęte świeżą prognozą radaru: {godzina: kWh}."""
        r, now = self.radar, dt_util.now()
        if not self.cfg["radar_plan"] or not self.cfg["radar"] or r.get("state") != "ok" or now.timestamp() - r["points"][0]["t"] > 1800:
            return {}
        out: dict[int, list[float]] = {}
        for p in r["points"]:
            t = dt_util.as_local(datetime.fromtimestamp(p["t"], timezone.utc))
            if t.date() == dt_util.as_local(now).date():
                out.setdefault(t.hour, []).append(p["w"] / 1000.0)
        return {h: round(sum(v) / len(v), 3) for h, v in out.items() if len(v) >= 4}

    # ---------------------------------------------------------------- podgląd dla karty
    def view(self) -> dict[str, Any]:
        place, now = self._place(), dt_util.now()
        out: dict[str, Any] = {"cfg": self.cfg, "place": place is not None, "radar": self.radar if self.cfg["radar"] else {"state": "off"}}
        cells = []
        for k, v in self.bins.items():
            try:
                az, el = (int(x) for x in k.split(":"))
            except ValueError:
                continue
            f = factor(self.bins, el + EL_STEP / 2, az + AZ_STEP / 2)
            cells.append({"az": az, "el": el, "n": len(v), "f": None if f is None else round(f, 2)})
        shade: dict[str, Any] = {"cells": cells, "days": len(self.evals), "learned": len(self.learned), "known": sum(1 for c in cells if c["f"] is not None)}
        if self.evals:
            shade["err_now"] = round(sum(e["now"] for e in self.evals) / len(self.evals), 3)
            shade["err_map"] = round(sum(e["map"] for e in self.evals) / len(self.evals), 3)
        if place:
            day = dt_util.as_local(now).date()
            facs = day_factors(self.bins, day, *place, now.tzinfo)
            shade["today"] = [None if f is None else round(f, 2) for f in facs]
            shade["path"] = [[round(x, 1) for x in reversed(sun_position(datetime(day.year, day.month, day.day, h, 30, tzinfo=now.tzinfo), *place))] for h in range(24)]
            hrs = [h for h, f in enumerate(facs) if f is not None and f < SHADE_LIMIT]
            shade["hours"] = hrs
        out["shade"] = shade
        acc = []
        for lead in CHECK_LEADS:
            xs = [c for c in self.checks if c.get("lead") == lead and isinstance(c.get("fc"), (int, float))]
            if len(xs) >= 5:
                acc.append({"lead": lead, "n": len(xs), "radar": round(sum(abs(c["radar"] - c["act"]) for c in xs) / len(xs)),
                            "fc": round(sum(abs(c["fc"] - c["act"]) for c in xs) / len(xs))})
        out["radar_acc"] = acc
        return out
