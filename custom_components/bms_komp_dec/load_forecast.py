"""Prognoza zużycia domu (dziennie, kWh) dla EMS komp-dec.

v2 — wszystkie ulepszenia:
  • outliery MAD (3 × 1.4826 × MAD)
  • EWMA (α=0.3) zamiast prostej średniej
  • adaptacyjne wagi tygodniowe (0.5 / 0.7 zależnie od rozrzutu)
  • korekta HDD/CDD (auto-dopasowanie z historii temperatur)
  • profil godzinowy (24h) — z próbkowania mocy co 30s
  • korekta dnia bieżącego (ekstrapolacja wg profilu)
  • przedział ufności ±1.5σ
  • walidacja MAPE z 14 dni
  • override przez number.bms_load_forecast_override
  • prognoza 7-dniowa
  • sezonowość (365 dni backfill, miesięczne czynniki)
  • dni specjalne (binary_sensor.workday)
  • min. 5 dni historii przed prognozą
  • ochrona północy + retencja + sanity check profilu
"""
from __future__ import annotations

import math

import logging
import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import models as MD
from . import store_guard as SG
from .helpers import ThrottledStore, clean_forecast, switch_on
from .holidays_pl import polish_holidays

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_load_history"
STORAGE_VERSION = 1
KEEP_DAYS = 60            # profile godzinowe
KEEP_DAYS_DAILY = 400     # sumy dzienne i temperatury (potrzebne do sezonowości)
MODEL_WINDOW_DAYS = 60    # okno historii dla bazy prognozy / MAD / sigma
BACKFILL_DAYS = 365
# Domyślnie historia zużycia zbiera się od zera (bez importu z rekordera HA).
# Ustaw True, by przy pustej historii dociągnąć dane z recordera.
BACKFILL_FROM_RECORDER = False
MIN_VALID_KWH = 0.2
MAX_VALID_KWH = 500.0
MIN_HISTORY_FOR_FORECAST = 5
MAD_K = 3.0
TEMP_LAG_W0 = 0.7          # waga temperatury bieżącego dnia (reszta: dwa poprzednie dni)
P_SAFE_Q = 0.75            # kwantyl błędu do „bezpiecznej” prognozy zużycia
P_SAFE_MAX = 1.35
EWMA_ALPHA = 0.3
EWMA_ALPHA_FAST = 0.6      # gdy dwa ostatnie dni odbiegają w tę samą stronę
PERSIST_THRESHOLD = 0.25
MIN_TYPED_HISTORY = 3     # min. dni danego typu (roboczy/wolny) dla modelu typowanego
BIAS_DAYS = 14
BIAS_MIN_SAMPLES = 6
BIAS_GAIN = 0.5
BIAS_MIN = 0.75
BIAS_MAX = 1.25
BIAS_MAX_UNDER = 1.5       # sufit korekty, gdy model stale zaniża dni danego typu
WEATHER_REFRESH_SEC = 1800
# samostrojenie (0.9.3): co dobę wybór wariantu modelu na podstawie „prognoz wstecz” z własnej historii
TUNE_EVAL_DAYS = 30            # ile ostatnich dni ocenia wariant
TUNE_MIN_EVAL = 10             # tyle dni oceny trzeba, by w ogóle zmieniać parametry
TUNE_MIN_GAIN = 0.03           # wariant musi dać o ≥3% mniejszy średni błąd niż domyślny
DEFAULT_PARAMS = {"alpha": EWMA_ALPHA, "alpha_fast": EWMA_ALPHA_FAST, "wd_w": 0.7, "temp_scale": 1.0,
                  "bias_gain": BIAS_GAIN, "bias_max": BIAS_MAX - 1.0, "bias_days": BIAS_DAYS, "lvl_w": 0.0}
# Czwarty element: waga modelu „poziom × indeks typu dnia” (0 = wyłączony). Zimą weekendowa baza z kilku ostatnich
# weekendów jest sprzed 2–4 tygodni i spóźnia się za trendem; ten model bierze świeży poziom z ostatnich 7 dni dowolnego typu.
TUNE_CORE = [(a, wd, ts, 0.0) for a in (0.3, 0.5) for wd in (0.7, 0.4, 0.0) for ts in (1.0, 1.5)] + \
    [(a, wd, 1.0, lv) for a in (0.3, 0.5) for wd in (0.7, 0.0) for lv in (0.5, 1.0)]
LEVEL_DAYS = 7
TUNE_BIAS = [(0.5, 0.25, 14), (0.8, 0.4, 14), (0.8, 0.4, 7), (1.0, 0.5, 7), (0.0, 0.0, 14)]
HDD_BASE = 18.0
CDD_BASE = 24.0
DEFAULT_HDD_COEF = 0.05
DEFAULT_CDD_COEF = 0.08
CONFIDENCE_SIGMA = 1.5
SAME_WEEKDAY_RANGE_DAYS = 35
SAME_WEEKDAY_SAMPLES = 4
SEASONAL_STRENGTH = 0.5
PROFILE_MIN_DAYS = 3
PROFILE_MAX_DAYS = 14
PROFILE_TYPED_MIN_DAYS = 4   # tyle dni danego typu (roboczy / wolny), by użyć osobnego profilu godzinowego
STALE_UNTIL_HOUR = 6         # do tej godziny licznik dzienny może jeszcze pokazywać wynik wczorajszy (reset po północy)
DUP_EPS = 0.011              # dwa kolejne dni z tą samą wartością (do 0,01 kWh) = przepisany wynik poprzedniego dnia
SPIKE_RATIO = 2.5            # dzień ponad 2,5× mediany sąsiednich dni to najpewniej skok licznika (np. po restarcie czujnika)
PARTIAL_RATIO = 0.25         # dzień poniżej 25% mediany sąsiednich dni to najpewniej niepełne dane
SUSPECT_NEIGHBOUR_DAYS = 7
SUSPECT_MIN_NEIGHBOURS = 4
CYCLE_MIN_ROWS = 20          # pełny cykl licznika (~24 h) ma co najmniej tyle godzinowych wpisów w rekorderze
OVERRIDE_EID = "number.bms_load_forecast_override"


def _mean(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _stdev(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    try:
        return statistics.stdev(vals)
    except statistics.StatisticsError:
        return 0.0


def suspect_days(days: dict[str, float], today: date | None = None) -> dict[str, str]:
    """Dni z sumą zużycia, której nie należy ufać: {data: "duplicate" | "partial" | "spike"}.

    duplicate — ta sama wartość (do 0,01 kWh) co dzień wcześniej: licznik falownika resetuje się po północy (zegar
                falownika), a wczorajszy wynik został zapisany jako dzisiejszy. Zostaje pierwszy dzień z pary.
    spike     — ponad 2,5× mediany sąsiednich dni: skok licznika (np. po restarcie czujnika, błędny odczyt).
    partial   — poniżej 25% mediany sąsiednich dni (±7 dni, min. 4): niepełne dane (przerwa w pomiarze, start w ciągu dnia).
    Dzień bieżący (i późniejsze) nie jest oceniany — jeszcze trwa."""
    items: dict[date, float] = {}
    for k, v in (days or {}).items():
        try:
            d = date.fromisoformat(str(k))
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f and abs(f) != float("inf") and (today is None or d < today):
            items[d] = f
    flags: dict[str, str] = {}
    for d in sorted(items):
        prev = items.get(d - timedelta(days=1))
        if prev is None or items[d] <= 1.0 or abs(items[d] - prev) > DUP_EPS:
            continue
        # stała historia (np. te same wartości przez cały tydzień) to nie przepisany wynik: licznik rzeczywistego
        # zużycia nie daje identycznych sum przez wiele dni — oznaczamy tylko powtórzenie odstające od sąsiednich dni
        neigh = [items[o] for o in (d + timedelta(days=k) for k in range(-SUSPECT_NEIGHBOUR_DAYS, SUSPECT_NEIGHBOUR_DAYS + 1) if k)
                 if o in items and abs(items[o] - items[d]) > DUP_EPS]
        same = [o for o in (d + timedelta(days=k) for k in range(-SUSPECT_NEIGHBOUR_DAYS, SUSPECT_NEIGHBOUR_DAYS + 1) if k)
                if o in items and abs(items[o] - items[d]) <= DUP_EPS]
        if len(same) > 2 and len(same) >= len(neigh):      # większość okna to ta sama wartość → stała historia
            continue
        flags[d.isoformat()] = "duplicate"
    for d in sorted(items):
        if d.isoformat() in flags or items[d] < MIN_VALID_KWH:
            continue
        neigh = [items[o] for o in (d + timedelta(days=k) for k in range(-SUSPECT_NEIGHBOUR_DAYS, SUSPECT_NEIGHBOUR_DAYS + 1) if k)
                 if o in items and o.isoformat() not in flags and items[o] >= MIN_VALID_KWH]
        if len(neigh) >= SUSPECT_MIN_NEIGHBOURS and items[d] < PARTIAL_RATIO * statistics.median(neigh):
            flags[d.isoformat()] = "partial"
        elif len(neigh) >= SUSPECT_MIN_NEIGHBOURS and items[d] > SPIKE_RATIO * statistics.median(neigh):
            flags[d.isoformat()] = "spike"
    return flags


def day_totals_from_rows(rows: list, tz) -> dict[str, float]:
    """Sumy dzienne z godzinowych wpisów rekordera licznika dziennego: [(początek godziny UTC, max w godzinie)].

    Licznik resetuje się o godzinie zegara falownika, nie koniecznie o północy lokalnej — liczenie „max w dobie
    lokalnej” przypisywało więc początkowi doby wynik poprzedniego dnia. Tu dzielimy wpisy na CYKLE licznika
    (spadek wartości = reset) i bierzemy tylko cykle pełne (zamknięte resetem z obu stron, ≥ 20 godzinowych wpisów);
    cykl dostaje datę lokalną swojego środka. Niepełne cykle (początek i koniec danych, przerwy) są pomijane."""
    clean = []
    for st, v in rows or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f and isinstance(st, datetime):
            clean.append((st, f))
    clean.sort(key=lambda r: r[0])
    segs: list[list] = []
    cur: list = []
    prev = None
    for st, v in clean:
        if prev is not None and v < prev * 0.5 and prev - v >= 1.0:
            segs.append(cur)
            cur = []
        cur.append((st, v))
        prev = v
    segs.append(cur)
    out: dict[str, float] = {}
    for seg in segs[1:-1]:                       # pierwszy cykl nie ma znanego początku, ostatni trwa
        if len(seg) < CYCLE_MIN_ROWS:
            continue
        first, last = seg[0][0], seg[-1][0]
        hours = (last - first).total_seconds() / 3600.0 + 1.0
        total = max(v for _, v in seg)
        if not (20.0 <= hours <= 28.0) or not (MIN_VALID_KWH <= total <= MAX_VALID_KWH):
            continue
        mid = first + (last + timedelta(hours=1) - first) / 2
        key = mid.astimezone(tz).date().isoformat()
        out[key] = round(max(out.get(key, 0.0), total), 2)
    return out


def _mad_filter(values: list[float], k: float = MAD_K) -> list[float]:
    if len(values) < 5:
        return list(values)
    try:
        med = statistics.median(values)
        mad = statistics.median([abs(v - med) for v in values])
    except statistics.StatisticsError:
        return list(values)
    if mad <= 0:
        return list(values)
    threshold = k * 1.4826 * mad
    return [v for v in values if abs(v - med) <= threshold]


class LoadForecaster:
    def __init__(self, hass: HomeAssistant, load_eid_getter: Callable[[], str | None]) -> None:
        self.hass = hass
        self._get_eid = load_eid_getter
        self._store = ThrottledStore(hass, STORAGE_VERSION, STORAGE_KEY, delay=60)
        self.integrity = SG.Integrity(STORAGE_KEY, "historia zużycia domu")
        self.days: dict[str, float] = {}
        self.profiles: dict[str, list[float]] = {}
        # prognoza z podziałem na duże urządzenia (ustawiane przez runtime): fn(forecaster, target, today) -> dict | None
        self.split_hook = None
        self.forecast_history: dict[str, float] = {}
        # drugi model zużycia („Uczący się”) i porównanie z klasycznym (0.9.6.8): prognozy wydane dzień wcześniej przez każdy model
        self.learned = MD.LearnedLoad(self)
        self.model_history: dict[str, dict[str, float]] = {"classic": {}, "learned": {}, "mixed": {}}
        self.away: set[str] = set()                   # doby w trybie urlopowym (nikogo w domu): nie uczą modelu „Uczący się”
        self.wind: dict[str, float] = {}              # wiatr z prognozy pogody (zapis na zapas, cecha w kolejnej wersji)
        self.humidity: dict[str, float] = {}
        self._rows_cache: tuple | None = None
        self._models_cache: tuple | None = None
        self.temperatures: dict[str, float] = {}
        self.clouds: dict[str, float] = {}      # zachmurzenie dnia, % (z prognozy pogody; do modelu „Uczący się”)
        self.seasonal_factors: dict[int, float] = {}
        self.hdd_coef: float = DEFAULT_HDD_COEF
        self.cdd_coef: float = DEFAULT_CDD_COEF
        self.params: dict[str, float] = dict(DEFAULT_PARAMS)
        self.tune: dict[str, Any] = {}
        self._maint_date: date | None = None
        self._loaded = False
        self._last_weather_fetch: float = 0.0
        self._weather_eid: str | None = None
        self._hourly_accum: list[float] = [0.0] * 24
        self._hourly_cov: list[float] = [0.0] * 24      # sekundy faktycznie zmierzone w danej godzinie
        self._hourly_last_sample: datetime | None = None
        self._hourly_sample_date: date | None = None
        self._load_power_eid_cache: str | None = None
        self._last_accum_save: float = 0.0
        self._ewma_kw: float | None = None      # wygładzone bieżące zużycie domu (stała czasowa ~15 min)
        self._ewma_at: datetime | None = None
        self._ewma_since: datetime | None = None

    # ---------------------------------------------------------------- I/O
    async def async_load(self) -> None:
        try:
            data = await self._store.async_load()
            if isinstance(data, dict):
                self._load_from_storage(data)
            elif data is not None:
                self.integrity.note(f"plik ma kształt {type(data).__name__} zamiast słownika — pominięto", data)
        except Exception as err:
            _LOGGER.warning("EMS forecast: błąd wczytywania: %s", err)
            self.integrity.note(f"nie udało się wczytać pliku ({type(err).__name__})")
        self._loaded = True

        if BACKFILL_FROM_RECORDER:
            if len(self._valid_history_before(dt_util.now().date())) < 7:
                await self._async_backfill()
            if len(self.profiles) < PROFILE_MAX_DAYS:
                await self._async_backfill_profiles()

        self._fit_temperature_coefficients()
        self._compute_seasonal_factors()
        self._maintenance(dt_util.now(), force=True)

    # ------------------------------------------------- codzienne uczenie (0.9.3)
    def _maintenance(self, now: datetime, force: bool = False) -> None:
        """Raz na dobę (po 6:00, gdy wynik wczoraj jest już ostateczny) albo przy starcie: przelicza współczynniki
        temperatury i sezonu oraz wybiera wariant modelu na podstawie prognoz liczonych wstecz z własnej historii."""
        today = now.date()
        if self._maint_date == today or (not force and now.hour < STALE_UNTIL_HOUR):
            return
        self._maint_date = today
        try:
            self._fit_temperature_coefficients()
            self._compute_seasonal_factors()
            self._autotune(today)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Prognoza zużycia: codzienne uczenie nie powiodło się: %s", err)
        self._bias_cache = None
        self._schedule_save()

    def _backtest(self, today: date) -> list[tuple[tuple, float, float, int]] | None:
        """Średni błąd bezwzględny (kWh) i trafienia ±20% każdego wariantu na ostatnich dniach — prognoza dnia X liczona
        wyłącznie z danych sprzed X (jak naprawdę wydana)."""
        valid = self._valid_history_before(today)
        days = sorted(valid)
        eval_days = days[-TUNE_EVAL_DAYS:]
        if len(eval_days) < TUNE_MIN_EVAL:
            return None
        start = eval_days[0] - timedelta(days=14)
        series = [d for d in days if d >= start]
        saved = self.params
        out: list[tuple[tuple, float, float, int]] = []
        try:
            for a, wd, ts, lv in TUNE_CORE:
                self.params = dict(saved, alpha=a, wd_w=wd, temp_scale=ts, lvl_w=lv)
                core: dict[date, float] = {}
                for d in series:
                    v = self._model_core(d, d)
                    if v and v > 0:
                        core[d] = v
                for g, mx, nb in TUNE_BIAS:
                    errs: list[float] = []
                    hits = 0
                    for d in eval_days:
                        if d not in core:
                            continue
                        ratios = [valid[x] / core[x] for x in (d - timedelta(days=i) for i in range(1, nb + 1))
                                  if x in core and x in valid]
                        f = 1.0
                        if g > 0 and len(ratios) >= (BIAS_MIN_SAMPLES if nb >= 14 else 4):
                            f = min(1.0 + mx, max(1.0 - mx, 1.0 + g * (statistics.median(ratios) - 1.0)))
                        err = abs(core[d] * f - valid[d])
                        errs.append(err)
                        hits += 1 if err <= 0.2 * valid[d] else 0
                    if len(errs) >= TUNE_MIN_EVAL:
                        out.append(((a, wd, ts, g, mx, nb, lv), _mean(errs), hits / len(errs), len(errs)))
        finally:
            self.params = saved
        return out or None

    @staticmethod
    def _variant_label(v: tuple) -> str:
        a, wd, ts, g, mx, nb, lv = v
        parts = []
        if lv > 0:
            parts.append("świeży poziom z ostatnich 7 dni" if lv >= 1 else "częściowo świeży poziom z ostatnich 7 dni")
        if (g, mx, nb) != (0.5, 0.25, 14):
            parts.append("bez korekty błędu" if g <= 0 else f"szybsza korekta błędu ({nb} dni, waga {g:g}, do ±{mx * 100:.0f}%)")
        if a != 0.3:
            parts.append("większa waga ostatnich dni")
        if wd != 0.7:
            parts.append("bez wpływu tego samego dnia tygodnia" if wd <= 0 else "mniejszy wpływ tego samego dnia tygodnia")
        if ts != 1.0:
            parts.append("mocniejsza poprawka temperatury")
        return ", ".join(parts) or "standardowy"

    def _autotune(self, today: date) -> None:
        res = self._backtest(today)
        if not res:
            self.tune = {"at": today.isoformat(), "n": 0, "note": "za mało dni historii (min. 10 dni oceny)"}
            return
        dv = (0.3, 0.7, 1.0, 0.5, 0.25, 14, 0.0)
        default = next((r for r in res if r[0] == dv), None)
        best = min(res, key=lambda r: r[1])
        if default is None:
            return
        use = best if (default[1] - best[1]) >= TUNE_MIN_GAIN * default[1] and best[1] < default[1] else default
        v = use[0]
        self.params = dict(DEFAULT_PARAMS, alpha=v[0], wd_w=v[1], temp_scale=v[2], bias_gain=v[3], bias_max=v[4], bias_days=v[5], lvl_w=v[6])
        self.tune = {"at": today.isoformat(), "n": use[3], "tried": len(res), "variant": self._variant_label(v),
                     "mae": round(use[1], 2), "mae_default": round(default[1], 2),
                     "hit": round(use[2] * 100), "hit_default": round(default[2] * 100)}
        _LOGGER.info("Prognoza zużycia: wariant „%s”, błąd %.2f kWh (standardowy %.2f), trafienia ±20%%: %d%% (std %d%%)",
                     self.tune["variant"], use[1], default[1], use[2] * 100, default[2] * 100)

    def clear_history(self) -> None:
        """Kasuje zebraną historię zużycia; model i prognoza startują od zera (wymagane ≥5 dni)."""
        self.days.clear()
        self.profiles.clear()
        self.forecast_history.clear()
        self.model_history = {"classic": {}, "learned": {}, "mixed": {}}
        self.away = set()
        self._rows_cache = None
        self._models_cache = None
        self.seasonal_factors = {}
        self.params = dict(DEFAULT_PARAMS)
        self.tune = {}
        self._hourly_accum = [0.0] * 24
        self._hourly_cov = [0.0] * 24
        self._hourly_last_sample = None
        self._hourly_sample_date = None
        self._ewma_kw = self._ewma_at = self._ewma_since = None
        self._fit_temperature_coefficients()
        self._schedule_save()

    def _load_from_storage(self, data: dict) -> None:
        integ = self.integrity

        def day_floats(src: Any, what: str, lo: float, hi: float) -> dict[str, float]:
            out: dict[str, float] = {}
            bad = 0
            for k, v in SG.as_dict(src, integ, what, data).items():
                x = SG.num(v, lo, hi)
                if x is None or not SG.is_day(k):
                    bad += 1
                    continue
                out[k] = x
            if bad:
                integ.note(f"{what}: pominięto {bad} niepoprawnych wpisów", data)
            return out

        self.days.update(day_floats(data.get("days"), "zużycie dzienne", 0.0, 3000.0))

        bad = 0
        for k, v in SG.as_dict(data.get("profiles"), integ, "profile godzinowe", data).items():
            vals = [SG.num(x, 0.0) for x in v] if isinstance(v, list) and len(v) == 24 else None
            if not SG.is_day(k) or vals is None or any(x is None for x in vals):
                bad += 1
                continue
            self.profiles[k] = vals          # type: ignore[assignment]
        if bad:
            integ.note(f"profile godzinowe: pominięto {bad} niepoprawnych wpisów", data)

        self.forecast_history.update(day_floats(data.get("forecast_history"), "historia prognoz", 0.0, 3000.0))
        mh = data.get("model_history")
        if isinstance(mh, dict):
            for name in ("classic", "learned", "mixed"):
                self.model_history[name].update(day_floats(mh.get(name), f"historia prognoz modelu {name}", 0.0, 3000.0))
        self.temperatures.update(day_floats(data.get("temperatures"), "temperatury", -90.0, 70.0))
        self.clouds.update(day_floats(data.get("clouds"), "zachmurzenie", 0.0, 100.0))
        self.wind.update(day_floats(data.get("wind"), "wiatr", 0.0, 400.0))
        self.humidity.update(day_floats(data.get("humidity"), "wilgotność", 0.0, 100.0))
        av = data.get("away")
        if isinstance(av, list):
            self.away.update(k for k in av if isinstance(k, str) and SG.is_day(k))

        bad = 0
        for k, v in SG.as_dict(data.get("seasonal_factors"), integ, "współczynniki sezonowe", data).items():
            try:
                m = int(k)
            except (TypeError, ValueError):
                bad += 1
                continue
            x = SG.num(v, 0.05, 20.0)
            if not 1 <= m <= 12 or x is None:
                bad += 1
                continue
            self.seasonal_factors[m] = x
        if bad:
            integ.note(f"współczynniki sezonowe: pominięto {bad} niepoprawnych wpisów", data)

        acc = data.get("hourly_accum")
        if isinstance(acc, dict) and isinstance(acc.get("values"), list) and len(acc["values"]) == 24 and acc.get("date"):
            vals = [SG.num(x, 0.0) for x in acc["values"]]
            cov = acc.get("cov")
            covs = [SG.num(x, 0.0) for x in cov] if isinstance(cov, list) and len(cov) == 24 else None
            try:
                day = date.fromisoformat(str(acc["date"]))
            except ValueError:
                day = None
            if day is None or any(x is None for x in vals) or (covs is not None and any(x is None for x in covs)):
                integ.note("bieżące sumy godzinowe są uszkodzone — zaczynam je od zera", data)
            else:
                self._hourly_accum = vals                       # type: ignore[assignment]
                self._hourly_sample_date = day
                # zapis sprzed 0.6.6 nie znał pokrycia — zakładamy pełne godziny
                self._hourly_cov = covs if covs is not None else [3600.0] * 24   # type: ignore[assignment]
        elif acc is not None and not isinstance(acc, dict):
            integ.note("bieżące sumy godzinowe są uszkodzone — zaczynam je od zera", data)

        for attr, key in (("hdd_coef", "hdd_coef"), ("cdd_coef", "cdd_coef")):
            if data.get(key) is None:
                continue
            x = SG.num(data.get(key), -1000.0, 1000.0)
            if x is None:
                integ.note(f"współczynnik {key} jest niepoprawny — liczę od nowa", data)
            else:
                setattr(self, attr, x)
        pr = data.get("params")
        if pr is not None and not isinstance(pr, dict):
            integ.note("parametry modelu są uszkodzone — wracają domyślne", data)
        elif isinstance(pr, dict):
            for k in DEFAULT_PARAMS:
                if pr.get(k) is None:
                    continue
                x = SG.num(pr.get(k), -1e6, 1e6)
                if x is None:
                    integ.note(f"parametr modelu „{k}” jest niepoprawny — wraca domyślny", data)
                else:
                    self.params[k] = x
        if isinstance(data.get("tune"), dict):
            self.tune = SG.scrub(data["tune"])
            if SG.has_nonfinite(data["tune"]):
                integ.note("w dostrojeniu modelu były wartości nan/inf — usunięto", data)

    def _schedule_save(self) -> None:
        self._store.request_save(
            lambda: {
                "days": self.days,
                "profiles": self.profiles,
                "forecast_history": self.forecast_history,
                "model_history": self.model_history,
                "temperatures": self.temperatures,
                "clouds": self.clouds,
                "wind": self.wind,
                "humidity": self.humidity,
                "away": sorted(self.away),
                "seasonal_factors": {str(k): v for k, v in self.seasonal_factors.items()},
                "hdd_coef": self.hdd_coef,
                "cdd_coef": self.cdd_coef,
                "params": self.params,
                "tune": self.tune,
                "hourly_accum": {
                    "date": self._hourly_sample_date.isoformat() if self._hourly_sample_date else None,
                    "values": self._hourly_accum,
                    "cov": self._hourly_cov,
                },
            },
        )

    async def _async_backfill(self) -> None:
        eid = self._get_eid()
        if not eid:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            now = dt_util.now()
            start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=BACKFILL_DAYS)
            stats = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                dt_util.as_utc(start),
                dt_util.as_utc(now),
                {eid},
                "hour",
                None,
                {"state", "max"},
            )
            rows = stats.get(eid) or []
            series: list[tuple[datetime, float]] = []
            for row in rows:
                raw_start = row.get("start")
                if isinstance(raw_start, (int, float)):
                    ts = raw_start / 1000 if raw_start > 1e11 else raw_start
                    st = datetime.fromtimestamp(ts, tz=timezone.utc)
                elif isinstance(raw_start, datetime):
                    st = raw_start
                else:
                    continue
                val = row.get("max")
                if val is None:
                    val = row.get("state")
                if val is None:
                    continue
                try:
                    series.append((st, float(val)))
                except (TypeError, ValueError):
                    continue
            by_day = day_totals_from_rows(series, now.tzinfo)

            today = now.date().isoformat()
            added = 0
            for day, val in by_day.items():
                if day >= today or day in self.days:
                    continue
                if MIN_VALID_KWH <= val <= MAX_VALID_KWH:
                    self.days[day] = round(val, 2)
                    added += 1
            if added:
                _LOGGER.info("EMS forecast: dociągnięto %d dni historii z rekordera", added)
                self._schedule_save()
        except Exception as err:
            _LOGGER.warning("EMS forecast: backfill nieudany: %s", err)

    async def _async_backfill_profiles(self) -> None:
        """Profil godzinowy z długoterminowych statystyk rekordera (średnia moc na godzinę).

        Bez tego profil zbierał się tylko w pamięci i po każdym restarcie HA zaczynał od zera
        (panel pokazywał wiecznie "1/3 dni")."""
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            now = dt_util.now()
            start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=PROFILE_MAX_DAYS + 2)
            best: dict[str, list[float | None]] = {}
            for eid in ("sensor.bms_load_power", "sensor.inverter_load_power"):
                if not self.hass.states.get(eid):
                    continue
                stats = await get_instance(self.hass).async_add_executor_job(
                    statistics_during_period, self.hass, dt_util.as_utc(start), dt_util.as_utc(now),
                    {eid}, "hour", None, {"mean"},
                )
                by_day: dict[str, list[float | None]] = {}
                for row in stats.get(eid) or []:
                    raw_start = row.get("start")
                    if isinstance(raw_start, (int, float)):
                        ts = raw_start / 1000 if raw_start > 1e11 else raw_start
                        st = datetime.fromtimestamp(ts, tz=timezone.utc)
                    elif isinstance(raw_start, datetime):
                        st = raw_start
                    else:
                        continue
                    mean = row.get("mean")
                    if mean is None or mean < 0:
                        continue
                    loc = dt_util.as_local(st)
                    arr = by_day.setdefault(loc.date().isoformat(), [None] * 24)
                    arr[loc.hour] = float(mean)
                if len(by_day) > len(best):
                    best = by_day
            today = now.date().isoformat()
            added = 0
            for day, arr in best.items():
                if day >= today or day in self.profiles:
                    continue
                if sum(1 for v in arr if v is not None) < 20:
                    continue  # niepełny dzień
                vals = [v if v is not None else 0.0 for v in arr]
                total = sum(vals)
                if total <= 0:
                    continue
                self.profiles[day] = [round(v / total, 4) for v in vals]
                added += 1
            if added:
                _LOGGER.info("EMS forecast: odtworzono %d profili godzinowych z rekordera", added)
                self._schedule_save()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS forecast: backfill profili nieudany: %s", err)

    # ------------------------------------------------------- update (10 s)
    def update(self) -> None:
        if not self._loaded:
            return
        now = dt_util.now()
        today = now.date()
        today_key = today.isoformat()

        # Profil godzinowy próbkujemy niezależnie od dostępności licznika dziennego.
        self._sample_hourly_power(now)
        self._maintenance(now)

        value = self._read_today_value()
        if value is None or value < 0 or value > MAX_VALID_KWH:
            return

        # Licznik dzienny falownika resetuje się o godzinie jego zegara, nie zawsze o północy lokalnej: do resetu
        # pokazuje jeszcze wynik WCZORAJSZY (i dalej rośnie). Taki odczyt dopisujemy do wczoraj, a nie do dziś —
        # inaczej dziś zostaje z wczorajszą wartością (dwa dni z tym samym wynikiem), bo realne zużycie rzadko ją przebija.
        if now.hour < STALE_UNTIL_HOUR and today_key not in self.days:
            ykey = (today - timedelta(days=1)).isoformat()
            yesterday = self.days.get(ykey)
            if yesterday and yesterday > 1.0 and value >= yesterday - DUP_EPS:
                if value > yesterday and value <= MAX_VALID_KWH:
                    self.days[ykey] = round(value, 2)
                    self._schedule_save()
                return

        value = round(value, 2)
        if value > self.days.get(today_key, -1.0):
            self.days[today_key] = value
            self._schedule_save()

        if (now.timestamp() - self._last_weather_fetch) > WEATHER_REFRESH_SEC:
            self._last_weather_fetch = now.timestamp()
            try:
                self.hass.async_create_task(self._async_fetch_weather_forecast())
            except Exception:
                pass

        cutoff_short = (today - timedelta(days=KEEP_DAYS)).isoformat()
        cutoff_long = (today - timedelta(days=KEEP_DAYS_DAILY)).isoformat()
        for attr, cutoff in (("days", cutoff_long), ("temperatures", cutoff_long), ("clouds", cutoff_long), ("wind", cutoff_long), ("humidity", cutoff_long),
                             ("profiles", cutoff_short), ("forecast_history", cutoff_short)):
            d = getattr(self, attr)
            for k in list(d.keys()):
                if k < cutoff:
                    d.pop(k, None)
        self.away = {k for k in self.away if k >= cutoff_long}
        for hist in self.model_history.values():
            for k in list(hist.keys()):
                if k < cutoff_short:
                    hist.pop(k, None)

    def _read_today_value(self) -> float | None:
        eid = self._get_eid()
        if not eid:
            return None
        st = self.hass.states.get(eid)
        if not st or st.state in ("unknown", "unavailable", ""):
            return None
        try:
            return float(st.state)
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------- profil godzinowy
    def _sample_hourly_power(self, now: datetime) -> None:
        today = now.date()

        if self._hourly_sample_date is None:
            self._hourly_sample_date = today
            self._hourly_accum = [0.0] * 24
            self._hourly_cov = [0.0] * 24
            self._hourly_last_sample = None
        elif self._hourly_sample_date < today:
            self._save_daily_profile()
            self._hourly_sample_date = today
            self._hourly_accum = [0.0] * 24
            self._hourly_cov = [0.0] * 24
            self._hourly_last_sample = None

        if self._hourly_last_sample and (now - self._hourly_last_sample).total_seconds() < 30:
            return

        power_eid = self._get_load_power_eid()
        if not power_eid:
            self._hourly_last_sample = now
            return

        st = self.hass.states.get(power_eid)
        if not st or st.state in ("unknown", "unavailable", ""):
            self._hourly_last_sample = now
            return

        try:
            power_w = float(st.state)
        except (TypeError, ValueError):
            self._hourly_last_sample = now
            return

        if power_w < 0 or power_w > 100000:
            self._hourly_last_sample = now
            return

        if self._hourly_last_sample:
            dt_sec = (now - self._hourly_last_sample).total_seconds()
            if 0 < dt_sec < 120:
                self._update_live(power_w / 1000.0, dt_sec, now)
                h = now.hour
                if 0 <= h < 24:
                    self._hourly_accum[h] += power_w * dt_sec / 3600000.0
                    self._hourly_cov[h] += dt_sec

        self._hourly_last_sample = now
        if (now.timestamp() - self._last_accum_save) > 600:
            self._last_accum_save = now.timestamp()
            self._schedule_save()

    def _update_live(self, kw: float, dt_sec: float, now: datetime) -> None:
        """Średnia krocząca zużycia (τ ≈ 15 min): pojedynczy skok (czajnik) ledwo ją rusza, dłuższa zmiana tak."""
        if self._ewma_kw is None or self._ewma_at is None or (now - self._ewma_at).total_seconds() > 300:
            self._ewma_kw, self._ewma_since = kw, now          # przerwa w danych — zaczynamy od nowa
        else:
            a = 1.0 - math.exp(-dt_sec / 900.0)
            self._ewma_kw += a * (kw - self._ewma_kw)
        self._ewma_at = now

    def live_load_kw(self, now: datetime) -> float | None:
        """Bieżące zużycie domu (kW, wygładzone) — tylko gdy mierzymy je ciągle od ≥ 10 min i odczyt jest świeży."""
        if self._ewma_kw is None or self._ewma_at is None or self._ewma_since is None:
            return None
        if (now - self._ewma_at).total_seconds() > 300 or (now - self._ewma_since).total_seconds() < 600:
            return None
        return float(self._ewma_kw)

    def _save_daily_profile(self) -> None:
        if self._hourly_sample_date is None:
            return
        total = sum(self._hourly_accum)
        if total < MIN_VALID_KWH or total > MAX_VALID_KWH:
            return
        expected = self.days.get(self._hourly_sample_date.isoformat())
        if expected and expected > 0:
            ratio = total / expected
            if ratio < 0.6 or ratio > 1.5:
                _LOGGER.debug(
                    "EMS forecast: pomijam profil %s (ratio=%.2f)",
                    self._hourly_sample_date.isoformat(), ratio,
                )
                return
        normalized = [v / total for v in self._hourly_accum]
        s = sum(normalized)
        if s <= 0:
            return
        self.profiles[self._hourly_sample_date.isoformat()] = [round(v / s, 4) for v in normalized]
        self._schedule_save()

    def _get_load_power_eid(self) -> str | None:
        if self._load_power_eid_cache and self.hass.states.get(self._load_power_eid_cache):
            return self._load_power_eid_cache
        for eid in ("sensor.bms_load_power", "sensor.inverter_load_power", "sensor.inverter_load_power_l1"):
            if self.hass.states.get(eid):
                self._load_power_eid_cache = eid
                return eid
        return None

    def _average_profile(self, off_day: bool | None = None) -> list[float] | None:
        """Średni profil godzinowy (udziały 24 godzin, suma 1). off_day=True/False: tylko dni wolne / robocze,
        gdy jest ich co najmniej PROFILE_TYPED_MIN_DAYS — inaczej profil ze wszystkich dni."""
        keys = sorted(self.profiles.keys(), reverse=True)
        recent = keys[:PROFILE_MAX_DAYS]
        if off_day is not None:
            typed = []
            for k in keys:
                try:
                    if self._is_off_day(date.fromisoformat(k)) == off_day:
                        typed.append(k)
                except ValueError:
                    continue
            if len(typed) >= PROFILE_TYPED_MIN_DAYS:
                recent = typed[:PROFILE_MAX_DAYS]
        if len(recent) < PROFILE_MIN_DAYS:
            return None
        avg = [0.0] * 24
        for k in recent:
            prof = self.profiles[k]
            if len(prof) == 24:
                for i in range(24):
                    avg[i] += prof[i]
        total = sum(avg)
        if total <= 0:
            return None
        return [v / total for v in avg]

    def _fraction_of_day_elapsed(self, hour: int) -> float:
        avg = self._average_profile(self._is_off_day(dt_util.now().date()))
        if avg is None:
            return (hour + 0.5) / 24.0
        hour = max(0, min(23, hour))
        return sum(avg[: hour + 1])

    # ----------------------------------------------------------- pogoda
    def _find_weather_eid(self) -> str | None:
        if self._weather_eid and self.hass.states.get(self._weather_eid):
            return self._weather_eid
        try:
            for eid in self.hass.states.async_entity_ids("weather"):
                self._weather_eid = eid
                return eid
        except Exception:
            pass
        return None

    def _extract_forecast(self, res: Any, eid: str) -> list | None:
        if not res:
            return None
        data: Any = res
        if isinstance(data, dict) and "response" in data and isinstance(data["response"], dict):
            data = data["response"]
        if not isinstance(data, dict):
            return None
        if eid in data and isinstance(data[eid], dict):
            fc = data[eid].get("forecast")
            if isinstance(fc, list):
                return fc
        fc = data.get("forecast")
        if isinstance(fc, list):
            return fc
        return None

    async def _async_fetch_weather_forecast(self) -> None:
        weather_eid = self._find_weather_eid()
        if not weather_eid:
            return

        fc: list | None = None
        try:
            res = await self.hass.services.async_call(
                "weather", "get_forecasts",
                {"entity_id": weather_eid, "type": "daily"},
                blocking=True, return_response=True,
            )
            fc = self._extract_forecast(res, weather_eid)
        except Exception:
            pass

        if not fc:
            try:
                res = await self.hass.services.async_call(
                    "weather", "get_forecast",
                    {"entity_id": weather_eid, "type": "daily"},
                    blocking=True, return_response=True,
                )
                fc = self._extract_forecast(res, weather_eid)
            except Exception:
                fc = None

        if not fc:
            st = self.hass.states.get(weather_eid)
            if st and isinstance(st.attributes.get("forecast"), list):
                fc = st.attributes["forecast"]

        if not isinstance(fc, list) or not fc:
            return

        updated = 0
        for day_data in fc[:8]:
            if not isinstance(day_data, dict):
                continue
            dt_str = day_data.get("datetime")
            if not dt_str:
                continue
            try:
                d = dt_util.parse_datetime(str(dt_str))
                if d is None:
                    continue
                d_date = dt_util.as_local(d).date()
            except Exception:
                continue
            temp = day_data.get("temperature")
            templow = day_data.get("templow")
            if temp is None and templow is None:
                continue
            try:
                if temp is not None and templow is not None:
                    avg = (float(temp) + float(templow)) / 2.0
                elif temp is not None:
                    avg = float(temp)
                else:
                    avg = float(templow)
            except (TypeError, ValueError):
                continue
            self.temperatures[d_date.isoformat()] = round(avg, 1)
            for src, dst, hi in (("cloud_coverage", self.clouds, 100.0), ("humidity", self.humidity, 100.0), ("wind_speed", self.wind, 400.0)):
                try:
                    v = day_data.get(src)
                    if v is not None and 0.0 <= float(v) <= hi:
                        dst[d_date.isoformat()] = round(float(v), 0 if src != "wind_speed" else 1)
                except (TypeError, ValueError):
                    pass
            updated += 1
        if updated:
            self._schedule_save()

    # ------------------------------------------ dopasowanie współczynników
    def _fit_temperature_coefficients(self) -> None:
        data: list[tuple[float, float]] = []
        for d_str in self.temperatures:
            if d_str in self.days:
                try:
                    temp = self._eff_temp(date.fromisoformat(d_str))
                except ValueError:
                    continue
                if temp is not None:
                    data.append((temp, self.days[d_str]))
        if len(data) < 14:
            return

        mild = [y for t, y in data if CDD_BASE >= t >= HDD_BASE]
        baseline = _mean(mild) if mild else _mean([y for t, y in data])
        if baseline <= 0:
            return

        winter = [(t, y) for t, y in data if t < HDD_BASE]
        summer = [(t, y) for t, y in data if t > CDD_BASE]

        if len(winter) >= 7:
            hdds = [HDD_BASE - t for t, y in winter]
            ratios = [y / baseline for t, y in winter]
            mean_hdd = _mean(hdds)
            mean_ratio = _mean(ratios)
            if mean_hdd > 0:
                coef = max(0.0, min(0.5, (mean_ratio - 1.0) / mean_hdd))
                self.hdd_coef = coef

        if len(summer) >= 3:
            cdds = [t - CDD_BASE for t, y in summer]
            ratios = [y / baseline for t, y in summer]
            mean_cdd = _mean(cdds)
            mean_ratio = _mean(ratios)
            if mean_cdd > 0:
                coef = max(0.0, min(0.5, (mean_ratio - 1.0) / mean_cdd))
                self.cdd_coef = coef

    def _compute_seasonal_factors(self) -> None:
        month_vals: dict[int, list[float]] = {}
        bad = self.suspects()
        for d_str, val in self.days.items():
            if d_str in bad or not (MIN_VALID_KWH <= val <= MAX_VALID_KWH):
                continue
            try:
                d = date.fromisoformat(d_str)
            except ValueError:
                continue
            month_vals.setdefault(d.month, []).append(val)

        if len(month_vals) < 3:
            return

        overall = _mean([v for vals in month_vals.values() for v in vals])
        if overall <= 0:
            return

        self.seasonal_factors = {
            m: _mean(vals) / overall
            for m, vals in month_vals.items() if len(vals) >= 3
        }

    # ----------------------------------------------------------- historia
    def suspects(self) -> dict[str, str]:
        """Podejrzane dni (patrz suspect_days) — przeliczane tylko po zmianie historii."""
        today = dt_util.now().date()
        sig = (today, len(self.days), round(sum(self.days.values()), 3))
        cached = getattr(self, "_suspect_cache", None)
        if cached and cached[0] == sig:
            return cached[1]
        flags = suspect_days(self.days, today)
        self._suspect_cache = (sig, flags)
        return flags

    def _valid_history_before(self, cutoff: date) -> dict[date, float]:
        out: dict[date, float] = {}
        bad = self.suspects()
        for k, v in self.days.items():
            if k in bad:
                continue
            try:
                d = date.fromisoformat(k)
            except ValueError:
                continue
            if d < cutoff and MIN_VALID_KWH <= v <= MAX_VALID_KWH:
                out[d] = v
        return out

    # ------------------------------------------------------------ prognoza
    def _is_off_day(self, d: date) -> bool:
        """Dzień wolny: weekend lub polskie święto ustawowe."""
        if d.weekday() >= 5:
            return True
        try:
            return d in polish_holidays(d.year)
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _ewma(series: list[float], alpha: float) -> float:
        e = series[0]
        for v in series[1:]:
            e = alpha * v + (1 - alpha) * e
        return e

    def _adaptive_ewma(self, series: list[float]) -> float:
        """EWMA; gdy dwa ostatnie dni odbiegają w tę samą stronę o >25% — szybsza reakcja."""
        base_a = float(self.params.get("alpha", EWMA_ALPHA))
        alpha = base_a
        if len(series) >= 5:
            prior = self._ewma(series[:-2], base_a)
            if prior > 0:
                devs = [(v - prior) / prior for v in series[-2:]]
                if (all(x > 0 for x in devs) or all(x < 0 for x in devs)) and min(abs(x) for x in devs) > PERSIST_THRESHOLD:
                    alpha = max(base_a, float(self.params.get("alpha_fast", EWMA_ALPHA_FAST)))
        return self._ewma(series, alpha)

    def _model_core(self, target: date, today: date) -> float | None:
        """Model bazowy: typ dnia (roboczy / wolny), EWMA adaptacyjny, ten sam dzień tygodnia,
        temperatura i sezon. Bez korekty obciążenia i bez korekty „na żywo”."""
        cutoff = min(target, today)
        window_start = cutoff - timedelta(days=MODEL_WINDOW_DAYS)
        hist = {
            d: v for d, v in self._valid_history_before(cutoff).items()
            if d >= window_start
        }
        if len(hist) < MIN_HISTORY_FOR_FORECAST:
            return None

        off = self._is_off_day(target) or self._is_special_holiday(target)
        typed = {d: v for d, v in hist.items() if self._is_off_day(d) == off}
        if len(typed) < MIN_TYPED_HISTORY:
            typed = dict(hist)   # za mało dni tego typu — model ogólny

        vals = list(typed.values())
        if len(vals) >= 12:   # przy małej próbce filtr wyrzucał prawdziwe, wysokie weekendy
            try:
                med = statistics.median(vals)
                mad = statistics.median([abs(v - med) for v in vals])
                if mad > 0:
                    threshold = MAD_K * 1.4826 * mad
                    # Odrzucamy tylko dni NISKIE (niepełne dane, wyjazd). Wysokich nie wycinamy: zużycie rośnie skokowo (zimno, goście,
                    # pompa ciepła), a po takim skoku świeże, prawdziwe dni były „odstające” względem starej mediany i wypadały z bazy —
                    # stąd weekendy prognozowane na ~7 kWh przy rzeczywistych ~13. Prawdziwe skoki licznika wycina wykrywanie podejrzanych dni.
                    cleaned = {d: v for d, v in typed.items() if (v - med) >= -threshold}
                    if len(cleaned) >= MIN_TYPED_HISTORY:
                        typed = cleaned
            except statistics.StatisticsError:
                pass

        ordered = sorted(typed.keys(), reverse=True)
        recent = [typed[d] for d in ordered[:7]]
        base = self._adaptive_ewma(list(reversed(recent))) if recent else _mean(list(typed.values()))

        same = [
            d for d in ordered
            if d.weekday() == target.weekday()
            and (cutoff - d).days <= SAME_WEEKDAY_RANGE_DAYS
        ][:SAME_WEEKDAY_SAMPLES]

        wd: float | None = None
        wd_spread = 0.0
        if len(same) >= 2:
            weights = [4, 3, 2, 1][: len(same)]
            same_vals = [typed[d] for d in same]
            wd = sum(v * w for v, w in zip(same_vals, weights)) / sum(weights)
            wd_spread = _stdev(same_vals)

        base_spread = _stdev(recent) if len(recent) >= 2 else 0.0

        if wd is not None:
            wd_w = float(self.params.get("wd_w", 0.7))
            w_wd = wd_w if wd_spread <= base_spread else max(0.0, wd_w - 0.2)
            result = w_wd * wd + (1 - w_wd) * base
        else:
            result = base

        # Poprawki temperatury i sezonu WZGLĘDEM dni, z których policzono bazę: ostatnie dni już zawierają
        # zimno / pórę roku, więc mnożenie przez czynnik liczony od „ciepłego” poziomu liczyło je drugi raz
        # (listopad: prognoza zawyżona o kilkadziesiąt procent).
        ref = list(ordered[:7]) + [d for d in same if d not in ordered[:7]]
        result = self._apply_temperature_correction(target, result, ref)
        result = self._apply_seasonal_correction(target, result, ref)
        lv = float(self.params.get("lvl_w", 0.0))
        if lv > 0:
            lvl = self._level_result(target, hist)
            if lvl is not None:
                result = (1.0 - lv) * result + lv * lvl
        return result

    def _level_result(self, target: date, hist: dict[date, float]) -> float | None:
        """Model „poziom × indeks typu dnia”: indeks = średnia dni tego typu / średnia wszystkich dni (okno historii), poziom =
        średnia z ostatnich LEVEL_DAYS dni po zdjęciu indeksu typu. Weekend dostaje więc tak samo świeży poziom jak dzień roboczy."""
        def off(d: date) -> bool:
            return self._is_off_day(d)
        offs = [v for d, v in hist.items() if off(d)]
        works = [v for d, v in hist.items() if not off(d)]
        if len(offs) < 3 or len(works) < 3:
            return None
        m_all = _mean(list(hist.values()))
        if m_all <= 0:
            return None
        idx = {True: _mean(offs) / m_all, False: _mean(works) / m_all}
        if min(idx.values()) <= 0:
            return None
        recent = sorted(hist, reverse=True)[:LEVEL_DAYS]
        if len(recent) < 4:
            return None
        level = _mean([hist[d] / idx[off(d)] for d in recent])
        res = level * idx[self._is_off_day(target) or self._is_special_holiday(target)]
        res = self._apply_temperature_correction(target, res, recent)
        return self._apply_seasonal_correction(target, res, recent)

    def _bias_factor(self, today: date, off: bool | None = None) -> float:
        """Samokorekta: mediana (rzeczywiste / model liczony wstecz) z ostatnich dni, z wagą i sufitem z parametrów
        (domyślnie połowa różnicy, ±25%, 14 dni; samostrojenie może wybrać szybszy wariant)."""
        n_days = int(self.params.get("bias_days", BIAS_DAYS))
        gain = float(self.params.get("bias_gain", BIAS_GAIN))
        mx = float(self.params.get("bias_max", BIAS_MAX - 1.0))
        sig = (today.isoformat(), off, n_days, gain, mx, tuple(
            round(self.days.get((today - timedelta(days=i)).isoformat(), 0.0), 1) for i in range(1, n_days + 1)
        ))
        cached = getattr(self, "_bias_cache", None)
        if cached and cached[0] == sig:
            return cached[1]
        ratios: list[float] = []
        typed_ratios: list[float] = []
        for i in range(1, n_days + 1):
            d = today - timedelta(days=i)
            actual = self.days.get(d.isoformat())
            if not actual or actual < MIN_VALID_KWH or d.isoformat() in self.suspects():
                continue
            pred = self._model_core(d, today)
            if pred and pred > 0:
                ratios.append(actual / pred)
                if off is not None and (self._is_off_day(d) or self._is_special_holiday(d)) == off:
                    typed_ratios.append(actual / pred)
        # Osobna korekta dla dni wolnych / roboczych: wspólna mediana była zdominowana przez dni robocze
        # i przykrywała systematyczny błąd weekendów i świąt.
        if off is not None and len(typed_ratios) >= 3:
            ratios = typed_ratios
        # błąd stale po jednej stronie → pewniejszy, korekta mocniejsza (także bez podziału na dni wolne / robocze: chłodny listopad
        # zaniżał prognozę każdego dnia o 30–45%, a wspólna korekta ze stałym sufitem ±25% nie dochodziła do faktów)
        if len(ratios) >= 3 and (all(r > 1.05 for r in ratios) or (off is not None and len(typed_ratios) >= 3 and all(r < 0.95 for r in ratios))):
            gain = min(1.0, gain + 0.3)
        # Zaniżanie stale w jednym kierunku (każdy z ostatnich dni wyższy niż model) kosztuje najwięcej:
        # sufit ±25% zostawiał np. weekendy zaniżone o kilkadziesiąt procent — tu może sięgnąć do +50%.
        if len(ratios) >= 3 and all(r > 1.05 for r in ratios):
            mx = max(mx, BIAS_MAX_UNDER - 1.0)
        factor = 1.0
        min_samples = 3 if (off is not None and len(typed_ratios) >= 3) else (BIAS_MIN_SAMPLES if n_days >= 14 else 4)
        if len(ratios) >= min_samples and gain > 0:
            med = statistics.median(ratios)
            factor = min(1.0 + mx, max(1.0 - mx, 1.0 + gain * (med - 1.0)))
        self._bias_cache = (sig, round(factor, 4))
        return round(factor, 4)

    # ------------------------------------------------------------- modele zużycia (0.9.6.8)
    def active_model(self, today: date | None = None) -> str:
        """Który model liczy prognozę dla planu: wybór ręczny (przełącznik); „uczący się” tylko, gdy jest gotowy."""
        today = today or dt_util.now().date()
        try:
            if not self.learned.ready(today):
                return "classic"
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: model uczący się: %s", err)
            return "classic"
        if switch_on(self.hass, "load_model_mixed", False):
            return "mixed"
        return "learned" if switch_on(self.hass, "load_model_learned", False) else "classic"

    def predict(self, target: date, today: date, live: bool = True) -> float | None:
        if target == today + timedelta(days=1):
            ov_st = self.hass.states.get(OVERRIDE_EID)
            if ov_st and ov_st.state not in ("unknown", "unavailable", ""):
                try:
                    ov = float(ov_st.state)
                    if ov > 0:
                        return round(ov, 2)
                except (TypeError, ValueError):
                    pass
        return self.predict_model(self.active_model(today), target, today, live)

    def predict_model(self, model: str, target: date, today: date, live: bool = True) -> float | None:
        """Prognoza doby wskazanym modelem („classic” / „learned”); uczący się bez wyniku wraca do klasycznego."""
        if model == "mixed":
            c = self.predict_model("classic", target, today, live)
            l = self.predict_model("learned", target, today, live) if self.learned.ready(today) else None
            if c is None or l is None:
                return c
            w = self._rows(today)[1]
            return round((1.0 - w) * c + w * l, 2)
        clean = clean_forecast(self.hass)
        result: float | None = None
        if model == "learned":
            try:
                result = self.learned.predict(target, today)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: prognoza modelu uczącego się: %s", err)
                result = None
            if result is not None:
                result = float(result)
        if result is None:
            result = self._model_core(target, today)
            if result is None:
                return None
            if target >= today and not clean:
                result *= self._bias_factor(today, self._is_off_day(target) or self._is_special_holiday(target))

        if live and target == today and not clean:
            actual_so_far = self.days.get(today.isoformat())
            if actual_so_far and actual_so_far > 0:
                now = dt_util.now()
                frac_done = self._fraction_of_day_elapsed(now.hour)
                if frac_done and frac_done > 0.1:
                    extrapolated = actual_so_far / frac_done
                    blend = min(0.9, frac_done)
                    result = blend * extrapolated + (1 - blend) * result

        return round(max(0.0, result), 2)

    def _shape(self, d: date | None, model: str | None = None) -> list[float] | None:
        """Udziały godzin doby (suma 1) wg wskazanego (domyślnie aktywnego) modelu; uczący się bez kształtu → profil średni."""
        model = model or self.active_model()
        if model in ("learned", "mixed") and d is not None:
            try:
                sh = self.learned.shape(d)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: kształt godzinowy modelu uczącego się: %s", err)
                sh = None
            if sh:
                return sh
        return self._average_profile(None if d is None else self._is_off_day(d))

    def _rows(self, today: date) -> tuple[list[dict[str, Any]], float]:
        """Wiersze porównania i udział „uczącego się” w mieszance (z ostatnich 14 dni); liczone raz na zmianę danych."""
        key = (today.isoformat(), round(sum(v for k, v in self.days.items() if k < today.isoformat()), 1), len(self.days),
               len(self.temperatures), len(self.clouds), len(self.profiles), len(self.away),
               len(self.model_history["classic"]), len(self.model_history["learned"]), len(self.model_history["mixed"]))
        if self._rows_cache and self._rows_cache[0] == key:
            return self._rows_cache[1], self._rows_cache[2]
        rows = self._model_rows(today)
        w = MD.blend_weight(MD.rows_stats(rows, MD.BLEND_DAYS))
        self._add_mixed(rows, w)
        self._rows_cache = (key, rows, w)
        return rows, w

    def _add_mixed(self, rows: list[dict[str, Any]], w: float) -> None:
        for row in rows:
            c, l = row.get("classic"), row.get("learned")
            val = self.model_history["mixed"].get(row["date"])
            src = "issued"
            if val is None:
                src = "retro"
                val = None if c is None or l is None else round((1.0 - w) * c + w * l, 2)
            row["mixed"] = val
            row["src_b"] = src if val is not None else None
            row["err_b"] = None if val is None else round((float(val) - row["actual"]) / row["actual"] * 100.0, 1)

    def _model_rows(self, today: date, days_back: int = 30) -> list[dict[str, Any]]:
        """Porównanie modeli dzień po dniu (najnowsze pierwsze): prognoza wydana dzień wcześniej, a gdy jej brak — liczona wstecz
        z wiedzy sprzed tego dnia („retro”). Tylko doby z wiarygodną sumą. Dodatkowo model odniesienia „ta sama doba tydzień temu”."""
        rows: list[dict[str, Any]] = []
        bad = self.suspects()
        ready = self.learned.ready(today)
        for i in range(1, days_back + 1):
            d = today - timedelta(days=i)
            key = d.isoformat()
            actual = self.days.get(key)
            if not actual or actual < MIN_VALID_KWH or key in bad:
                continue
            row: dict[str, Any] = {"date": key, "weekday": d.weekday(), "actual": round(actual, 2)}
            for name, tag in (("classic", "c"), ("learned", "l")):
                val = self.model_history[name].get(key)
                src = "issued"
                if val is None:
                    src = "retro"
                    try:
                        if name == "classic":
                            val = self._model_core(d, today)
                        elif ready:
                            val = self.learned.predict(d, today)
                    except Exception as err:  # noqa: BLE001
                        _LOGGER.debug("EMS: porównanie modeli %s: %s", key, err)
                        val = None
                row[name] = None if val is None else round(float(val), 2)
                row[f"src_{tag}"] = src if val is not None else None
                row[f"err_{tag}"] = None if val is None else round((float(val) - actual) / actual * 100.0, 1)
            wk = self.days.get((d - timedelta(days=7)).isoformat())
            row["naive"] = round(wk, 2) if wk and wk >= MIN_VALID_KWH and (d - timedelta(days=7)).isoformat() not in bad else None
            row["err_n"] = None if row["naive"] is None else round((row["naive"] - actual) / actual * 100.0, 1)
            if row["err_c"] is not None and row["err_l"] is not None:
                row["better"] = "classic" if abs(row["err_c"]) < abs(row["err_l"]) else ("learned" if abs(row["err_l"]) < abs(row["err_c"]) else None)
            else:
                row["better"] = None
            errs = [e for e in (row["err_c"], row["err_l"]) if e is not None]
            row["anomaly"] = bool(errs) and all(abs(e) > MD.ANOMALY_PCT for e in errs)
            row["away"] = key in self.away
            rows.append(row)
        return rows

    def models_payload(self, today: date) -> dict[str, Any]:
        """Dane zakładki „Modele”: aktywny model, gotowość, tabela porównania, podsumowania 7/14/30 dni, przedział, wykres godzinowy dziś."""
        now = dt_util.now()
        active = self.active_model(today)
        ready = self.learned.ready(today)
        rows, wmix = self._rows(today)
        days_n = self.learned.days_available(today)
        windows = {str(n): MD.rows_stats(rows, n) for n in MD.WINDOWS}
        tom = today + timedelta(days=1)
        ekey = {"classic": "err_c", "learned": "err_l", "mixed": "err_b"}[active]
        pct = MD.interval_pct([r[ekey] for r in rows[:MD.INTERVAL_DAYS] if r.get(ekey) is not None and not r.get("away")])
        tv = self.model_history[active].get(tom.isoformat())
        if tv is None:
            tv = self.predict_model(active, tom, today, live=False)
        interval = {"pct": pct, "value": tv, "low": None if pct is None or tv is None else round(tv * (1 - pct / 100.0), 1),
                    "high": None if pct is None or tv is None else round(tv * (1 + pct / 100.0), 1)}
        hourly: dict[str, Any] = {"hour": now.hour, "actual": self._hourly_today(now), "classic": None, "learned": None, "mixed": None}
        for name in ("classic", "learned"):
            if name == "learned" and not ready:
                continue
            total = self.model_history[name].get(today.isoformat())
            if total is None:
                total = self.predict_model(name, today, today, live=False)
            sh = self._shape(today, name)
            if total is not None and sh:
                hourly[name] = [round(sh[h] * total, 3) for h in range(24)]
        if hourly["classic"] and hourly["learned"]:
            hourly["mixed"] = [round((1 - wmix) * a + wmix * b, 3) for a, b in zip(hourly["classic"], hourly["learned"])]
        return {
            "active": active, "chosen": active,
            "ready": ready, "days": days_n, "need": MD.MIN_TRAIN,
            "classic_days": len(self._valid_history_before(today)),
            "rows": rows, "windows": windows, "hourly": hourly, "weight": wmix, "interval": interval,
            "away_days": len(self.away),
            "tomorrow": {n: self.model_history[n].get(tom.isoformat()) for n in ("classic", "learned", "mixed")},
        }

    def _record_models(self, today: date, tomorrow: date) -> None:
        """Zapisuje prognozę na jutro wydaną przez każdy model (do uczciwego porównania „wydana dzień wcześniej”)."""
        key = tomorrow.isoformat()
        for name in ("classic", "learned", "mixed"):
            if name != "classic" and not self.learned.ready(today):
                continue
            try:
                v = self.predict_model(name, tomorrow, today, live=False)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: zapis prognozy modelu %s: %s", name, err)
                continue
            if v is not None and self.model_history[name].get(key) != v:
                self.model_history[name][key] = v
                self._schedule_save()

    def _is_special_holiday(self, target: date) -> bool:
        if target != dt_util.now().date():
            return False
        try:
            for eid in self.hass.states.async_entity_ids("binary_sensor"):
                if "workday" in eid.lower():
                    st = self.hass.states.get(eid)
                    if st and st.state in ("on", "off"):
                        return st.state == "off"
        except Exception:
            pass
        return False

    def _eff_temp(self, d: date) -> float | None:
        """Temperatura efektywna: dom magazynuje ciepło, więc zużycie zależy też od poprzednich dni
        (70% dzień + 30% średnia z dwóch poprzednich; bez poprzednich dni — sama temperatura dnia)."""
        t0 = self.temperatures.get(d.isoformat())
        if t0 is None:
            return None
        prev = [self.temperatures.get((d - timedelta(days=i)).isoformat()) for i in (1, 2)]
        prev = [t for t in prev if t is not None]
        if not prev:
            return t0
        return TEMP_LAG_W0 * t0 + (1.0 - TEMP_LAG_W0) * _mean(prev)

    def _temp_factor(self, d: date) -> float | None:
        temp = self._eff_temp(d)
        if temp is None:
            return None
        hdd = max(0.0, HDD_BASE - temp)
        cdd = max(0.0, temp - CDD_BASE)
        k = float(self.params.get("temp_scale", 1.0))
        return 1.0 + k * (self.hdd_coef * hdd + self.cdd_coef * cdd)

    def _apply_temperature_correction(self, target: date, base: float, ref: list[date] | None = None) -> float:
        """Poprawka temperaturowa względem średniego czynnika dni bazowych (ref). Bez temperatur dni bazowych —
        bez poprawki (nie wiadomo, od jakiego poziomu liczyć)."""
        ft = self._temp_factor(target)
        if ft is None:
            return base
        refs = [f for f in (self._temp_factor(d) for d in (ref or [])) if f is not None]
        if not refs:
            return base
        fr = _mean(refs)
        return base * (ft / fr) if fr > 0 else base

    def _apply_seasonal_correction(self, target: date, base: float, ref: list[date] | None = None) -> float:
        """Poprawka sezonowa względem miesięcy dni bazowych — zmienia wynik tylko na przełomie miesięcy / dla dalszych dni."""
        if not self.seasonal_factors:
            return base
        ft = self.seasonal_factors.get(target.month)
        if ft is None:
            return base
        refs = [self.seasonal_factors[d.month] for d in (ref or []) if d.month in self.seasonal_factors]
        if not refs:
            return base
        fr = _mean(refs)
        st = 1.0 + SEASONAL_STRENGTH * (ft - 1.0)
        sr = 1.0 + SEASONAL_STRENGTH * (fr - 1.0)
        return base * (st / sr) if sr > 0 else base

    # --------------------------------------------------------- metryki
    def error_by_type(self, today: date, days_back: int = 28) -> dict[str, Any]:
        """Błąd modelu (bez „na żywo”) liczony wstecz osobno dla dni roboczych i wolnych, z punktami odniesienia:
        „tyle co tydzień temu” i „średnia z 5 ostatnich dni tego typu”. Wynik pokazuje, czy model coś dodaje
        i czy któryś typ dnia jest systematycznie zaniżany. rel = (rzeczywiste − model) / model."""
        sig = (today, len(self.days), round(sum(self.days.values()), 3), len(self.temperatures))
        cached = getattr(self, "_ebt_cache", None)
        if cached and cached[0] == sig:
            return cached[1]
        bad = self.suspects()
        rows: dict[str, list[tuple[float, float, float | None, float | None]]] = {"work": [], "off": []}
        for i in range(1, days_back + 1):
            d = today - timedelta(days=i)
            actual = self.days.get(d.isoformat())
            if not actual or actual < MIN_VALID_KWH or d.isoformat() in bad:
                continue
            pred = self.predict(d, d - timedelta(days=1), live=False)
            if not pred or pred <= 0:
                continue
            off = self._is_off_day(d)
            wk = self.days.get((d - timedelta(days=7)).isoformat())
            if wk is not None and ((d - timedelta(days=7)).isoformat() in bad or wk < MIN_VALID_KWH):
                wk = None
            same = [
                self.days[k.isoformat()] for k in (d - timedelta(days=j) for j in range(1, 40))
                if k.isoformat() in self.days and k.isoformat() not in bad
                and self._is_off_day(k) == off and self.days[k.isoformat()] >= MIN_VALID_KWH
            ][:5]
            rows["off" if off else "work"].append((actual, pred, wk, _mean(same) if len(same) >= 2 else None))
        out: dict[str, Any] = {}
        for typ, lst in rows.items():
            if not lst:
                out[typ] = {"n": 0}
                continue
            rel = [(a - p) / p for a, p, _w, _m in lst]
            wk_e = [abs(a - w) / a for a, _p, w, _m in lst if w]
            mn_e = [abs(a - m) / a for a, _p, _w, m in lst if m]
            out[typ] = {
                "n": len(lst),
                "mape": round(_mean([abs(a - p) / a for a, p, _w, _m in lst]) * 100, 1),
                "bias_pct": round(_mean(rel) * 100, 1),          # ujemne = prognoza zawyżona, dodatnie = zaniżona
                "mape_naive_week": round(_mean(wk_e) * 100, 1) if wk_e else None,
                "mape_naive_type": round(_mean(mn_e) * 100, 1) if mn_e else None,
                "rel": [round(x, 4) for x in rel],
            }
        self._ebt_cache = (sig, out)
        return out

    def safe_factor(self, today: date, target: date) -> float:
        """Mnożnik „bezpiecznej” prognozy zużycia: kwantyl P75 niedoszacowań dla typu dnia celu
        (zaniżone zużycie kosztuje więcej niż zawyżone). 1.0…P_SAFE_MAX; mało danych → 1.05."""
        typ = "off" if (self._is_off_day(target) or self._is_special_holiday(target)) else "work"
        rel = (self.error_by_type(today).get(typ) or {}).get("rel") or []
        if len(rel) < 6:
            return 1.05
        srt = sorted(rel)
        q = srt[min(len(srt) - 1, int(round(P_SAFE_Q * (len(srt) - 1))))]
        return round(min(P_SAFE_MAX, max(1.0, 1.0 + q)), 3)

    def _compute_mape(self, days_back: int = 14) -> float | None:
        errors: list[float] = []
        today = dt_util.now().date()
        for i in range(1, days_back + 1):
            d = today - timedelta(days=i)
            d_str = d.isoformat()
            actual = self.days.get(d_str)
            predicted = self.forecast_history.get(d_str)
            if actual and predicted and actual > 0 and d_str not in self.suspects():
                errors.append(abs(actual - predicted) / actual)
        if not errors:
            return None
        return round(_mean(errors) * 100, 1)

    def _residual_interval(self, forecast: float, today: date) -> dict | None:
        """Przedział z rzeczywistych błędów prognozy (nie z rozrzutu zużycia): 85. percentyl |błędu| z ostatnich 30 dni,
        zastosowany względnie do prognozy. Przy mniej niż 8 dobach — None (zostaje stary sposób)."""
        try:
            rows = self._model_rows(today, 30)
        except Exception:  # noqa: BLE001
            return None
        errs = sorted(abs(r["err_c"]) for r in rows if r.get("err_c") is not None and not r.get("anomaly") and not r.get("away"))
        if len(errs) < 8:
            return None
        q = errs[min(len(errs) - 1, int(round(0.85 * (len(errs) - 1))))] / 100.0
        margin = forecast * q
        return {"low": round(max(0.0, forecast - margin), 2), "high": round(forecast + margin, 2),
                "sigma": round(margin / CONFIDENCE_SIGMA, 2), "basis": "residuals", "n": len(errs)}

    def _confidence_interval(self, forecast: float | None, target: date | None = None) -> dict | None:
        if forecast is None:
            return None
        today = dt_util.now().date()
        window_start = today - timedelta(days=MODEL_WINDOW_DAYS)
        hist = {d: v for d, v in self._valid_history_before(today).items() if d >= window_start}
        if target is not None:
            off = self._is_off_day(target)
            typed = {d: v for d, v in hist.items() if self._is_off_day(d) == off}
            if len(typed) >= 4:
                hist = typed
        res = self._residual_interval(forecast, today)
        if res is not None:
            return res
        if len(hist) < 3:
            return None
        vals = _mad_filter(list(hist.values()))
        sigma = _stdev(vals) if len(vals) >= 2 else 0.0
        margin = CONFIDENCE_SIGMA * sigma
        return {
            "low": round(max(0.0, forecast - margin), 2),
            "high": round(forecast + margin, 2),
            "sigma": round(sigma, 2),
        }

    def _hourly_forecast(self, total_kwh: float | None, d: date | None = None) -> list[float] | None:
        if total_kwh is None:
            return None
        avg = self._shape(d)
        if avg is None:
            return None
        return [round(avg[i] * total_kwh, 2) for i in range(24)]

    def _remaining_today(self, now: datetime, nowcast: float | None, actual: float | None) -> tuple[float | None, list[float | None] | None]:
        """Ile dom zużyje jeszcze DZIŚ (prognoza bieżąca z tempem dnia − zużycie dotychczas) i rozkład na godziny
        wg profilu dnia (None dla godzin minionych; bieżąca godzina proporcjonalnie do pozostałych minut)."""
        if nowcast is None:
            return None, None
        remaining = max(0.0, float(nowcast) - float(actual or 0.0))
        avg = self._shape(now.date())
        if avg is None:
            avg = [1.0 / 24.0] * 24
        w = [0.0] * 24
        for h in range(now.hour, 24):
            w[h] = avg[h] * ((60 - now.minute) / 60.0 if h == now.hour else 1.0)
        tot = sum(w)
        if tot <= 0:
            return round(remaining, 2), None
        return round(remaining, 2), [None if h < now.hour else round(remaining * w[h] / tot, 3) for h in range(24)]

    def _hourly_today(self, now: datetime) -> list[float | None] | None:
        """Zużycie dziś w kWh dla zakończonych godzin; None dla godziny bieżącej, przyszłych
        oraz tych, w których pomiar obejmował <80% czasu (np. restart HA) — żeby nie zaniżać wyniku."""
        if self._hourly_sample_date != now.date():
            return None
        out: list[float | None] = []
        for h in range(24):
            cov = self._hourly_cov[h]
            ok = h < now.hour and cov >= 0.8 * 3600.0
            val = max(0.0, self._hourly_accum[h])
            if cov > 1.5 * 3600.0:      # jesienna zmiana czasu: godzina 02:00 wystąpiła dwa razy → średnia z obu
                val *= 3600.0 / cov
            out.append(round(val, 3) if ok else None)
        return out if any(v is not None for v in out) else None

    # -------------------------------------------------------- publiczny
    def as_dict(self) -> dict[str, Any]:
        today = dt_util.now().date()
        items = []
        for offset, label in ((-1, "Wczoraj"), (0, "Dziś"), (1, "Jutro")):
            d = today + timedelta(days=offset)
            actual = None if offset == 1 else self.days.get(d.isoformat())
            if actual is not None and offset < 0 and d.isoformat() in self.suspects():
                actual = None          # podejrzana suma (duplikat / niepełne dane) nie trafia na wykres „wczoraj”
            item: dict[str, Any] = {
                "date": d.isoformat(),
                "label": label,
                "actual": None if actual is None else round(actual, 2),
            }
            if offset == 1:
                item["forecast"] = self.predict(d, today)
            else:
                # Prognoza „wydana” dzień wcześniej (zapisana jako prognoza na jutro) — stała
                # w ciągu dnia i po północy. Brak wpisu (np. pierwsza doba) → model bez korekty na żywo.
                issued = self.forecast_history.get(d.isoformat())
                item["forecast"] = issued if issued is not None else self.predict(d, today, live=False)
                item["forecast_source"] = "issued" if issued is not None else "model"
                if offset == 0:
                    item["nowcast"] = self.predict(d, today)   # tempo dnia: model + zużycie dotychczas
            items.append(item)

        tomorrow = today + timedelta(days=1)
        split = None
        if self.split_hook is not None:
            try:
                split = self.split_hook(self, tomorrow, today)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS: prognoza z podziałem na urządzenia nieudana: %s", err)
                split = None
            ov_st = self.hass.states.get(OVERRIDE_EID)
            try:
                ov = float(ov_st.state) if ov_st is not None else 0.0
            except (TypeError, ValueError):
                ov = 0.0
            if split and split.get("use") and isinstance(split.get("total"), (int, float)) and not ov > 0:
                items[2]["forecast"] = round(float(split["total"]), 2)
                items[2]["forecast_source"] = "devices"
        tomorrow_fc = items[2]["forecast"]
        if tomorrow_fc is not None:
            key = tomorrow.isoformat()
            if self.forecast_history.get(key) != tomorrow_fc:
                self.forecast_history[key] = tomorrow_fc
                self._schedule_save()

        if switch_on(self.hass, "vacation_mode", False) and today.isoformat() not in self.away:
            self.away.add(today.isoformat())
            self._schedule_save()
        self._record_models(today, tomorrow)

        rem_kwh, rem_h = self._remaining_today(dt_util.now(), items[1].get("nowcast"), items[1].get("actual"))

        forecast_7d = []
        for i in range(1, 8):
            d = today + timedelta(days=i)
            forecast_7d.append({
                "date": d.isoformat(),
                "forecast": self.predict(d, today),
            })

        history_14d = []
        for i in range(1, 15):
            d = today - timedelta(days=i)
            key = d.isoformat()
            actual = self.days.get(key)
            issued = self.forecast_history.get(key)
            try:
                from .holidays_pl import polish_holidays
                hol = polish_holidays(d.year).get(d)
            except Exception:  # noqa: BLE001
                hol = None
            history_14d.append({
                "date": key,
                "weekday": d.weekday(),
                "holiday": hol,
                "actual": None if actual is None else round(actual, 2),
                "suspect": self.suspects().get(key),      # "duplicate" | "partial" | None
                "issued": issued,
                "model": self.predict(d, today, live=False),
                "temp": self.temperatures.get(key),
            })

        return {
            "days": items,
            "history_14d": history_14d,
            "tomorrow_forecast": tomorrow_fc,
            "history_days": len(self._valid_history_before(today)),
            "history_needed": MIN_HISTORY_FOR_FORECAST,
            "forecast_7d": forecast_7d,
            "mape_14d": self._compute_mape(),
            "confidence_interval": self._confidence_interval(tomorrow_fc, tomorrow),
            "forecast_bias": self._bias_factor(today),
            "models": self.models_payload(today),
            "error_by_type": {k: {kk: vv for kk, vv in v.items() if kk != "rel"} for k, v in self.error_by_type(today).items()},
            "tomorrow_forecast_safe": None if tomorrow_fc is None else round(tomorrow_fc * self.safe_factor(today, tomorrow), 2),
            "safe_factor": self.safe_factor(today, tomorrow),
            "forecast_split": split,
            "hourly_forecast": self._hourly_forecast(tomorrow_fc, tomorrow),
            "hourly_forecast_today": self._hourly_forecast(items[1]["forecast"], today),   # profil × prognoza wydana na dziś
            "remaining_today": rem_kwh,                 # ile jeszcze dziś (prognoza bieżąca − zużycie dotychczas)
            "hourly_remaining_today": rem_h,            # to samo na godziny (planer: godziny do północy)
            "hourly_today": self._hourly_today(dt_util.now()),
            "hourly_today_hour": dt_util.now().hour,
            "temperature_correction": {
                "hdd_coef": round(self.hdd_coef, 4),
                "cdd_coef": round(self.cdd_coef, 4),
                "days_with_temp": len(self.temperatures),
            },
            "seasonal_factors": {str(k): round(v, 3) for k, v in self.seasonal_factors.items()},
            "profiles_days": len(self.profiles),
            "tuning": dict(self.tune),
        }