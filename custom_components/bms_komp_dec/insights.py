"""Godzinowy dziennik energii, oszczędności (3 warianty) i trafność prognoz.

Co ~10 s (razem z księgą PLN) całkujemy moce z koordynatora do koszyków godzinowych: zużycie domu, PV, import,
eksport, ładowanie i rozładowanie baterii oraz średnie ceny zakupu i sprzedaży. Z tego liczymy dla każdego dnia
koszt energii w trzech wariantach:
  • „rzeczywistość” — import × cena zakupu − eksport × cena sprzedaży (to, co faktycznie przepłynęło przez licznik),
  • „bez baterii” — dom bierze z sieci to, czego nie pokryje PV, a nadwyżkę PV oddaje,
  • „bateria bez planera” — prosta autokonsumpcja: bateria ładuje się tylko z nadwyżki PV i oddaje do domu
    (bez ładowania z sieci i bez sprzedaży), z tymi samymi limitami mocy, sprawnością i progiem rozładowania.
Wyniki są liczone od dnia instalacji tej wersji (wstecz nie ma danych godzinowych).

Trafność prognoz: rano zapisujemy prognozę PV na dziś (surową, bez korekty) i plan SOC, a po północy dopisujemy
wykonanie. Zużycie bierzemy z historii modelu zużycia (prognoza wydana dzień wcześniej i rzeczywiste kWh).
Z ostatnich 14 dni liczymy współczynnik korekty prognozy PV (0,7–1,2), którego używa planer.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import store_guard as SG
from .helpers import ThrottledStore

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_insights"
STORAGE_VERSION = 1
KEEP_HOURS_DAYS = 62          # koszyki godzinowe
KEEP_DAYS = 400               # wyniki dzienne (oszczędności)
KEEP_FC_DAYS = 90             # prognoza vs wykonanie
MAX_GAP_S = 120.0             # dłuższa przerwa w odczytach (restart) nie jest całkowana
MAX_POWER_W = 100000.0
MIN_HOURS_COMPLETE = 20       # dzień z co najmniej tyloma godzinami danych liczy się do sum
SNAPSHOT_HOUR = 6             # od tej godziny zapisujemy poranną prognozę PV i plan SOC

PV_CORR_DAYS = 14
PV_CORR_MIN_DAYS = 5
PV_CORR_MIN_FC = 1.0          # dni z prognozą < 1 kWh nie liczą się do korekty (za duży szum)
PV_CORR_LO, PV_CORR_HI = 0.7, 1.2

# model korekty prognozy PV (0.9.1): osobny współczynnik dla każdego dnia do przodu, kształt godzinowy, korekta „na żywo”
PV_HORIZONS = 7
PV_MODEL_DAYS = 30            # ile ostatnich dni uczy model
PV_MODEL_MIN_DAYS = 5
PV_MODEL_LO, PV_MODEL_HI = 0.4, 1.4      # dolny sufit 0,4 (0.9.6.13): korekta nie obcina prognozy więcej niż o 60%; wcześniej 0,12 dawał „0,1 kWh” po serii pochmurnych dni
PV_SHAPE_LO, PV_SHAPE_HI = 0.6, 1.5
PV_LIVE_LO, PV_LIVE_HI = 0.3, 1.6
SNOW_MAX_TEMP_C = 1.0      # śnieg na panelach: średnia doby nie wyższa niż
SNOW_MAX_DAMP = 0.35       # maksymalne obcięcie prognozy rano
SNOW_END_H = 15            # do tej godziny wpływ wygasa
PV_LIMIT_SOC = 97.0           # bateria pełna i brak eksportu → PV było ucięte, „wykonanie” nie mówi nic o prognozie
PV_LIMIT_EXP_KWH = 0.1
PV_DAY_LIMITED_SHARE = 0.25   # dzień, w którym tyle prognozowanej energii przypada na godziny z ucięciem, nie uczy modelu
PV_TUNE_WINDOWS = (7, 14, 30)    # samostrojenie (0.9.3): z ilu ostatnich dni uczyć współczynnik
PV_TUNE_MODES = ("median", "ewma")
PV_TUNE_MIN_EVAL = 8
PV_TUNE_MIN_GAIN = 0.03
PV_SPREAD_DEFAULT = (0.12, 0.18, 0.25, 0.30, 0.35, 0.40, 0.45)

# indeksy w koszyku godzinowym
LOAD, PV, IMP, EXP, BCH, BDIS, BUY_S, BUY_T, SELL_S, SELL_T, SOC = range(11)
_BUCKET_LEN = 11


def _f(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    v = sorted(xs)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def _blank_bucket() -> list:
    return [0.0] * 10 + [None]


def _hour_key(t: datetime) -> str:
    loc = dt_util.as_local(t)
    return f"{loc.date().isoformat()}T{loc.hour:02d}"


# ------------------------------------------------------------------ obliczenia (czyste funkcje, testowalne)
def hour_prices(b: list) -> tuple[float | None, float | None]:
    buy = b[BUY_S] / b[BUY_T] if b[BUY_T] > 0 else None
    sell = b[SELL_S] / b[SELL_T] if b[SELL_T] > 0 else None
    return buy, sell


def day_costs(buckets: list[list | None], *, cap_kwh: float, eff: float, floor_pct: float,
              max_chg_kw: float, max_dis_kw: float, soc0: float | None) -> dict[str, Any] | None:
    """Koszt dnia w trzech wariantach (zł). buckets: 24 koszyki (None = brak danych w tej godzinie)."""
    have = [b for b in buckets if b is not None and (b[LOAD] > 0 or b[PV] > 0 or b[IMP] > 0 or b[EXP] > 0)]
    if not have:
        return None
    buys = [p for p in (hour_prices(b)[0] for b in have) if p is not None]
    sells = [p for p in (hour_prices(b)[1] for b in have) if p is not None]
    if not buys:
        return None
    buy_avg = sum(buys) / len(buys)
    sell_avg = sum(sells) / len(sells) if sells else 0.0
    cap = max(0.1, float(cap_kwh))
    k = math.sqrt(min(1.0, max(0.5, eff)))         # sprawność cyklu rozłożona po równo na ładowanie i rozładowanie
    e_min = cap * min(100.0, max(0.0, floor_pct)) / 100.0
    e = cap * min(100.0, max(0.0, soc0 if soc0 is not None else 50.0)) / 100.0
    e = max(e_min, min(cap, e))
    out = {"actual": 0.0, "nobat": 0.0, "simple": 0.0, "nopv": 0.0, "hours": 0,
           "load_kwh": 0.0, "pv_kwh": 0.0, "import_kwh": 0.0, "export_kwh": 0.0,
           "nobat_import_kwh": 0.0, "simple_import_kwh": 0.0}
    e0, soc_end = e, None
    for b in buckets:
        if b is None:
            continue
        if b[SOC] is not None:
            soc_end = b[SOC]
        buy, sell = hour_prices(b)
        buy = buy_avg if buy is None else buy
        sell = sell_avg if sell is None else sell
        load, pv = max(0.0, b[LOAD]), max(0.0, b[PV])
        out["hours"] += 1
        out["load_kwh"] += load
        out["pv_kwh"] += pv
        out["import_kwh"] += b[IMP]
        out["export_kwh"] += b[EXP]
        # rzeczywistość
        out["actual"] += b[IMP] * buy - b[EXP] * sell
        out["nopv"] += load * buy                       # bez PV i bez baterii: całe zużycie z sieci
        # bez baterii
        net = load - pv
        imp0, exp0 = max(0.0, net), max(0.0, -net)
        out["nobat"] += imp0 * buy - exp0 * sell
        out["nobat_import_kwh"] += imp0
        # bateria bez planera (autokonsumpcja)
        if net < 0:
            c = min(-net, max_chg_kw, max(0.0, (cap - e) / k))
            e += c * k
            imp1, exp1 = 0.0, -net - c
        else:
            d = min(net, max_dis_kw, max(0.0, (e - e_min) * k))
            e -= d / k
            imp1, exp1 = net - d, 0.0
        out["simple"] += imp1 * buy - exp1 * sell
        out["simple_import_kwh"] += imp1
    # wartość zmiany energii zgromadzonej w baterii (koniec dnia wobec początku): bez niej dzień, w którym bateria została
    # doładowana z sieci (albo opróżniona), wychodził sztucznie na minus (albo na plus). Liczona po cenie zakupu, z uwzględnieniem sprawności rozładowania.
    e_act = e0 if soc_end is None else max(e_min, min(cap, cap * min(100.0, max(0.0, soc_end)) / 100.0))
    out["actual_stock"] = (e_act - e0) * k * buy_avg
    out["simple_stock"] = (e - e0) * k * buy_avg
    for key in list(out):
        if isinstance(out[key], float):
            out[key] = round(out[key], 3)
    out["complete"] = out["hours"] >= MIN_HOURS_COMPLETE
    return out


def pv_correction(fc: dict[str, dict], today: date) -> dict[str, Any]:
    """Współczynnik korekty prognozy PV z ostatnich dni: Σ wykonanie / Σ prognoza, ściągnięty do 1 przy małej
    liczbie dni, ograniczony do 0,7–1,2."""
    days = []
    for i in range(1, PV_CORR_DAYS + 1):
        rec = fc.get((today - timedelta(days=i)).isoformat()) or {}
        f_, a_ = _f(rec.get("pv_fc")), _f(rec.get("pv_act"))
        if f_ is None or a_ is None or f_ < PV_CORR_MIN_FC or a_ < 0:
            continue
        days.append((f_, a_))
    if len(days) < PV_CORR_MIN_DAYS:
        return {"factor": 1.0, "days": len(days), "ratio": None}
    ratio = sum(a for _f_, a in days) / sum(f_ for f_, _a in days)
    weight = min(1.0, len(days) / 10.0)
    factor = 1.0 + (ratio - 1.0) * weight
    factor = min(PV_CORR_HI, max(PV_CORR_LO, factor))
    return {"factor": round(factor, 3), "days": len(days), "ratio": round(ratio, 3)}


def _mape(pairs: list[tuple[float, float]], min_actual: float) -> float | None:
    vals = [abs(f_ - a) / a for f_, a in pairs if a >= min_actual]
    return round(100.0 * sum(vals) / len(vals), 1) if vals else None


def _wape(pairs: list[tuple[float, float]]) -> float | None:
    """Σ|prognoza − wykonanie| / Σ wykonanie: nie dominują go słabe zimowe dni (w przeciwieństwie do MAPE)."""
    sa = sum(a for _f_, a in pairs)
    return round(100.0 * sum(abs(f_ - a) for f_, a in pairs) / sa, 1) if sa > 0 else None


def _bias(pairs: list[tuple[float, float]]) -> float | None:
    sf = sum(f_ for f_, _a in pairs)
    sa = sum(a for _f_, a in pairs)
    return round(100.0 * (sf - sa) / sa, 1) if sa > 0 else None


class Insights:
    def __init__(self, hass) -> None:
        self.hass = hass
        self._store = ThrottledStore(hass, STORAGE_VERSION, STORAGE_KEY, delay=300)
        self.integrity = SG.Integrity(STORAGE_KEY, "historia godzinowa")
        self.hours: dict[str, list] = {}
        self.days: dict[str, dict[str, Any]] = {}
        self.fc: dict[str, dict[str, Any]] = {}
        self.counters: dict[str, dict[str, float]] = {}   # dzień → najwyższy odczyt liczników dnia (PV, zużycie)
        self._last_ts: float | None = None
        self._cur_day: str | None = None
        self._params: dict[str, Any] = {}

    # ------------------------------------------------------------ zapis
    async def async_load(self) -> None:
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS insights: błąd wczytywania: %s", err)
            return
        if raw is None:
            return
        if not isinstance(raw, dict):
            self.integrity.note(f"plik ma kształt {type(raw).__name__} zamiast słownika — pominięto", raw)
            return
        integ = self.integrity
        bad = 0
        for k, v in SG.as_dict(raw.get("hours"), integ, "dane godzinowe", raw).items():
            if isinstance(v, list) and len(v) == _BUCKET_LEN:
                b = [(_f(x) or 0.0) for x in v[:10]] + [_f(v[10])]
                self.hours[str(k)] = b
            elif not isinstance(v, list):          # lista innej długości = zapis w starym układzie, pomijany po cichu
                bad += 1
        for k, v in SG.as_dict(raw.get("days"), integ, "dni", raw).items():
            if isinstance(v, dict):
                self.days[str(k)] = SG.scrub(v)
                if SG.has_nonfinite(v):
                    bad += 1
            else:
                bad += 1
        for k, v in SG.as_dict(raw.get("fc"), integ, "prognozy", raw).items():
            if isinstance(v, dict):
                # pola-słowniki (kształt prognozy wg godzin) muszą nimi być — inaczej `"6" in by_h` rzuca wyjątek w każdym ticku
                v = {a: b for a, b in v.items() if isinstance(b, dict) or a not in ("pv_fc_by_h", "pv_adj_by_h")}
                if SG.has_nonfinite(v):
                    bad += 1
                self.fc[str(k)] = SG.scrub(v)
            else:
                bad += 1
        for k, v in SG.as_dict(raw.get("counters"), integ, "liczniki dnia", raw).items():
            if isinstance(v, dict):
                self.counters[str(k)] = {a: float(b) for a, b in v.items() if SG.num(b, -1e9, 1e9) is not None}
            else:
                bad += 1
        if bad:
            integ.note(f"historia godzinowa: naprawiono lub pominięto {bad} uszkodzonych wpisów", raw)
        self._cur_day = raw.get("cur_day") if isinstance(raw.get("cur_day"), str) else None

    def _payload(self) -> dict[str, Any]:
        return {"hours": {k: [round(x, 4) if isinstance(x, float) else x for x in v] for k, v in self.hours.items()},
                "days": self.days, "fc": self.fc, "counters": self.counters, "cur_day": self._cur_day}

    def save(self) -> None:
        self._store.request_save(self._payload)

    def reset_pv_learning(self) -> int:
        """Kasuje zapamiętane prognozy PV (dzienne i dla horyzontów), z których liczona jest korekta — nauka zaczyna się od
        zera. Wykonanie (produkcja) i dane godzinowe zostają. Zwraca liczbę dni, z których usunięto prognozy."""
        n = 0
        for rec in self.fc.values():
            if not isinstance(rec, dict):
                continue
            hit = False
            for k in ("pv_fc", "pv_fc_by_h", "pv_adj_by_h"):      # pv_fc_h (kształt godzinowy) zostaje — nie zależy od wariantu
                if k in rec:
                    rec.pop(k, None)
                    hit = True
            n += 1 if hit else 0
        self._pv_tune_cache = {}
        self.save()
        return n

    # ------------------------------------------------------------ pomiar (co ~10 s)
    def set_params(self, **kw: Any) -> None:
        """Parametry baterii do symulacji (pojemność, sprawność, próg, moce) — aktualizowane przez runtime."""
        self._params.update(kw)

    def update(self, now: datetime, data: dict[str, Any], buy: float | None, sell: float | None,
               charge_sign: int, soc: float | None) -> None:
        ts = now.timestamp()
        prev, self._last_ts = self._last_ts, ts
        day = dt_util.as_local(now).date().isoformat()
        if self._cur_day is None:
            self._cur_day = day
        elif day != self._cur_day:
            self._close_day(self._cur_day)
            self._cur_day = day
            self._prune(dt_util.as_local(now).date())
        # liczniki dnia (najwyższy odczyt) — do wykonania PV i zużycia. Przez pierwsze 15 min doby falownik bywa
        # jeszcze z wczorajszym stanem licznika (zeruje go według własnego zegara) — wtedy go nie czytamy.
        loc = dt_util.as_local(now)
        if not (loc.hour == 0 and loc.minute < 15):
            cnt = self.counters.setdefault(day, {})
            for key, name in (("energy_pv_today", "pv"), ("energy_load_today", "load")):
                v = _f(data.get(key))
                if v is not None and v >= 0 and v > cnt.get(name, -1.0):
                    cnt[name] = v
        b = self.hours.setdefault(_hour_key(now), _blank_bucket())
        if soc is not None:
            b[SOC] = round(float(soc), 1)
        if prev is None:
            return
        dt_s = ts - prev
        if dt_s <= 0 or dt_s > MAX_GAP_S:
            return
        f = dt_s / 3_600_000.0
        load, pv = _f(data.get("load_power")), _f(data.get("pv_power"))
        grid, bat = _f(data.get("grid_power")), _f(data.get("battery_power"))
        if load is not None and 0 <= load < MAX_POWER_W:
            b[LOAD] += load * f
        if pv is not None and 0 <= pv < MAX_POWER_W:
            b[PV] += pv * f
        if grid is not None and abs(grid) < MAX_POWER_W:
            if grid > 0:
                b[IMP] += grid * f
            else:
                b[EXP] += -grid * f
        if bat is not None and abs(bat) < MAX_POWER_W:
            p = bat * (1 if charge_sign >= 0 else -1)
            if p > 0:
                b[BCH] += p * f
            else:
                b[BDIS] += -p * f
        if buy is not None and math.isfinite(buy):
            b[BUY_S] += buy * dt_s
            b[BUY_T] += dt_s
        if sell is not None and math.isfinite(sell):
            b[SELL_S] += sell * dt_s
            b[SELL_T] += dt_s
        self.save()

    def _buckets(self, d: str) -> list[list | None]:
        return [self.hours.get(f"{d}T{h:02d}") for h in range(24)]

    def pv_history(self, today: date, days: int = 10) -> dict[str, list[float | None]]:
        """Produkcja PV (kWh na godzinę) z ostatnich `days` dób przed `today` — baza zapasowej prognozy (pvfallback)."""
        out: dict[str, list[float | None]] = {}
        for i in range(1, max(1, int(days)) + 1):
            d = (today - timedelta(days=i)).isoformat()
            out[d] = [None if b is None or not isinstance(b[PV], (int, float)) else float(b[PV]) for b in self._buckets(d)]
        return out

    def pv_caution_pairs(self, today: date, h: int = 1) -> list[tuple[str, float, float]]:
        """(data, prognoza wydana h dni wcześniej po korekcie z historii — bez ostrożności, wykonanie) — baza autokorekty ostrożności PV."""
        return [((today - timedelta(days=i)).isoformat(), f_, a_) for i, f_, a_ in self._pv_pairs_dated(h, today, "adj")]

    def buy_history(self, today: date, days: int = 14) -> dict[str, list[float | None]]:
        """Średnia cena zakupu (zł/kWh) w każdej godzinie ostatnich `days` dób przed `today` — baza szacunku cen na jutro
        (buyestimate). Godzina z mniej niż pół godziny pomiaru ceny nie liczy się."""
        out: dict[str, list[float | None]] = {}
        for i in range(1, max(1, int(days)) + 1):
            d = (today - timedelta(days=i)).isoformat()
            row: list[float | None] = []
            for b in self._buckets(d):
                p = None
                if b is not None and isinstance(b[BUY_T], (int, float)) and b[BUY_T] >= 1800:
                    p = hour_prices(b)[0]
                row.append(p if isinstance(p, (int, float)) and math.isfinite(p) else None)
            out[d] = row
        return out

    def load_history(self, today: date, days: int = 16) -> dict[str, list[float | None]]:
        """Zużycie domu (kWh na godzinę) z ostatnich `days` dób przed `today` — baza wykrywania nietypowego nocnego poboru."""
        out: dict[str, list[float | None]] = {}
        for i in range(1, max(1, int(days)) + 1):
            d = (today - timedelta(days=i)).isoformat()
            out[d] = [None if b is None or not isinstance(b[LOAD], (int, float)) else float(b[LOAD]) for b in self._buckets(d)]
        return out

    def load_day(self, day: date) -> list[float | None]:
        return [None if b is None or not isinstance(b[LOAD], (int, float)) else float(b[LOAD]) for b in self._buckets(day.isoformat())]

    def _soc0(self, d: str) -> float | None:
        prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        b = self.hours.get(f"{prev}T23")
        if b is not None and b[SOC] is not None:
            return b[SOC]
        for h in range(24):
            b = self.hours.get(f"{d}T{h:02d}")
            if b is not None and b[SOC] is not None:
                return b[SOC]
        return None

    def compute_day(self, d: str) -> dict[str, Any] | None:
        p = self._params
        return day_costs(self._buckets(d), cap_kwh=float(p.get("cap", 10.0)), eff=float(p.get("eff", 0.9)),
                         floor_pct=float(p.get("floor", 10.0)), max_chg_kw=float(p.get("max_chg_kw", 5.0)),
                         max_dis_kw=float(p.get("max_dis_kw", 5.0)), soc0=self._soc0(d))

    def _close_day(self, d: str) -> None:
        try:
            res = self.compute_day(d)
            if res is not None:
                self.days[d] = res
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS insights: dzień %s: %s", d, err)
        rec = self.fc.get(d)
        if rec is not None:
            cnt = self.counters.get(d) or {}
            buckets = self._buckets(d)
            pv_sum = sum(b[PV] for b in buckets if b is not None)
            rec["pv_act"] = round(cnt["pv"], 2) if "pv" in cnt else (round(pv_sum, 2) if pv_sum > 0 else None)
            rec["soc_act"] = [None if b is None else b[SOC] for b in buckets]
            rec["pv_lim"] = self._limited_share(d, rec)
        self.save()

    def _prune(self, today: date) -> None:
        cut_h = (today - timedelta(days=KEEP_HOURS_DAYS)).isoformat()
        for k in [k for k in self.hours if k[:10] < cut_h]:
            self.hours.pop(k, None)
        cut_d = (today - timedelta(days=KEEP_DAYS)).isoformat()
        for k in [k for k in self.days if k < cut_d]:
            self.days.pop(k, None)
        cut_f = (today - timedelta(days=KEEP_FC_DAYS)).isoformat()
        for k in [k for k in self.fc if k < cut_f]:
            self.fc.pop(k, None)
        for k in [k for k in self.counters if k < cut_f]:
            self.counters.pop(k, None)

    # ------------------------------------------------------------ prognoza poranna
    def snapshot(self, now: datetime, pv_kwh: float | None, pv_hourly: list | None, plan: dict | None, pv_src: dict | None = None) -> bool:
        """Raz dziennie (od 6:00): prognoza PV na dziś (surowa) i plan SOC na pozostałe godziny dnia."""
        loc = dt_util.as_local(now)
        d = loc.date().isoformat()
        if loc.hour < SNAPSHOT_HOUR or "pv_fc" in (self.fc.get(d) or {}):
            return False
        rec = self.fc.setdefault(d, {})
        rec["at"] = loc.hour
        rec["pv_fc"] = None if pv_kwh is None else round(float(pv_kwh), 2)
        if isinstance(pv_src, dict) and pv_src:
            rec["pv_src"] = {str(k): round(float(v), 2) for k, v in pv_src.items() if _f(v) is not None}
        rec["pv_fc_h"] = [None if _f(v) is None else round(float(v), 3) for v in pv_hourly] if isinstance(pv_hourly, list) else None
        soc_plan: list[float | None] = [None] * 24
        cur = (plan or {}).get("curve") or {}
        try:
            t0 = dt_util.as_local(datetime.fromisoformat(str(cur.get("start"))))
            for i, v in enumerate(cur.get("soc") or []):
                t = t0 + timedelta(hours=i)
                # trace[i] = SOC na KONIEC godziny zaczynającej się o t → porównujemy z odczytem SOC z końca tej godziny
                if t.date() == loc.date() and _f(v) is not None:
                    soc_plan[t.hour] = round(float(v), 1)
        except (TypeError, ValueError):
            pass
        rec["soc_plan"] = soc_plan if any(v is not None for v in soc_plan) else None
        self.save()
        return True

    # ------------------------------------------------------------ korekta PV
    def pv_correction(self, today: date | None = None) -> dict[str, Any]:
        return pv_correction(self.fc, today or dt_util.now().date())


    # ------------------------------------------------------------ model korekty PV (0.9.1)
    def _limited_hours(self, d: str) -> set[int]:
        """Godziny doby, w których PV było ucięte: bateria pełna i brak eksportu (falownik ogranicza produkcję do zużycia)."""
        out: set[int] = set()
        for h, b in enumerate(self._buckets(d)):
            if b is None or b[SOC] is None:
                continue
            if b[SOC] >= PV_LIMIT_SOC and b[EXP] < PV_LIMIT_EXP_KWH and b[PV] > 0:
                out.add(h)
        return out

    def _limited_share(self, d: str, rec: dict[str, Any]) -> float | None:
        fh = rec.get("pv_fc_h")
        if not isinstance(fh, list):
            return None
        tot = sum(x for x in (_f(v) for v in fh) if x is not None and x > 0)
        if tot <= 0:
            return None
        lim = self._limited_hours(d)
        return round(sum(x for h, v in enumerate(fh) if h in lim and (x := _f(v)) is not None and x > 0) / tot, 3)

    def _pv_pairs(self, h: int, today: date, key: str = "raw") -> list[tuple[float, float]]:
        """Pary (prognoza wydana h dni wcześniej, wykonanie) z ostatnich dni; dni z ucięciem PV pomijane."""
        return [(f_, a_) for _, f_, a_ in self._pv_pairs_dated(h, today, key)]

    def _pv_pairs_dated(self, h: int, today: date, key: str = "raw") -> list[tuple[int, float, float]]:
        """To samo z wiekiem dnia (liczba dni wstecz od today), od najnowszego."""
        out = []
        for i in range(1, PV_MODEL_DAYS + 1):
            d = (today - timedelta(days=i)).isoformat()
            rec = self.fc.get(d) or {}
            a_ = _f(rec.get("pv_act"))
            if key == "adj":
                f_ = _f((rec.get("pv_adj_by_h") or {}).get(str(h)))
            else:
                f_ = _f((rec.get("pv_fc_by_h") or {}).get(str(h)))
                if f_ is None and h == 0:
                    f_ = _f(rec.get("pv_fc"))
            if f_ is None or a_ is None or f_ < PV_CORR_MIN_FC or a_ < 0:
                continue
            lim = _f(rec.get("pv_lim"))
            if lim is not None and lim > PV_DAY_LIMITED_SHARE:
                continue
            out.append((i, f_, a_))
        return out

    @staticmethod
    def _pv_ratio(pairs: list[tuple[float, float]], mode: str) -> float | None:
        """Typowy stosunek wykonanie/prognoza z par (od najnowszej): mediana albo średnia ważona wiekiem (świeższe ważą więcej)."""
        rs = [a / f_ for f_, a in pairs if f_ > 0]
        if not rs:
            return None
        if mode == "ewma":
            w = [0.7 ** k for k in range(len(rs))]        # rs[0] = najnowsza
            return sum(r * x for r, x in zip(rs, w)) / sum(w)
        return _median(rs)

    def _pv_factor_from(self, pairs: list[tuple[float, float]], mode: str, prior: float = 1.0) -> tuple[float, float] | None:
        if len(pairs) < PV_MODEL_MIN_DAYS:
            return None
        med = self._pv_ratio(pairs, mode)
        if med is None:
            return None
        w = min(1.0, len(pairs) / 10.0)
        if med > prior and w < 1.0:
            w *= 0.6          # krótki szereg podnoszący prognozę ponad ogólny błąd: ostrożniej (zawyżone PV kosztuje więcej niż zaniżone)
        return min(PV_MODEL_HI, max(PV_MODEL_LO, prior + (med - prior) * w)), med

    def _pv_pooled_prior(self, today: date) -> float:
        """Typowy stosunek wykonanie/prognoza ze WSZYSTKICH horyzontów razem. Krótkie szeregi dalszych dni (5–9 par) są szumem, więc
        zamiast ciągnąć je ku 1,0 ciągniemy ku temu, jak prognoza myli się w ogóle (np. ×0,6 jesienią); mało par → 1,0."""
        rs = []
        for hh in range(PV_HORIZONS):
            rs += [a / f_ for f_, a in self._pv_pairs(hh, today) if f_ > 0]
        if len(rs) < 2 * PV_MODEL_MIN_DAYS:
            return 1.0
        return min(PV_MODEL_HI, max(PV_MODEL_LO, _median(rs)))

    def pv_tuning(self, h: int, today: date) -> dict[str, Any]:
        """Wybór okna uczenia (7 / 14 / 30 dni) i sposobu liczenia (mediana / ważona wiekiem) dla horyzontu h na podstawie
        „prognoz wstecz”: dla każdego dnia współczynnik liczony tylko z dni wcześniejszych. Wariant standardowy: 30 dni, mediana."""
        key = (today.isoformat(), h)
        cache = getattr(self, "_pv_tune_cache", None)
        if cache is None:
            cache = self._pv_tune_cache = {}
        if key in cache:
            return cache[key]
        dated = self._pv_pairs_dated(h, today)          # najnowsze pierwsze: (wiek, f, a)
        res: dict[str, Any] = {"window": 30, "mode": "median", "n": 0}
        if len(dated) >= PV_MODEL_MIN_DAYS + PV_TUNE_MIN_EVAL:
            scores: dict[tuple[int, str], float] = {}
            for win in PV_TUNE_WINDOWS:
                for mode in PV_TUNE_MODES:
                    errs = []
                    for idx, (age, f_, a_) in enumerate(dated):
                        prior = [(pf, pa) for page, pf, pa in dated[idx + 1:] if page - age <= win]
                        r = self._pv_factor_from(prior, mode)
                        if r is not None:
                            errs.append(abs(f_ * r[0] - a_))
                    if len(errs) >= PV_TUNE_MIN_EVAL:
                        scores[(win, mode)] = sum(errs) / len(errs)
            dflt = scores.get((30, "median"))
            if dflt is not None and scores:
                best = min(scores, key=scores.get)
                use = best if (dflt - scores[best]) >= PV_TUNE_MIN_GAIN * dflt and scores[best] < dflt else (30, "median")
                res = {"window": use[0], "mode": use[1], "mae": round(scores[use], 2), "mae_default": round(dflt, 2),
                       "n": len(dated)}
        cache.clear() if len(cache) > 50 else None
        cache[key] = res
        return res

    def pv_correction_helps(self, h: int, today: date, window: int, mode: str) -> bool | None:
        """Uczciwy test „na przód”: czy korekta horyzontu h, liczona tylko z dni wcześniejszych, zmniejsza średni błąd bezwzględny
        względem surowej prognozy. None = za mało dni do oceny (wtedy korekta działa jak dotąd)."""
        dated = self._pv_pairs_dated(h, today)
        if len(dated) < PV_MODEL_MIN_DAYS + PV_TUNE_MIN_EVAL:
            return None
        prior_all = self._pv_pooled_prior(today)
        raw_err: list[float] = []
        adj_err: list[float] = []
        for idx, (age, f_, a_) in enumerate(dated):
            prior = [(pf, pa) for page, pf, pa in dated[idx + 1:] if page - age <= window]
            r = self._pv_factor_from(prior, mode, prior_all)
            if r is None:
                continue
            raw_err.append(abs(f_ - a_))
            adj_err.append(abs(f_ * r[0] - a_))
        if len(raw_err) < PV_TUNE_MIN_EVAL:
            return None
        return sum(adj_err) < 0.98 * sum(raw_err)

    def pv_source_weights(self, today: date | None = None, days: int = 14) -> dict[str, float]:
        """Wagi źródeł prognozy PV ~ 1 / średni błąd względny z ostatnich dni (min. 4 doby ze źródłem i wykonaniem). Brak danych → {}."""
        today = today or dt_util.now().date()
        errs: dict[str, list[float]] = {}
        for i in range(1, days + 1):
            rec = self.fc.get((today - timedelta(days=i)).isoformat()) or {}
            act = _f(rec.get("pv_act"))
            src = rec.get("pv_src")
            if act is None or act < 1.0 or not isinstance(src, dict):
                continue
            for k, v in src.items():
                fv = _f(v)
                if fv is not None:
                    errs.setdefault(k, []).append(abs(fv - act) / act)
        mae = {k: sum(v) / len(v) for k, v in errs.items() if len(v) >= 4}
        if len(mae) < 2:
            return {}
        return {k: round(1.0 / max(0.03, m), 3) for k, m in mae.items()}

    def pv_horizon_factor(self, h: int, today: date | None = None) -> tuple[float, int, float | None]:
        """(współczynnik, liczba dni, typowy stosunek wykonanie/prognoza) dla prognozy na h dni do przodu. Brak danych dla h → h−1.
        Okno i sposób liczenia wybiera samostrojenie (pv_tuning)."""
        today = today or dt_util.now().date()
        h = max(0, min(PV_HORIZONS - 1, int(h)))
        prior = self._pv_pooled_prior(today)
        for hh in range(h, -1, -1):
            tun = self.pv_tuning(hh, today)
            pairs = [(f_, a_) for age, f_, a_ in self._pv_pairs_dated(hh, today) if age <= tun["window"]]
            r = self._pv_factor_from(pairs, tun["mode"], prior)
            if r is None and tun["window"] != 30:
                pairs = self._pv_pairs(hh, today)
                r = self._pv_factor_from(pairs, "median", prior)
            if r is not None:
                if h > 0 and self.pv_correction_helps(hh, today, tun["window"], tun["mode"]) is False:
                    return 1.0, len(pairs), round(r[1], 3)     # korekta tego horyzontu w teście „na przód” nie poprawia błędu
                return round(r[0], 3), len(pairs), round(r[1], 3)
        return 1.0, 0, None

    def pv_shape(self, today: date | None = None) -> tuple[list[float], int]:
        """Mnożniki kształtu godzinowego (średnio 1,0): stały wzorzec błędu prognozy (zacienienie, kąt paneli)."""
        today = today or dt_util.now().date()
        sf = [0.0] * 24
        sa = [0.0] * 24
        cnt = [0] * 24
        days = 0
        for i in range(1, PV_MODEL_DAYS + 1):
            d = (today - timedelta(days=i)).isoformat()
            fh = (self.fc.get(d) or {}).get("pv_fc_h")
            if not isinstance(fh, list) or len(fh) != 24:
                continue
            lim = self._limited_hours(d)
            bs = self._buckets(d)
            used = False
            for h in range(24):
                f_ = _f(fh[h])
                b = bs[h]
                if f_ is None or f_ < 0.05 or b is None or h in lim:
                    continue
                sf[h] += f_
                sa[h] += b[PV]
                cnt[h] += 1
                used = True
            days += 1 if used else 0
        hours = [h for h in range(24) if cnt[h] >= PV_MODEL_MIN_DAYS and sf[h] > 0]
        if not hours:
            return [1.0] * 24, days
        r_all = sum(sa[h] for h in hours) / max(1e-9, sum(sf[h] for h in hours))
        if r_all <= 0:
            return [1.0] * 24, days
        shape = [1.0] * 24
        for h in hours:
            r = (sa[h] / sf[h]) / r_all
            w = min(1.0, cnt[h] / 10.0)
            shape[h] = min(PV_SHAPE_HI, max(PV_SHAPE_LO, 1.0 + (r - 1.0) * w))
        return shape, days

    def pv_spread_info(self, h: int, today: date | None = None) -> tuple[float, bool]:
        """(typowy względny błąd prognozy po korekcie dla h dni do przodu, czy policzony z historii)."""
        today = today or dt_util.now().date()
        h = max(0, min(PV_HORIZONS - 1, int(h)))
        pairs = self._pv_pairs(h, today, "adj")
        if len(pairs) >= PV_MODEL_MIN_DAYS:
            e = _median([abs(f_ - a) / a for f_, a in pairs if a > 0.5] or [PV_SPREAD_DEFAULT[h]])
            return round(min(0.6, max(0.08, e)), 3), True
        return PV_SPREAD_DEFAULT[h], False

    def pv_spread(self, h: int, today: date | None = None) -> float:
        return self.pv_spread_info(h, today)[0]

    def pv_multipliers(self, offset: int, raw: list | None, now: datetime | None = None) -> dict[str, Any]:
        """24 mnożniki dla godzinowej prognozy PV na dzień +offset: współczynnik horyzontu × kształt godzinowy
        (przeskalowany tak, by suma dnia zgadzała się ze współczynnikiem) × korekta „na żywo” dla dzisiejszych godzin."""
        now = now or dt_util.now()
        today = dt_util.as_local(now).date()
        fac, n, _med = self.pv_horizon_factor(offset, today)
        shape, shape_days = self.pv_shape(today)
        shade = self._hook("shade_src", today + timedelta(days=offset))       # mapa cieni: tylko gdy użytkownik ją włączył
        if shade:
            shape = [b if f is None else f for f, b in zip(shade, shape)]
        vals = [(_f(v) or 0.0) if isinstance(raw, list) and h < len(raw) else 0.0 for h, v in enumerate(raw or [None] * 24)]
        vals = (vals + [0.0] * 24)[:24]
        fac, level_adj = self._pv_level_adjust(offset, today, fac, n, sum(vals))
        base = [fac * shape[h] for h in range(24)]
        tot = sum(vals)
        wshape = sum(v * shape[h] for h, v in enumerate(vals))
        if tot > 0 and wshape > 0:
            k = fac * tot / wshape                     # suma dnia po kształcie = fac × suma surowa
            base = [shape[h] * k for h in range(24)]
        snow = self._snow_cover(today) if offset == 0 and tot > 0 else 0.0
        if snow > 0:
            base = [b * (1.0 - SNOW_MAX_DAMP * snow * min(1.0, max(0.0, (SNOW_END_H - h) / 6.0))) for h, b in enumerate(base)]
        live = 1.0
        mult = list(base)
        loc = dt_util.as_local(now)
        if offset == 0 and tot > 0 and not getattr(self, "pv_live_off", False):
            live, mult = self._pv_live(loc, vals, base)
            for h, kwh in (self._hook("radar_src") or {}).items():               # radar chmur: tylko gdy użytkownik go włączył
                if h >= loc.hour and vals[h] > 0.05:
                    mult[h] = min(3.0, max(0.0, kwh / vals[h]))
        return {"mult": mult, "factor": fac, "days": n, "shape_days": shape_days, "live": round(live, 3), "level": level_adj, "snow": round(snow, 2)}

    def _hook(self, name: str, *args) -> Any:
        fn = getattr(self, name, None)
        try:
            return fn(*args) if callable(fn) else None
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS insights: %s: %s", name, err)
            return None

    def _snow_cover(self, today: date) -> float:
        """0..1: czy panele mogą być przysypane. Sygnał z danych, bez czujnika śniegu: dwie doby z rzędu średnio ≤ 1 °C (wczoraj i dziś
        z prognozy pogody) ORAZ wczoraj PV wyszło ≤ 35% prognozy przy prognozie ≥ 2 kWh. Rano prognoza dostaje do −35% (słabnie do 15:00)."""
        src = getattr(self, "temps_src", None)
        try:
            temps = src() if callable(src) else None
        except Exception:  # noqa: BLE001
            temps = None
        if not isinstance(temps, dict):
            return 0.0
        yd = today - timedelta(days=1)
        t0, t1 = _f(temps.get(today.isoformat())), _f(temps.get(yd.isoformat()))
        if t0 is None or t1 is None or t0 > SNOW_MAX_TEMP_C or t1 > SNOW_MAX_TEMP_C:
            return 0.0
        rec = self.fc.get(yd.isoformat()) or {}
        f_, a_ = _f(rec.get("pv_fc")), _f(rec.get("pv_act"))
        if f_ is None or a_ is None or f_ < 2.0:
            return 0.0
        r = a_ / f_
        if r > 0.35:
            return 0.0
        return 1.0 if r <= 0.15 else (0.35 - r) / 0.2

    def _pv_level_adjust(self, offset: int, today: date, fac: float, n: int, day_kwh: float) -> tuple[float, float]:
        """Współczynnik zależny od poziomu prognozy: prognoza myli się inaczej w dni słabe (chmury, śnieg) i mocne (pełne słońce).
        Bierzemy stosunek wykonanie/prognoza z dni o PODOBNYM poziomie prognozy (ta sama połowa względem mediany) i mieszamy go
        z ogólnym współczynnikiem w połowie; tylko gdy różnica ≥ 8% i obie połowy mają ≥ 5 dni. Zwraca (współczynnik, korekta ×)."""
        if day_kwh <= 0:
            return fac, 1.0
        pairs = [(f_, a_) for f_, a_ in self._pv_pairs(offset, today) if f_ > 0]
        if len(pairs) < 10:
            return fac, 1.0
        med_f = _median([f_ for f_, _ in pairs])
        low = day_kwh <= med_f
        side = [a / f_ for f_, a in pairs if (f_ <= med_f) == low]
        other = [a / f_ for f_, a in pairs if (f_ <= med_f) != low]
        if len(side) < 5 or len(other) < 5:
            return fac, 1.0
        r_all = _median([a / f_ for f_, a in pairs])
        r_side = _median(side)
        if not r_all or r_all <= 0 or abs(r_side / r_all - 1.0) < 0.08:
            return fac, 1.0
        r_low = _median([a / f_ for f_, a in pairs if f_ <= med_f])
        r_high = _median([a / f_ for f_, a in pairs if f_ > med_f])
        e_all = sum(abs(f_ * r_all - a) for f_, a in pairs)
        e_lvl = sum(abs(f_ * (r_low if f_ <= med_f else r_high) - a) for f_, a in pairs)
        if e_lvl > 0.9 * e_all:
            return fac, 1.0           # poziomy nie tłumaczą błędu (mniej niż 10% poprawy) — zostaje jeden współczynnik
        base = fac if fac != 1.0 else r_all       # korekta horyzontu wyłączona testem „na przód”: poziom daje własną
        new = min(PV_MODEL_HI, max(PV_MODEL_LO, base * (1.0 + 0.5 * (r_side / r_all - 1.0))))
        return new, round(new / fac, 3) if fac else 1.0

    def _pv_live(self, loc: datetime, vals: list[float], base: list[float]) -> tuple[float, list[float]]:
        d = loc.date().isoformat()
        lim = self._limited_hours(d)
        bs = self._buckets(d)
        pts = []
        for h in range(0, loc.hour):
            f_ = vals[h] * base[h]
            b = bs[h]
            if f_ < 0.05 or b is None or h in lim:
                continue
            pts.append((f_, b[PV]))
        day_pts = list(pts)
        pts = pts[-3:]
        sf = sum(p[0] for p in pts)
        if len(pts) < 2 or sf < 0.4:
            return 1.0, list(base)
        ratio = sum(p[1] for p in pts) / sf
        w = 0.7 if len(pts) >= 3 else 0.5
        decay_step, decay_floor = 0.1, 0.35
        # Cały dotychczasowy przebieg dnia: gdy się zgadza z ostatnimi godzinami (ten sam kierunek błędu, ≥ 4 godziny),
        # to nie jest chwilowa chmura, tylko cały dzień wychodzi inaczej — korekta mocniejsza i wolniej wygasa.
        sf_day = sum(p[0] for p in day_pts)
        if len(day_pts) >= 4 and sf_day >= 1.0:
            ratio_day = sum(p[1] for p in day_pts) / sf_day
            if (ratio - 1.0) * (ratio_day - 1.0) > 0 and abs(ratio_day - 1.0) >= 0.15:
                ratio = 0.5 * ratio + 0.5 * ratio_day
                w, decay_step, decay_floor = 0.85, 0.06, 0.55
        live = min(PV_LIVE_HI, max(PV_LIVE_LO, 1.0 + (ratio - 1.0) * w))
        out = list(base)
        for h in range(loc.hour, 24):
            decay = max(decay_floor, 1.0 - decay_step * (h - loc.hour))
            out[h] = base[h] * (1.0 + (live - 1.0) * decay)
        return live, out

    def snapshot_horizons(self, now: datetime, raw_days: list, adj_days: list) -> bool:
        """Raz dziennie (od 6:00): prognoza (surowa i skorygowana) na każdy z 7 dni do przodu — do uczenia korekty
        osobno dla każdego horyzontu i do uczciwej oceny, czy korekta pomaga."""
        loc = dt_util.as_local(now)
        if loc.hour < SNAPSHOT_HOUR:
            return False
        changed = False
        for i in range(min(PV_HORIZONS, len(raw_days))):
            tgt = (loc.date() + timedelta(days=i)).isoformat()
            rec = self.fc.setdefault(tgt, {})
            for key, arr in (("pv_fc_by_h", raw_days), ("pv_adj_by_h", adj_days)):
                v = _f(arr[i]) if i < len(arr) else None
                slot = rec.setdefault(key, {})
                if v is not None and str(i) not in slot:
                    slot[str(i)] = round(v, 2)
                    changed = True
        if changed:
            self.save()
        return changed

    def pv_horizon_stats(self, today: date | None = None) -> list[dict[str, Any]]:
        today = today or dt_util.now().date()
        out = []
        for h in range(PV_HORIZONS):
            raw = self._pv_pairs(h, today)
            adj = self._pv_pairs(h, today, "adj")
            fac, n, med = self.pv_horizon_factor(h, today)
            out.append({"h": h, "n": len(raw), "mape": _mape(raw, 0.5), "wape": _wape(raw), "wape_adj": _wape(adj), "bias": _bias(raw),
                        "n_adj": len(adj), "mape_adj": _mape(adj, 0.5), "factor": fac, "ratio": med,
                        "tune": {k: v for k, v in self.pv_tuning(h, today).items()},
                        "spread": self.pv_spread(h, today)})
        return out

    # ------------------------------------------------------------ dane dla karty / sensorów
    def savings(self, today: date | None = None) -> dict[str, Any]:
        today = today or dt_util.now().date()
        tk = today.isoformat()
        for k_, r_ in list(self.days.items()):
            if "actual_stock" not in r_:                    # dni zapisane przed 0.9.6.5: dolicz wartość zmiany energii w baterii
                try:
                    res = self.compute_day(k_)
                except Exception:  # noqa: BLE001
                    res = None
                if res is not None:
                    self.days[k_] = res
                else:
                    r_["actual_stock"] = r_["simple_stock"] = 0.0
        rows = dict(self.days)
        cur = self.compute_day(tk)
        if cur is not None:
            rows[tk] = dict(cur, partial=True)

        def agg(keys: list[str]) -> dict[str, Any]:
            sel = [rows[k] for k in keys if k in rows and (rows[k].get("complete") or rows[k].get("partial"))]
            a = sum(r["actual"] for r in sel)
            n = sum(r["nobat"] for r in sel)
            s = sum(r["simple"] for r in sel)
            sa = sum(r.get("actual_stock", 0.0) for r in sel)
            ss = sum(r.get("simple_stock", 0.0) for r in sel)
            return {"days": len(sel), "actual": round(a, 2), "nobat": round(n, 2), "simple": round(s, 2),
                    "stock": round(sa, 2),
                    "vs_nobat": round(n - a + sa, 2), "vs_simple": round((s - ss) - (a - sa), 2)}

        all_keys = sorted(rows)
        month = [k for k in all_keys if k[:7] == tk[:7]]
        year = [k for k in all_keys if k[:4] == tk[:4]]
        last30 = [(today - timedelta(days=i)).isoformat() for i in range(30)]
        daily = []
        for k in sorted(k for k in rows if k >= (today - timedelta(days=60)).isoformat()):
            r = rows[k]
            daily.append({"date": k, "actual": r["actual"], "nobat": r["nobat"], "simple": r["simple"],
                          "stock": r.get("actual_stock", 0.0),
                          "complete": bool(r.get("complete")), "partial": bool(r.get("partial")),
                          "load_kwh": r.get("load_kwh"), "pv_kwh": r.get("pv_kwh")})
        months: dict[str, list[str]] = {}
        for k in all_keys:
            months.setdefault(k[:7], []).append(k)
        return {
            "today": agg([tk]), "month": agg(month), "year": agg(year), "last30": agg(last30), "total": agg(all_keys),
            "daily": daily,
            "months": [dict(agg(v), month=m) for m, v in sorted(months.items())][-13:],
            "since": all_keys[0] if all_keys else None,
            "params": {k: self._params.get(k) for k in ("cap", "eff", "floor", "max_chg_kw", "max_dis_kw")},
        }

    def accuracy(self, lf, today: date | None = None, n: int = 30) -> dict[str, Any]:
        today = today or dt_util.now().date()
        rows = []
        pv_pairs, load_pairs, soc_err = [], [], []
        lf_days = dict(getattr(lf, "days", {}) or {}) if lf is not None else {}
        lf_issued = dict(getattr(lf, "forecast_history", {}) or {}) if lf is not None else {}
        for i in range(n, 0, -1):
            d = (today - timedelta(days=i)).isoformat()
            rec = self.fc.get(d) or {}
            pv_f, pv_a = _f(rec.get("pv_fc")), _f(rec.get("pv_act"))
            ld_f, ld_a = _f(lf_issued.get(d)), _f(lf_days.get(d))
            err = None
            sp, sa = rec.get("soc_plan"), rec.get("soc_act")
            if isinstance(sp, list) and isinstance(sa, list):
                diffs = [abs(float(p) - float(a)) for p, a in zip(sp, sa) if _f(p) is not None and _f(a) is not None]
                if len(diffs) >= 4:
                    err = round(sum(diffs) / len(diffs), 1)
                    soc_err.append(err)
            if pv_f is not None and pv_a is not None:
                pv_pairs.append((pv_f, pv_a))
            if ld_f is not None and ld_a is not None:
                load_pairs.append((ld_f, ld_a))
            if any(x is not None for x in (pv_f, pv_a, ld_f, ld_a, err)):
                rows.append({"date": d, "pv_fc": pv_f, "pv_act": pv_a, "load_fc": ld_f, "load_act": ld_a, "soc_mae": err})
        corr = self.pv_correction(today)
        return {
            "days": rows,
            "pv": {"mape": _mape(pv_pairs, 0.5), "bias": _bias(pv_pairs), "n": len(pv_pairs)},
            "load": {"mape": _mape(load_pairs, 0.5), "bias": _bias(load_pairs), "n": len(load_pairs)},
            "soc": {"mae": round(sum(soc_err) / len(soc_err), 1) if soc_err else None, "n": len(soc_err)},
            "pv_correction": corr,
            "pv_by_horizon": self.pv_horizon_stats(today),
            "today": self.fc.get(today.isoformat()),
        }
