"""Korekta prognozy PV na dzień +h: jeden mnożnik dnia wybrany próbą wstecz (czyste funkcje, bez Home Assistanta).

Zimą prognoza zawodzi na dwa sposoby naraz: jest stale zawyżona (niskie słońce, cień, śnieg) i słabo odróżnia dni, zwłaszcza dalsze.
Sam mnożnik naprawia tylko to pierwsze. Dlatego kandydatami są też mieszanki: część prognozy, część typowej produkcji z ostatnich dni.
Każdy kandydat dostaje wyłącznie to, co było wiadome w chwili wydania prognozy: dla dnia sprzed `age` dni i prognozy na h dni do przodu
wykonanie znamy tylko z dni starszych niż age + h. Wygrywa najmniejszy błąd ważony (Σ|błąd| / Σ wykonanie), a surowa prognoza ma pierwszeństwo,
gdy zysk jest mały."""
from __future__ import annotations

import math
from typing import Iterable

Pair = tuple[int, float, float]          # wiek dnia (1 = wczoraj), prognoza, wykonanie; od najnowszego

MIN_DAYS = 5                # tyle znanych dni potrzebuje mnożnik
MIN_EVAL = 6                # tyle sprawdzonych dni potrzebuje wybór kandydata
MIN_GAIN = 0.05             # o tyle kandydat musi być lepszy od surowej prognozy
LO, HI = 0.4, 1.4           # granice samego mnożnika (zysk/strata wobec prognozy); mieszanka może wyjść poza nie
MIX_LO, MIX_HI = 0.25, 3.0
CLIM_DAYS = 10
OWN_DAYS = 12               # od tylu dni dany horyzont uczy się sam, bez podpórki z innych
SIMPLE = 0.03               # bardziej złożony sposób musi wygrać ze zwykłym mnożnikiem przynajmniej o tyle
FADE = 0.95                 # waga dnia maleje o 5% na dobę
KINDS: tuple[tuple[str, float], ...] = (("raw", 1.0), ("factor", 1.0), ("level", 1.0), ("mix", 0.75), ("mix", 0.5), ("mix", 0.25))


def wmedian(items: Iterable[tuple[float, float]]) -> float | None:
    """Mediana ważona: najmniejsza suma błędów bezwzględnych."""
    xs = sorted((v, w) for v, w in items if w > 0)
    half = sum(w for _v, w in xs) / 2.0
    acc = 0.0
    for v, w in xs:
        acc += w
        if acc >= half:
            return v
    return None


def factor(pairs: dict[int, list[Pair]], h: int, known: int, near: float | None = None) -> float | None:
    """Mnożnik minimalizujący Σ|f·k − a|. Inne horyzonty też uczą (ten sam dach, to samo słońce), tylko słabiej.
    `near`: dni z podobną prognozą ważą więcej (pochmurny dzień myli się inaczej niż słoneczny)."""
    own: list[tuple[float, float]] = []
    pool: list[tuple[float, float]] = []
    days = set()
    for hh, rows in pairs.items():
        for age, f, a in rows:
            if age > known and f > 0:
                like = math.exp(-abs(math.log(f / near)) / 0.4) if near else 1.0
                w = f * like * FADE ** (age - known)
                if hh == h:
                    own.append((a / f, w))
                else:
                    pool.append((a / f, w / (1 + abs(hh - h)) ** 2))
                days.add(age)
    if len(days) < MIN_DAYS:
        return None
    k, k_own = wmedian(pool), wmedian(own)
    if k is None:
        k = k_own
    elif k_own is not None:                     # krótki szereg dalekiego dnia to szum: ciągnie go ogólny błąd prognozy
        share = min(1.0, len(own) / OWN_DAYS)
        k = share * k_own + (1.0 - share) * k
    w = min(1.0, len(days) / 10.0)
    return min(HI, max(LO, 1.0 + (k - 1.0) * w))


def typical(pairs: dict[int, list[Pair]], known: int) -> float | None:
    """Typowa produkcja z ostatnich znanych dni."""
    act: dict[int, float] = {}
    for rows in pairs.values():
        for age, _f, a in rows:
            if known < age <= known + CLIM_DAYS + 4:
                act[age] = a
    xs = [(act[k], FADE ** (k - known)) for k in sorted(act)[:CLIM_DAYS]]
    return wmedian(xs) if len(xs) >= MIN_DAYS else None


def predict(pairs: dict[int, list[Pair]], h: int, known: int, f: float, kind: tuple[str, float]) -> float | None:
    if kind[0] == "raw":
        return f
    k = factor(pairs, h, known, f if kind[0] == "level" and f > 0 else None)
    if k is None:
        return None
    if kind[0] in ("factor", "level"):
        return f * k
    c = typical(pairs, known)
    return None if c is None else min(MIX_HI * f, max(MIX_LO * f, kind[1] * f * k + (1.0 - kind[1]) * c))


def _pick(errs: dict[tuple[str, float], list[float]], base: float) -> tuple[str, float]:
    """Najlepszy kandydat z dotychczasowych prób; za mało prób → sam mnożnik (jak przy starcie)."""
    n = len(errs[KINDS[0]])
    if n < MIN_EVAL or base <= 0:
        return KINDS[1]
    score = {k: sum(v) / base for k, v in errs.items() if len(v) == n}
    best = min(score, key=lambda k: score[k])
    if score[best] >= (1.0 - SIMPLE) * score[KINDS[1]] - 1e-9:
        best = KINDS[1]
    return best if score[best] < (1.0 - MIN_GAIN) * score[KINDS[0]] else KINDS[0]


def backtest(pairs: dict[int, list[Pair]], h: int) -> dict:
    """Próba wstecz dla horyzontu h. Kandydat na każdy dzień jest wybierany tylko z prób z dni wcześniejszych, więc błąd „po korekcie” jest uczciwy."""
    errs: dict[tuple[str, float], list[float]] = {k: [] for k in KINDS}
    seen: list[tuple[int, dict[tuple[str, float], float], float]] = []
    raw = adj = act = 0.0
    n = 0
    for age, f, a in sorted(pairs.get(h) or [], reverse=True):           # od najstarszego
        preds = {k: predict(pairs, h, age + h, f, k) for k in KINDS}
        if any(v is None for v in preds.values()):
            continue
        old = [(e, aa) for ag, e, aa in seen if ag > age + h]
        kind = _pick({k: [e[k] for e, _aa in old] for k in KINDS}, sum(aa for _e, aa in old))
        raw += abs(f - a)
        adj += abs(preds[kind] - a)
        act += a
        n += 1
        row = {k: abs(v - a) for k, v in preds.items()}
        seen.append((age, row, a))
        for k in KINDS:
            errs[k].append(row[k])
    out = {"n": n, "kind": _pick(errs, act)}
    fs = [f for _a, f, _x in pairs.get(h) or []]
    if fs and max(fs) - min(fs) < 0.2 * sum(fs) / len(fs):        # prognoza stale taka sama: nie da się ocenić, czy odróżnia dni
        out["kind"] = KINDS[1]
    if n >= MIN_EVAL and act > 0:
        out["raw"], out["adj"] = round(100.0 * raw / act, 1), round(100.0 * adj / act, 1)
    return out


def day_factor(pairs: dict[int, list[Pair]], h: int, f: float | None, kind: tuple[str, float]) -> float | None:
    """Mnożnik dla prognozy wydawanej teraz (znane są wszystkie dni od wczoraj). None = za mało danych."""
    if kind[0] == "raw":
        return 1.0
    if not f or f <= 0:
        return factor(pairs, h, 0)
    p = predict(pairs, h, 0, f, kind)
    return None if p is None else p / f
