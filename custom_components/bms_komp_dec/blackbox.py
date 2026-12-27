"""Czarna skrzynka: co ok. 10 s zapamiętuje w pamięci najważniejsze odczyty, a przy awarii zachowuje 15 minut przed nią i 2 minuty po.

Zapis powstaje sam przy alarmie, zaniku prądu, utracie łączności i podobnych zdarzeniach albo na żądanie. Na dysk trafia tylko gotowy zapis
(ostatnie 8), więc karta pamięci nie jest zużywana ciągłym zapisem. Nagły zanik zasilania samego serwera skasuje bieżący bufor."""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any

from homeassistant.util import dt as dt_util

from . import inverter_ctl as ictl
from .const import (
    CONF_BATTERY_CURRENT, CONF_BATTERY_TEMPERATURE, CONF_BATTERY_VOLTAGE, CONF_GRID_VOLTAGE_L1, CONF_GRID_VOLTAGE_L2, CONF_GRID_VOLTAGE_L3, VERSION,
)
from .helpers import ThrottledStore, state_str

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "bms_komp_dec_blackbox"
BEFORE_S, AFTER_S, EVERY_S = 900.0, 120.0, 8.0
KEEP = 8
QUIET_S = 1800.0               # to samo zdarzenie, które ciągle trwa, nie zapisuje się od nowa
TRIGGERS = {"alarm", "grid_outage", "comm_loss", "command_unconfirmed", "battery_temp_high", "phase_overload", "island_overload", "sensor_fault",
            "pv_dead", "fleet_alert"}
COLUMNS = (("soc", "Bateria %"), ("pv", "PV W"), ("load", "Dom W"), ("grid", "Sieć W"), ("bat", "Bateria W"), ("u1", "Sieć L1 V"), ("u2", "Sieć L2 V"),
           ("u3", "Sieć L3 V"), ("ub", "Bateria V"), ("ib", "Bateria A"), ("tb", "Bateria °C"), ("mode", "Tryb pracy"), ("tou", "Time of Use"), ("imax", "Prąd ładowania A"))
_STATES = {"mode": "work_mode", "tou": "tou_select", "imax": "charge_current"}


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 2) if x == x and abs(x) < 1e7 else None


class BlackBox:
    def __init__(self, rt) -> None:
        self.rt = rt
        self._store = ThrottledStore(rt.hass, 1, STORAGE_KEY, delay=15)
        self.buf: deque[list] = deque()
        self.items: list[dict[str, Any]] = []
        self._open: dict[str, Any] | None = None
        self._seen: dict[str, float] = {}

    async def async_load(self) -> None:
        raw = await self._store.async_load()
        rows = raw.get("items") if isinstance(raw, dict) else None
        self.items = [e for e in rows if isinstance(e, dict) and isinstance(e.get("rows"), list) and isinstance(e.get("ts"), (int, float))][-KEEP:] if isinstance(rows, list) else []

    def _save(self) -> None:
        self._store.request_save(lambda: {"items": self.items})

    def _sample(self, ts: float) -> list:
        rt, d = self.rt, self.rt.coordinator.data or {}
        opt = rt.coordinator.get_float_opt
        v = {"soc": rt.soc(), "pv": d.get("pv_power"), "load": d.get("load_power"), "grid": rt.grid_power(), "bat": d.get("battery_power"),
             "u1": opt(CONF_GRID_VOLTAGE_L1), "u2": opt(CONF_GRID_VOLTAGE_L2), "u3": opt(CONF_GRID_VOLTAGE_L3),
             "ub": opt(CONF_BATTERY_VOLTAGE), "ib": opt(CONF_BATTERY_CURRENT), "tb": opt(CONF_BATTERY_TEMPERATURE)}
        out: list = [round(ts)]
        for key, _label in COLUMNS:
            out.append(state_str(rt.hass, ictl.resolve(rt.hass, rt.cfg, _STATES[key])) if key in _STATES else _num(v[key]))
        return out

    def sample(self, now: datetime) -> None:
        ts = now.timestamp()
        if self.buf and ts - self.buf[-1][0] < EVERY_S:
            return
        row = self._sample(ts)
        self.buf.append(row)
        while self.buf and ts - self.buf[0][0] > BEFORE_S:
            self.buf.popleft()
        if self._open is not None:
            self._open["rows"].append(row)
            if ts - self._open["ts"] >= AFTER_S:
                self._open = None
                self._save()

    def trip(self, kind: str, title: str, text: str, manual: bool = False) -> dict[str, Any] | None:
        """Zachowuje bufor. Kolejne zdarzenia w ciągu 2 minut dopisują się do tego samego zapisu."""
        ts = dt_util.now().timestamp()
        last, self._seen[kind] = self._seen.get(kind, 0.0), ts
        note = {"ts": round(ts), "title": str(title)[:160], "text": str(text)[:600]}
        if self._open is not None:
            self._open["events"].append(note)
            return self._open
        if not manual and ts - last < QUIET_S:
            return None
        self._open = {"id": round(ts * 1000), "ts": round(ts), "kind": kind, "title": note["title"], "manual": manual, "version": VERSION, "events": [note],
                      "rows": [list(r) for r in self.buf], "settings": self.rt.inv_watch.snapshot(), "log": self._log_tail(ts)}
        self.items = (self.items + [self._open])[-KEEP:]
        self._save()
        return self._open

    def _log_tail(self, ts: float) -> list[str]:
        out = []
        for e in reversed(self.rt.log.entries):
            t = dt_util.parse_datetime(e.get("ts") or "")
            if t is None or ts - t.timestamp() > BEFORE_S or len(out) >= 60:
                break
            out.append(f"{e['ts'][:19].replace('T', ' ')} {e['msg']}"[:300])
        return out[::-1]

    def view(self) -> list[dict[str, Any]]:
        return [{"id": e["id"], "ts": e["ts"], "title": e["title"], "manual": bool(e.get("manual")), "n": len(e["rows"]), "open": e is self._open,
                 "events": [x["title"] for x in e.get("events") or []][:6]} for e in reversed(self.items)]

    def export(self, ident: Any) -> dict[str, str]:
        """Jeden plik dla serwisu: opis, tabela odczytów, ustawienia i dziennik. CSV otwiera się w Excelu (średnik, przecinek dziesiętny)."""
        e = next((x for x in self.items if x["id"] == ident), None)
        if e is None:
            raise ValueError("Nie ma już takiego zapisu")

        def hm(ts: float, full: bool = False) -> str:
            return dt_util.as_local(datetime.fromtimestamp(ts, timezone.utc)).strftime("%d.%m.%Y %H:%M:%S" if full else "%H:%M:%S")

        def cell(v: Any) -> str:
            s = "" if v is None else str(v).replace(".", ",") if isinstance(v, (int, float)) else str(v)
            s = " ".join(s.split())
            if s[:1] in ("=", "+", "@") or (s[:1] == "-" and not isinstance(v, (int, float))):       # Excel nie może potraktować opisu jak formuły
                s = "'" + s
            return '"' + s.replace('"', '""') + '"' if any(c in s for c in ';"') else s

        lines = [["Czarna skrzynka EMS komp-dec"], ["Wersja", e.get("version") or ""], ["Zdarzenie", e["title"]], ["Czas", hm(e["ts"], True)], []]
        lines += [["Zdarzenia"]] + [[hm(x["ts"]), x["title"], x["text"]] for x in e.get("events") or []] + [[]]
        lines += [["Odczyty"], ["Czas", *(c[1] for c in COLUMNS)]] + [[hm(r[0]), *r[1:]] for r in e["rows"]] + [[]]
        lines += [["Ustawienia falownika w chwili zdarzenia"]] + [[k, v] for k, v in (e.get("settings") or {}).items()] + [[]]
        lines += [["Dziennik EMS z ostatnich 15 minut"]] + [[x] for x in e.get("log") or []]
        t = dt_util.as_local(datetime.fromtimestamp(e["ts"], timezone.utc))
        return {"name": f"ems-czarna-skrzynka-{t:%Y-%m-%d-%H%M}.csv", "text": "\ufeff" + "\r\n".join(";".join(cell(c) for c in ln) for ln in lines) + "\r\n"}

    def delete(self, ident: Any) -> None:
        self.items = [e for e in self.items if e["id"] != ident or e is self._open]
        self._save()
