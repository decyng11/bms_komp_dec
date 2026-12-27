"""Gateway i Remote: baterie jednego EMS widoczne w drugim, przez wspólny broker MQTT.

Gateway wysyła odczyty na `ems_bms/<id>/state` (JSON), Remote je odbiera. Tylko odczyt: na tych tematach nie ma żadnych poleceń."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

_LOGGER = logging.getLogger(__name__)
ROOT = "ems_bms"
STALE_S = 45.0
MAX_BYTES = 120_000
_ID = re.compile(r"[a-z0-9]{6,32}")


class MqttLink:
    def __init__(self, mgr) -> None:
        self.mgr, self.hass = mgr, mgr.hass
        self.gws: dict[str, dict[str, Any]] = {}
        self._unsub = None
        self._sent = 0.0
        self._was = False
        self._lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        return "mqtt" in getattr(self.hass.config, "components", ())

    def reason(self) -> str:
        if self.available:
            return ""
        if "ems_local" in self.hass.data:
            return "Włącz MQTT w ustawieniach systemu (adres brokera), a potem wróć tutaj."
        return "W Home Assistancie nie ma integracji MQTT: Ustawienia → Urządzenia i usługi → Dodaj → MQTT."

    async def ensure(self) -> None:
        """Nasłuch na baterie innych EMS (potrzebny do skanowania i dla baterii zdalnych)."""
        async with self._lock:
            if self._unsub is not None or not self.available:
                return
            from homeassistant.components import mqtt
            self._unsub = await mqtt.async_subscribe(self.hass, f"{ROOT}/+/state", self._on)

    async def stop(self) -> None:
        un, self._unsub = self._unsub, None
        if un is not None:
            un()
        if self._was:
            await self._clear()

    async def _clear(self) -> None:
        self._was = False
        if self.available:
            from homeassistant.components import mqtt
            try:
                await mqtt.async_publish(self.hass, f"{ROOT}/{self.mgr.gw_id}/state", "", 0, True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("EMS BMS: MQTT: %s", err)

    def _on(self, msg) -> None:
        gw = msg.topic.split("/")[1] if msg.topic.count("/") == 2 else ""
        if not _ID.fullmatch(gw) or gw == self.mgr.gw_id:
            return
        raw = msg.payload
        if not raw:
            self.gws.pop(gw, None)
            return
        if len(raw) > MAX_BYTES or (gw not in self.gws and len(self.gws) >= 32):
            return
        try:
            d = json.loads(raw)
            bats = {str(b["id"])[:32]: b for b in d["bats"][:32] if isinstance(b, dict) and isinstance(b.get("s"), dict)}
        except (ValueError, KeyError, TypeError):
            _LOGGER.debug("EMS BMS: nieczytelna wiadomość z %s", gw)
            return
        # wiadomość zapamiętana przez brokera może być stara: nie jest dowodem, że bramka działa
        self.gws[gw] = {"name": str(d.get("name") or gw)[:60], "bats": bats, "at": 0.0 if getattr(msg, "retain", False) else time.monotonic()}

    def battery(self, gw: str, bid: str) -> dict[str, Any] | str:
        """Odczyt baterii z innego EMS albo tekst, dlaczego go nie ma."""
        if not self.available:
            return self.reason()
        g = self.gws.get(gw)
        if g is None or not g["at"]:
            return "Czekam na dane z drugiego EMS (Gateway). Sprawdź, czy jest włączony i ma połączenie z brokerem MQTT."
        if time.monotonic() - g["at"] > STALE_S:
            return "Drugi EMS (Gateway) przestał wysyłać dane."
        b = g["bats"].get(bid)
        if b is None:
            return "Tej baterii nie ma już w drugim EMS."
        if not b.get("ok"):
            return "Drugi EMS stracił połączenie z tą baterią."
        return b

    def scan(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        return [{"gw": gw, "bid": bid, "gw_name": g["name"], "name": str(b.get("name") or "Bateria")[:60], "soc": b["s"].get("soc"),
                 "live": bool(g["at"] and now - g["at"] <= STALE_S and b.get("ok"))} for gw, g in self.gws.items() for bid, b in g["bats"].items()]

    async def share(self, rows: list[dict[str, Any]], every: float) -> None:
        """Gateway: wysyła odczyty. Baterii odebranych z innego EMS nie przekazuje dalej (żadnych pętli)."""
        if not self.mgr.opts["share"] or not self.available:
            if self._was:
                await self._clear()
            return
        now = time.monotonic()
        if now - self._sent < every:
            return
        self._sent = now
        from homeassistant.components import mqtt
        body = {"v": 1, "name": self.mgr.opts["gw_name"], "bats": [
            {"id": r["id"], "name": r["name"], "ok": r["ok"], "kwh": r["cap_kwh"], "info": r["info"], "s": r["s"] or {}} for r in rows if r["src"] != "mqtt"]}
        try:
            await mqtt.async_publish(self.hass, f"{ROOT}/{self.mgr.gw_id}/state", json.dumps(body, ensure_ascii=False, separators=(",", ":")), 0, True)
            self._was = True
        except Exception as err:  # noqa: BLE001 — broker niedostępny: spróbujemy przy następnym odczycie
            _LOGGER.debug("EMS BMS: MQTT: %s", err)
