"""Test sterowania falownikiem (3): bezpieczny zapis i odczyt zwrotny przez cały łańcuch HA → falownik → encja.

Zmieniamy „maksymalny prąd ładowania baterii” o jeden krok (±1 A w dozwolonym zakresie), czekamy, aż encja pokaże nową
wartość, i zawsze przywracamy poprzednią. To sprawdza, że komendy EMS naprawdę docierają do falownika — bez
przełączania trybów pracy i bez wpływu na sprzedaż czy ładowanie z sieci.

Falownik innej marki (z mapy) nie ma czego zmienić „o jeden krok”, więc test wydaje mu po kolei prawdziwe polecenia z małą mocą
(sprzedaż, wstrzymanie, blokada ładowania, ładowanie z sieci) i patrzy na moc baterii, a nie na to, czy rejestr przyjął wartość.
Sprzedaż idzie przed ładowaniem, żeby energia z sieci nigdy nie trafiła z powrotem do sieci. Działa też w trybie próbnym."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from homeassistant.util import dt as dt_util

from . import brands
from .helpers import number_value, state_str

WAIT_S = 30.0
POLL_S = 1.0
TOL = 0.06


def _fnum(st) -> float | None:
    try:
        return float(st.state)
    except (AttributeError, TypeError, ValueError):
        return None


def _entity(rt) -> str | None:
    brand = rt.brand()
    if brand == brands.DEYE:
        return rt.eid("charge_current")
    if brand == brands.SOFAR_HYBRID:
        return brands.role_eid(rt.hass, rt.cfg, brand, "charge_current")
    return None


async def _wait_for(rt, eid: str, value: float, sleep=asyncio.sleep) -> float | None:
    """Sekundy do chwili, gdy encja pokaże `value`; None = nie doczekano się."""
    t0 = time.monotonic()
    while time.monotonic() - t0 <= WAIT_S:
        v = _fnum(rt.hass.states.get(eid))
        if v is not None and abs(v - value) <= TOL:
            return round(time.monotonic() - t0, 1)
        await sleep(POLL_S)
    return None


MAP_POLL_S = 5.0
MAP_WAIT_S = 90.0
MAP_CHARGE_WAIT_S = 240.0        # Huawei i Solis potrafią zacząć ładowanie z sieci dopiero po kilku minutach
MAP_SETTLE_S = 20.0              # wcześniej odczyt może być jeszcze sprzed polecenia
MAP_MOVE_W = 300.0               # tyle bateria ma co najmniej oddawać / brać, żeby uznać polecenie za wykonane
MAP_STILL_W = 150.0              # tyle najwyżej, gdy ma stać
MAP_TEST_W = 1500.0


def _flows(rt) -> dict[str, float] | None:
    """Moce [W]: charge (+ ładuje, − oddaje), load, pv, grid; None, gdy brakuje odczytu baterii."""
    d = rt.coordinator.data or {}
    bp = d.get("battery_power")
    if not isinstance(bp, (int, float)) or "battery_power" in (d.get("stale_sources") or ()):
        return None
    sign = 1 if int(rt.battery_sign()["sign"]) >= 0 else -1
    num = lambda k: float(d[k]) if isinstance(d.get(k), (int, float)) else 0.0  # noqa: E731
    return {"charge": float(bp) * sign, "load": num("load_power"), "pv": num("pv_power"), "grid": num("grid_power")}


def _kw(w: float) -> str:
    return f"{abs(w) / 1000.0:.1f}".replace(".", ",") + " kW"


async def run_map(rt, sleep=asyncio.sleep) -> dict[str, Any]:
    """Test falownika z mapy: kilka minut, wynik krok po kroku w rt.state["control_test"]."""
    hass = rt.hass
    label = brands.label(hass, rt.cfg, brands.MAPPED)
    res: dict[str, Any] = {"ts": dt_util.now().isoformat(), "ok": None, "running": True, "entity": None, "detail": "Test trwa…", "steps": [], "label": label}

    def publish() -> None:
        rt.state["control_test"] = {**res, "steps": [dict(s) for s in res["steps"]]}
        try:
            rt._save_state()  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass

    def done(detail: str, ok: bool = False) -> dict[str, Any]:
        res.update({"ok": ok, "running": False, "detail": detail})
        publish()
        rt.log.add("command", f"Test sterowania falownikiem ({label}): {detail}", "ok" if ok else "error")
        return res

    def step(name: str, ok: bool | None, text: str) -> None:
        res["steps"].append({"name": name, "ok": ok, "text": text})
        publish()

    if rt.map_test:
        return rt.state.get("control_test") or res
    m = brands.map_mode(hass, rt.cfg)
    power = brands.role_eid(hass, rt.cfg, brands.MAPPED, "power")
    if m is None or not power:
        return done("nie widzę encji sterujących falownika")
    mode_eid, mode = m
    res["entity"] = mode_eid
    off_grid = brands.no_export(hass, rt.cfg)
    names = {k: brands.pick(hass, mode_eid, k) for k in ("auto", "import_ac", "export_ac", "discharge_pv", "hold")}
    if mode is None:
        return done("falownik nie podaje teraz trybu pracy, sprawdź połączenie")
    if mode != names["auto"]:
        return done(f"falownik wykonuje teraz polecenie „{mode}”. Uruchom test, gdy pracuje normalnie")
    flows, soc = _flows(rt), rt.soc()
    if flows is None or soc is None:
        return done("brak odczytu mocy albo naładowania baterii, więc nie da się ocenić wyniku")
    limit = _fnum(type("S", (), {"state": (hass.states.get(power).attributes or {}).get("max")})()) or 10000.0
    floor = float((getattr(rt, "_plan", None) or {}).get("inverter_floor") or 0.0)
    gen = rt._cmd_gen  # noqa: SLF001
    rt.map_test = True

    class Stop(Exception):
        """Inne polecenie EMS przejęło falownik albo zapis się nie udał."""

    async def send(kind: str, watts: float | None = None) -> None:
        async with rt._lock:  # noqa: SLF001
            if rt._cmd_gen != gen:  # noqa: SLF001
                raise Stop("przerwany, bo EMS wydał w tym czasie inne polecenie")
            try:
                if watts is not None:
                    await rt._call("number", power, float(int(watts)))  # noqa: SLF001
                await rt._call("select", mode_eid, names[kind])  # noqa: SLF001
            except Exception as err:  # noqa: BLE001
                raise Stop(f"falownik nie przyjął polecenia: {err}") from err

    async def observe(pred, limit_s: float) -> tuple[bool, dict[str, float] | None]:
        """Czeka, aż warunek spełnią dwa kolejne odczyty. Zwraca (czy się udało, ostatnie moce)."""
        waited, hits, last = 0.0, 0, None
        while waited < limit_s:
            await sleep(MAP_POLL_S)
            waited += MAP_POLL_S
            if rt._cmd_gen != gen:  # noqa: SLF001
                raise Stop("przerwany, bo EMS wydał w tym czasie inne polecenie")
            f = _flows(rt)
            if f is None or waited < MAP_SETTLE_S:
                continue
            last = f
            hits = hits + 1 if pred(f) else 0
            if hits >= 2:
                return True, f
        return False, last

    failure = None
    try:
        publish()
        # 1. sprzedaż (przed ładowaniem z sieci: energii z sieci nie wolno potem sprzedać)
        reason = rt.sell_block_reason(strict_grid=True)
        if off_grid:
            step("Sprzedaż z baterii", None, f"pominięta: {brands.NO_EXPORT}")
        elif soc <= floor + 10:
            step("Sprzedaż z baterii", None, f"pominięta, bo bateria ma tylko {soc:.0f}%")
        elif reason:
            step("Sprzedaż z baterii", None, f"pominięta: {reason}")
        else:
            w = min(limit, max(1000.0, flows["load"] + flows["pv"] + 800.0))
            await send("export_ac", w)
            # sam pobór domu też rozładowuje baterię, więc liczy się dopiero energia, która wyszła do sieci
            ok, f = await observe(lambda x: x["charge"] <= -MAP_MOVE_W and x["grid"] <= -MAP_MOVE_W, MAP_WAIT_S)
            step("Sprzedaż z baterii", ok, f"bateria oddaje {_kw(f['charge'])}" if ok and f else "bateria nie zaczęła oddawać energii")
            await send("auto")
        # 2. wstrzymanie baterii
        if names["hold"]:
            await send("hold")
            idle = bool(brands.map_attr(hass, mode_eid, "hold_idle"))
            ok, f = await observe(lambda x: x["charge"] >= -MAP_STILL_W, MAP_WAIT_S)
            if ok and f and f["load"] - f["pv"] < MAP_MOVE_W:
                step("Wstrzymanie baterii", None, "nie da się teraz ocenić, bo dom bierze za mało prądu albo wystarcza mu PV")
            else:
                step("Wstrzymanie baterii", ok, ("bateria stoi" if idle else "bateria nie oddaje energii") + ", dom bierze prąd z sieci" if ok else "bateria dalej zasila dom")
        # 3. blokada ładowania z PV
        if off_grid:
            step("Blokada ładowania z PV", None, f"pominięta: {brands.NO_EXPORT}")
        else:
            await send("discharge_pv")
            ok, f = await observe(lambda x: x["charge"] <= MAP_STILL_W, MAP_WAIT_S)
            if ok and f and f["pv"] - f["load"] < MAP_MOVE_W:
                step("Blokada ładowania z PV", None, "nie da się teraz ocenić, bo nie ma nadwyżki PV (powtórz test w słoneczny dzień)")
            else:
                step("Blokada ładowania z PV", ok, "nadwyżka PV idzie do sieci" if ok else "bateria dalej się ładuje")
        # 4. ładowanie z sieci
        cap = brands.charge_power_w(hass, rt.optimizer.config)
        lim_kw = number_value(hass, "grid_import_limit_kw", 0.0)
        now_f = _flows(rt) or flows
        surplus = max(0.0, now_f["pv"] - now_f["load"])
        w = min(limit, cap, max(MAP_TEST_W, surplus + 800.0))      # pobór z sieci widać dopiero ponad nadwyżkę PV
        if soc >= 97:
            step("Ładowanie z sieci", None, f"pominięte, bo bateria jest pełna ({soc:.0f}%)")
        elif w < surplus + 500.0:
            step("Ładowanie z sieci", None, "nie da się teraz ocenić, bo całą baterię ładuje słońce (powtórz test wieczorem)")
        elif lim_kw > 0 and max(0.0, now_f["load"] - now_f["pv"]) + w > lim_kw * 1000.0:
            step("Ładowanie z sieci", None, "pominięte, bo dom z ładowaniem przekroczyłby limit przyłącza")
        else:
            await send("import_ac", w)
            ok, f = await observe(lambda x: x["charge"] >= MAP_MOVE_W and x["grid"] >= MAP_MOVE_W, MAP_CHARGE_WAIT_S)
            step("Ładowanie z sieci", ok, f"bateria bierze {_kw(f['charge'])}" if ok and f else "bateria nie zaczęła się ładować z sieci")
    except Stop as err:
        failure = str(err)
    except Exception as err:  # noqa: BLE001
        failure = f"błąd testu: {err}"
    finally:
        # 5. zawsze powrót do pracy normalnej; gdy falownik przejęło inne polecenie EMS, nie ruszamy go
        back = True
        if rt._cmd_gen == gen:  # noqa: SLF001
            try:
                await send("auto")
            except Stop as err:
                back = False
                failure = failure or str(err)
        rt.map_test = False
    if rt._cmd_gen == gen:  # noqa: SLF001
        for _ in range(8):
            await sleep(MAP_POLL_S)
            if state_str(hass, mode_eid) == names["auto"]:
                break
        else:
            back = False
        step("Powrót do pracy normalnej", back, "falownik pracuje normalnie" if back else "NIE POTWIERDZONY. Sprawdź tryb w aplikacji producenta")
    if failure:
        return done(failure)
    bad = [s["name"] for s in res["steps"] if s["ok"] is False]
    good = [s["name"] for s in res["steps"] if s["ok"] and s["name"] != "Powrót do pracy normalnej"]
    if bad:
        return done("nie działa: " + ", ".join(bad).lower())
    if not good:
        return done("w tych warunkach nie dało się nic ocenić. Powtórz test przy baterii naładowanej w 30–90%")
    skipped = [s["name"] for s in res["steps"] if s["ok"] is None]
    return done("działa: " + ", ".join(good).lower() + (". Nieocenione: " + ", ".join(skipped).lower() if skipped else ""), True)


async def start(rt) -> dict[str, Any]:
    """Test z panelu: falownik z mapy sprawdzamy w tle, bo trwa kilka minut (dłużej niż czeka przeglądarka albo chmura)."""
    if rt.brand() != brands.MAPPED:
        return await run(rt)
    if not rt.map_test:
        rt._spawn(run_map(rt))  # noqa: SLF001
    return {"ok": None, "running": True, "detail": "Test trwa kilka minut. Wynik pojawi się na tej karcie."}


async def run(rt, sleep=asyncio.sleep) -> dict[str, Any]:
    res: dict[str, Any] = {"ts": dt_util.now().isoformat(), "ok": False, "entity": None, "detail": ""}

    def done(detail: str, ok: bool = False) -> dict[str, Any]:
        res["ok"], res["detail"] = ok, detail
        rt.state["control_test"] = res
        rt.log.add("command", f"Test sterowania falownikiem: {detail}", "ok" if ok else "error")
        try:
            rt._save_state()  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass
        return res

    eid = _entity(rt)
    if not eid:
        return done("ten typ falownika nie ma w EMS encji prądu ładowania — test niedostępny")
    res["entity"] = eid
    st = rt.hass.states.get(eid)
    v0 = _fnum(st)
    if st is None or v0 is None:
        return done(f"encja {eid} jest niedostępna albo nie ma wartości liczbowej")
    if rt.brand_test_mode():
        return done("włączony tryb próbny — komendy nie są zapisywane, więc test niczego by nie sprawdził")
    attrs = st.attributes or {}
    try:
        mn, mx = float(attrs.get("min")), float(attrs.get("max"))
        step = float(attrs.get("step") or 1.0)
    except (TypeError, ValueError):
        return done(f"encja {eid} nie podaje zakresu (min/max) — nie wiem, jaką wartość bezpiecznie ustawić")
    v1 = v0 + step if v0 + step <= mx + 1e-9 else v0 - step
    if v1 < mn - 1e-9 or abs(v1 - v0) < 1e-9:
        return done(f"zakres encji {eid} ({mn:g}–{mx:g}) nie pozwala na bezpieczną zmianę o jeden krok")
    v1 = int(v1) if float(v1).is_integer() else round(v1, 2)
    v0w = int(v0) if float(v0).is_integer() else round(v0, 2)
    res.update({"from": v0w, "to": v1})
    set_s = restore_s = None
    err_txt = ""
    async with rt._lock:  # noqa: SLF001 — nie wchodzimy w paradę innym komendom
        try:
            await rt._call("number", eid, v1)  # noqa: SLF001
            set_s = await _wait_for(rt, eid, float(v1), sleep)
        except Exception as err:  # noqa: BLE001
            err_txt = str(err)
        finally:
            try:
                await rt._call("number", eid, v0w)  # noqa: SLF001
                restore_s = await _wait_for(rt, eid, float(v0w), sleep)
            except Exception as err:  # noqa: BLE001
                err_txt = (err_txt + "; " if err_txt else "") + f"przywracanie: {err}"
    res.update({"set_s": set_s, "restore_s": restore_s})
    if err_txt:
        return done(f"błąd zapisu: {err_txt}")
    if set_s is None:
        return done(f"falownik nie potwierdził zmiany {eid} z {v0w} na {v1} w ciągu {WAIT_S:.0f} s (komenda nie dotarła albo odczyt jest opóźniony)")
    if restore_s is None:
        return done(f"zmiana zadziałała ({set_s} s), ale przywrócenie {v0w} nie zostało potwierdzone w {WAIT_S:.0f} s — sprawdź ręcznie {eid}")
    return done(f"działa: {eid} {v0w} → {v1} potwierdzone po {set_s} s, przywrócone po {restore_s} s", True)
