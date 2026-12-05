"""Model zużycia „Uczący się” (obok klasycznego) i porównanie obu modeli (0.9.6.8).

Uczący się model to mała regresja grzbietowa (ridge) liczona własnym kodem — bez bibliotek, więc działa na każdym HA:
- suma dobowa: stała, dzień wolny, zimno (HDD), ciepło (CDD), poziom z ostatnich 7 dni (okno z przerwą 2 dób, jak przy prognozie na jutro);
- kształt godzinowy: osobna mała regresja dla każdej godziny (stała, dzień wolny, zimno) na udziałach z historii profili.

Czysta część (bez HA): `solve`, `ridge_fit`, `window_stats`, `rows_stats`. Klasa `LearnedLoad` czyta dane z `LoadForecaster`."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

MIN_TRAIN = 14               # tyle dni uczących minimum, żeby model był „gotowy”
FULL_TRAIN = 21              # od tylu dni regularyzacja jest pełna; poniżej rośnie (model ostrożniejszy, płynny start)
LAG_FROM, LAG_TO = 8, 2      # poziom z dób [d-8 … d-2]
LAG_MIN_DAYS = 4             # tyle dób z okna poziomu musi być znanych
RIDGE_DAILY = 0.5
RIDGE_SHAPE = 0.05
HDD_BASE, CDD_BASE = 18.0, 22.0
HALF_LIFE_DAYS = 60.0       # waga dnia uczącego maleje o połowę co tyle dni (świeże dni liczą się bardziej)
ANOMALY_PCT = 40.0           # doba odstająca od modelu o więcej niż tyle % jest anomalią (nie uczy modelu)
BLEND_DAYS = 14             # z tylu ostatnich dni liczone są wagi modelu mieszanego
INTERVAL_DAYS = 28          # z tylu ostatnich dni liczony jest przedział niepewności
INTERVAL_Q = 0.8
MIN_CLOUD_DAYS = 14         # tyle dni z zachmurzeniem trzeba mieć, żeby zachmurzenie weszło do modelu
MIN_SHAPE_DAYS = 7           # tyle profili godzinowych minimum na kształt z regresji
WINDOWS = (7, 14, 30)
NAMES = {"classic": "Klasyczny", "learned": "Uczący się", "mixed": "Mieszany"}


# ------------------------------------------------------------------ czysta część
def solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Rozwiązuje a·x = b eliminacją Gaussa z wyborem elementu głównego; None dla macierzy osobliwej."""
    n = len(b)
    m = [list(a[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            if f:
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))
        x[i] = s / m[i][i]
    return x


def ridge_fit(xs: list[list[float]], ys: list[float], lam: float, ws: list[float] | None = None) -> list[float] | None:
    """Regresja grzbietowa (opcjonalnie ważona); pierwsza kolumna to stała (nie jest karana)."""
    if not xs or len(xs) != len(ys):
        return None
    k = len(xs[0])
    ata = [[0.0] * k for _ in range(k)]
    atb = [0.0] * k
    for n, (row, y) in enumerate(zip(xs, ys)):
        wt = 1.0 if ws is None else ws[n]
        for i in range(k):
            ri = row[i] * wt
            if ri == 0.0:
                continue
            atb[i] += ri * y
            for j in range(k):
                ata[i][j] += ri * row[j]
    for i in range(1, k):
        ata[i][i] += lam
    return solve(ata, atb)


def _dot(w: list[float], x: list[float]) -> float:
    return sum(a * b for a, b in zip(w, x))


def rows_stats(rows: list[dict], n: int) -> dict[str, Any]:
    """Podsumowanie n ostatnich dni (rows: najnowsze pierwsze) dla pól err_c / err_l (błąd względny w %, ze znakiem);
    dodatkowo średni błąd modelu odniesienia „tydzień temu” (err_n) i mieszanego (err_b), gdy są."""
    use = [r for r in rows if r.get("err_c") is not None and r.get("err_l") is not None and not r.get("away")][:n]
    if not use:
        return {"n": 0, "mape_c": None, "mape_l": None, "mape_n": None, "mape_b": None,
                "wins_c": 0, "wins_l": 0, "bias_c": None, "bias_l": None}

    def mape(key: str) -> float | None:
        v = [abs(r[key]) for r in use if r.get(key) is not None]
        return round(sum(v) / len(v), 1) if v else None
    return {
        "n": len(use),
        "mape_c": mape("err_c"), "mape_l": mape("err_l"), "mape_n": mape("err_n"), "mape_b": mape("err_b"),
        "wins_c": sum(1 for r in use if abs(r["err_c"]) < abs(r["err_l"])),
        "wins_l": sum(1 for r in use if abs(r["err_l"]) < abs(r["err_c"])),
        "bias_c": round(sum(r["err_c"] for r in use) / len(use), 1),
        "bias_l": round(sum(r["err_l"] for r in use) / len(use), 1),
    }


def blend_weight(stats: dict[str, Any]) -> float:
    """Udział modelu „uczący się” w mieszance: odwrotnie proporcjonalny do średniego błędu; bez danych 0,5; w granicach 0,2–0,8."""
    if not stats or stats.get("n", 0) < 5 or not stats.get("mape_c") or not stats.get("mape_l"):
        return 0.5
    a, b = 1.0 / float(stats["mape_c"]), 1.0 / float(stats["mape_l"])
    return round(min(0.8, max(0.2, b / (a + b))), 3)


def interval_pct(errs: list[float], q: float = INTERVAL_Q, min_n: int = 7) -> float | None:
    """Połowa szerokości przedziału (w %) z wartości bezwzględnych ostatnich błędów: kwantyl q; za mało dni → None."""
    v = sorted(abs(e) for e in errs if e is not None)
    if len(v) < min_n:
        return None
    k = min(len(v) - 1, max(0, int(math.ceil(q * len(v))) - 1))
    return round(v[k], 1)


# ------------------------------------------------------------------ model uczący się
class LearnedLoad:
    """Dane (sumy dobowe, temperatury, profile godzinowe, typ dnia) bierze z `LoadForecaster` (`lf`)."""

    def __init__(self, lf) -> None:
        self.lf = lf
        self._fit_cache: dict[str, tuple] = {}
        self._shape_cache: dict[str, Any] = {}
        self._sig: tuple | None = None
        self._hist_cache: dict[date, float] | None = None

    # --- cechy
    def _hist(self) -> dict[date, float]:
        self._check()
        if self._hist_cache is None:
            away = getattr(self.lf, "away", ())
            self._hist_cache = {d: v for d, v in self.lf._valid_history_before(date.max).items()   # noqa: SLF001
                                if d.isoformat() not in away}     # doby, gdy nikogo nie było (tryb urlopowy), nie uczą modelu
        return self._hist_cache

    def _level(self, hist: dict[date, float], d: date) -> float | None:
        vals = [hist[d - timedelta(days=i)] for i in range(LAG_TO, LAG_FROM + 1) if (d - timedelta(days=i)) in hist]
        if len(vals) < LAG_MIN_DAYS:
            return None
        return sum(vals) / len(vals)

    def _temp(self, d: date) -> float | None:
        return self.lf._eff_temp(d)  # noqa: SLF001

    def _weekly(self, hist: dict[date, float], d: date, level: float) -> tuple[float, float]:
        """Ta sama doba tygodnia: sprzed tygodnia i średnia z (do) 4 ostatnich takich dób; brak → poziom."""
        vals = [hist[d - timedelta(days=7 * k)] for k in (1, 2, 3, 4) if (d - timedelta(days=7 * k)) in hist]
        l7 = hist.get(d - timedelta(days=7), level)
        return l7, (sum(vals) / len(vals) if len(vals) >= 2 else level)

    def _cloud(self, d: date) -> float | None:
        return self.lf.clouds.get(d.isoformat())

    def _x(self, d: date, level: float, ctx: tuple[float, float, bool], wk: tuple[float, float] | None = None) -> list[float]:
        tmean, cmean, use_cloud = ctx
        t = self._temp(d)
        t = tmean if t is None else t
        off = 1.0 if (self.lf._is_off_day(d) or self.lf._is_special_holiday(d)) else 0.0  # noqa: SLF001
        c = self._cloud(d)
        cl = ((cmean if c is None else c) - cmean) / 100.0 if use_cloud else 0.0     # odchylenie zachmurzenia od średniej
        return [1.0, off, max(0.0, HDD_BASE - t) / 10.0, max(0.0, t - CDD_BASE) / 10.0, level / 10.0, cl,
                (wk[0] if wk else level) / 10.0, (wk[1] if wk else level) / 10.0]

    def _signature(self) -> tuple:
        lf = self.lf
        return (len(lf.days), round(sum(lf.days.values()), 1), len(lf.temperatures), len(lf.clouds), len(lf.profiles))

    def _check(self) -> None:
        sig = self._signature()
        if sig != self._sig:
            self._sig = sig
            self._fit_cache.clear()
            self._shape_cache.clear()
            self._hist_cache = None

    # --- uczenie
    def fit(self, upto: date) -> tuple[list[float], int, float] | None:
        """Wagi regresji dobowej uczone na dobach <= `upto` (każda doba z jej własnymi cechami); (wagi, liczba dób, średni błąd uczący)."""
        self._check()
        key = upto.isoformat()
        if key in self._fit_cache:
            return self._fit_cache[key]
        hist = {d: v for d, v in self._hist().items() if d <= upto}
        temps = [t for t in (self._temp(d) for d in hist) if t is not None]
        tmean = sum(temps) / len(temps) if temps else 10.0
        clouds = [c for c in (self._cloud(d) for d in hist) if c is not None]
        use_cloud = len(clouds) >= MIN_CLOUD_DAYS
        ctx = (tmean, sum(clouds) / len(clouds) if clouds else 50.0, use_cloud)
        xs, ys, ws = [], [], []
        for d, v in sorted(hist.items()):
            lv = self._level(hist, d)
            if lv is None:
                continue
            xs.append(self._x(d, lv, ctx, self._weekly(hist, d, lv)))
            ys.append(v)
            ws.append(0.5 ** (max(0, (upto - d).days) / HALF_LIFE_DAYS))
        res = None
        if len(xs) >= MIN_TRAIN:
            ramp = 1.0 + 3.0 * max(0.0, (FULL_TRAIN - len(xs)) / max(1.0, FULL_TRAIN - MIN_TRAIN))   # 14 dób: 4× mocniejsza regularyzacja
            w = ridge_fit(xs, ys, RIDGE_DAILY * ramp, ws)
            if w is not None:
                # jedno odporne przejście: doby odstające o >40% (anomalie) nie uczą modelu
                keep = [i for i, (x, y) in enumerate(zip(xs, ys)) if y <= 0 or abs(_dot(w, x) - y) <= y * ANOMALY_PCT / 100.0]
                if MIN_TRAIN <= len(keep) < len(xs):
                    w2 = ridge_fit([xs[i] for i in keep], [ys[i] for i in keep], RIDGE_DAILY * ramp, [ws[i] for i in keep])
                    if w2 is not None:
                        w, xs, ys = w2, [xs[i] for i in keep], [ys[i] for i in keep]
                err = sum(abs(_dot(w, x) - y) for x, y in zip(xs, ys)) / len(xs)
                res = (w, len(xs), err, ctx)
        self._fit_cache[key] = res
        return res

    def days_available(self, today: date) -> int:
        f = self.fit(today - timedelta(days=1))
        if f:
            return f[1]
        h = self._hist()
        return sum(1 for d in h if d < today and self._level(h, d) is not None)

    def ready(self, today: date) -> bool:
        return self.fit(today - timedelta(days=1)) is not None

    def predict(self, target: date, today: date) -> float | None:
        """Prognoza doby `target` przy wiedzy z dnia `today` (do wczoraj włącznie); dla dni minionych — wiedza sprzed tego dnia."""
        known_to = min(today - timedelta(days=1), target - timedelta(days=2))
        f = self.fit(known_to)
        if f is None:
            return None
        w, _n, _err, ctx = f
        hist = {d: v for d, v in self._hist().items() if d <= known_to}
        lv = self._level({**hist}, target)
        if lv is None:
            return None
        y = _dot(w, self._x(target, lv, ctx, self._weekly(hist, target, lv)))
        lo, hi = 0.4 * lv, 2.5 * lv
        return round(max(lo, min(hi, y)), 2)

    # --- kształt godzinowy
    def shape(self, target: date) -> list[float] | None:
        """24 udziały doby (suma 1) z regresji na profilach godzinowych; None, gdy za mało profili."""
        self._check()
        key = target.isoformat()
        if key in self._shape_cache:
            return self._shape_cache[key]
        lf = self.lf
        days = []
        for k, prof in lf.profiles.items():
            try:
                d = date.fromisoformat(k)
            except ValueError:
                continue
            if len(prof) == 24 and d < target:
                days.append((d, prof))
        out = None
        if len(days) >= MIN_SHAPE_DAYS:
            temps = [t for t in (self._temp(d) for d, _ in days) if t is not None]
            tmean = sum(temps) / len(temps) if temps else 10.0

            def feats(d: date) -> list[float]:
                t = self._temp(d)
                t = tmean if t is None else t
                off = 1.0 if (lf._is_off_day(d) or lf._is_special_holiday(d)) else 0.0  # noqa: SLF001
                hdd = max(0.0, HDD_BASE - t) / 10.0
                return [1.0, off, hdd, max(0.0, t - CDD_BASE) / 10.0, off * hdd]     # dzień wolny zimą ma inny rytm niż latem

            xs = [feats(d) for d, _ in days]
            ws = [0.5 ** (max(0, (target - d).days) / HALF_LIFE_DAYS) for d, _ in days]
            xt = feats(target)
            shares = []
            for h in range(24):
                w = ridge_fit(xs, [p[h] for _, p in days], RIDGE_SHAPE, ws)
                shares.append(max(0.001, _dot(w, xt)) if w is not None else None)
            if all(s is not None for s in shares):
                tot = sum(shares)
                out = [s / tot for s in shares]
        self._shape_cache[key] = out
        return out
