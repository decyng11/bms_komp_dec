"""STOP, którego falownik jeszcze nie potwierdził.

Polecenie kończące sprzedaż albo ładowanie, wysłane do niedostępnego falownika, Home Assistant pomija bez błędu (albo kończy się
ono błędem) — a falownik po powrocie łączności dalej sprzedaje lub ładuje. Dlatego takie polecenie jest zapamiętane (także przez
restart HA), aż odczyt z falownika pokaże, że stan się skończył. Jeśli trwa nadal, polecenie jest ponawiane. Nowe polecenie
włączające to samo (start okna, ręczny przycisk) kasuje zaległy STOP."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.util import dt as dt_util

from . import brands
from .helpers import state_float, state_str, switch_on

_LOGGER = logging.getLogger(__name__)

# polecenie → co kończy
STOPS = {"wylacz_ladowanie_siec": ("grid",), "nadwyzka_9700w": ("sale",),
         "przywroc_ladowanie": ("sale", "pv"), "odblokuj_ladowanie": ("pv",)}
# polecenie → co włącza
STARTS = {"wlacz_ladowanie_siec": ("grid",), "sprzedaz_6000w": ("sale",),
          "zablokuj_ladowanie": ("pv",), "eksport_pv_blokada": ("pv",)}
RETRY_CMD = {"grid": "wylacz_ladowanie_siec", "sale": "nadwyzka_9700w", "pv": "odblokuj_ladowanie"}
WHAT = {"grid": "ładuje z sieci", "sale": "sprzedaje z baterii", "pv": "ma zablokowane ładowanie z PV"}
RETRY_SOURCE = "ponowienie STOP"
FAILSAFE_SOURCE = "tryb awaryjny"
CONFIRM_WAIT_S = 120       # tyle czekamy na nowy odczyt z falownika, zanim uznamy, że polecenia nie przyjął
FAST_TRIES = 5             # po tylu próbach ponawiamy już tylko co SLOW_WAIT_S
SLOW_WAIT_S = 15 * 60
_DEYE_ROLE = {"grid": "tou_select", "sale": "work_mode", "pv": "charge_current"}


class PendingStops:
    def __init__(self, rt) -> None:
        self.rt = rt

    def items(self) -> dict[str, dict[str, Any]]:
        """Zaległe polecenia z pamięci trwałej; wpisy o złym kształcie są usuwane."""
        pend = self.rt.state.get("pending_stop")
        if not isinstance(pend, dict):
            pend = self.rt.state["pending_stop"] = {}
        for slot in list(pend):
            p = pend[slot]
            ok = slot in RETRY_CMD and isinstance(p, dict)
            if ok:
                ts, tries = p.get("ts"), p.get("tries")
                ok = (ts is None or isinstance(ts, (int, float))) and isinstance(tries, int)
            if not ok:
                pend.pop(slot)
        return pend

    def probe(self, slot: str) -> tuple[bool, bool]:
        """(czy odczyt z falownika jest dostępny, czy stan „slot” trwa)."""
        rt = self.rt
        brand = rt.brand()
        if brand == brands.DEYE:
            eid = rt.eid(_DEYE_ROLE[slot])
            known = (state_float(rt.hass, eid) if slot == "pv" else state_str(rt.hass, eid)) is not None
        else:
            known = brands.state_known(rt.hass, rt.cfg, brand, slot)
        if not known:
            return False, False
        active = {"grid": rt.grid_charging_on, "sale": rt.is_selling, "pv": rt.pv_charge_blocked}[slot]
        return True, bool(active())

    def record(self, key: str, source: str) -> None:
        """Wywoływane przed wysłaniem polecenia kończącego. Gdy odczyt pokazuje, że nie ma czego kończyć, nic nie zapamiętuje."""
        pend = self.items()
        changed = False
        for slot in STOPS.get(key, ()):
            old = pend.get(slot)
            known, active = self.probe(slot)
            if known and not active:
                changed = pend.pop(slot, None) is not None or changed
                continue
            retry = source == RETRY_SOURCE and old is not None
            pend[slot] = {"src": old["src"] if retry else source, "ts": None, "off": not known,
                          "tries": old["tries"] if retry else 0}
            changed = True
        if changed:
            self.rt._save_state()  # noqa: SLF001

    def cancel(self, slots: tuple[str, ...]) -> None:
        pend = self.items()
        if any([pend.pop(s, None) is not None for s in slots]):
            self.rt._save_state()  # noqa: SLF001

    def _wanted_again(self, slot: str, now) -> bool:
        """STOP z trybu awaryjnego był „na ślepo”: gdy dane wróciły, a okno nadal trwa, plan działa dalej."""
        rt = self.rt
        if slot == "grid":
            return switch_on(rt.hass, "force_charge_battery", False) or rt.in_grid_charge_window(now)
        if slot == "sale":
            return any(rt._sched_window_open(k, now) and switch_on(rt.hass, sw, False)  # noqa: SLF001
                       for k, sw in (("bateria_sprzedaz_start", "bateria_sprzedaz_1"),
                                     ("bateria_sprzedaz_start_2", "bateria_sprzedaz_2")))
        return False

    async def tick(self, now) -> None:
        rt = self.rt
        pend = self.items()
        ts = now.timestamp()
        for slot, p in list(pend.items()):
            if pend.get(slot) is not p:
                continue                                  # ponowienie innego polecenia już to zaktualizowało
            known, active = self.probe(slot)
            if not known:
                p["off"] = True
                continue
            if not active:
                pend.pop(slot, None)
                if p["tries"] or p.get("off"):
                    rt.log.add("guard", f"Falownik potwierdził: już nie {WHAT[slot]}", "ok")
                rt._save_state()  # noqa: SLF001
                continue
            if p["src"] == FAILSAFE_SOURCE and self._wanted_again(slot, now):
                pend.pop(slot, None)
                rt._save_state()  # noqa: SLF001
                continue
            if not p.get("off"):
                if p["ts"] is None:
                    p["ts"] = ts
                    continue
                if ts - p["ts"] < (CONFIRM_WAIT_S if p["tries"] < FAST_TRIES else SLOW_WAIT_S):
                    continue
            if rt.only_logs(RETRY_CMD[slot]):
                pend.pop(slot, None)
                continue
            tries = p["tries"] + 1
            rt.log.add("guard", f"Falownik nadal {WHAT[slot]} mimo polecenia zakończenia — ponawiam (próba {tries})", "warn")
            sent = True
            try:
                await rt.run_command(RETRY_CMD[slot], source=RETRY_SOURCE, enforce_guard=False)
            except Exception as err:  # noqa: BLE001
                sent = False
                _LOGGER.error("EMS: ponowienie STOP (%s) nieudane: %s", slot, err)
            cur = pend.get(slot)
            if cur is not None:
                cur.update(ts=ts, off=False, tries=tries)
            rt._save_state()  # noqa: SLF001
            if sent and tries == 1:
                try:
                    await rt.monitor.notifier.send(
                        "guard_action", "🛡 EMS: ponowiono zakończenie po przerwie w łączności",
                        f"Falownik nadal {WHAT[slot]}, choć EMS kazał to zakończyć ({dt_util.as_local(now):%H:%M}). "
                        f"Polecenie wysłano ponownie.", key=f"guard:pending:{slot}")
                except Exception as err:  # noqa: BLE001
                    _LOGGER.error("EMS: powiadomienie o ponowieniu STOP: %s", err)
