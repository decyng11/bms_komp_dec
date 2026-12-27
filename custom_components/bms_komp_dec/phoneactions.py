"""Przyciski w powiadomieniach na telefonie (aplikacja Home Assistant): „Zatwierdź / Odrzuć” bez otwierania panelu.

Aplikacja odsyła zdarzenie `mobile_app_notification_action` z identyfikatorem przycisku. Identyfikator jest losowy, jednorazowy
i traci ważność, a decyzję przyjmujemy tylko od administratora (tak jak w panelu). Stan leży w rt.state, więc przetrwa restart.
Inne usługi notify (np. CallMeBot) przycisków nie mają: tam zostaje sama treść."""
from __future__ import annotations

import logging
import secrets
from typing import Any, Awaitable, Callable

from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from . import inbox
from .access import is_admin_context

_LOGGER = logging.getLogger(__name__)

EVENT = "mobile_app_notification_action"
PREFIX = "EMSKD_"
TTL_H = 20.0
MAX_OPEN = 20


def supports(service: str | None) -> bool:
    return str(service or "").startswith("mobile_app_")


class PhoneActions:
    def __init__(self, rt) -> None:
        self.rt = rt
        self.handlers: dict[str, Callable[[bool, dict], Awaitable[str]]] = {
            "plan": self._plan, "outage": self._outage, "pv_caution": self._pv_caution, "inverter": self._inverter}

    def _open(self) -> dict[str, dict]:
        store = self.rt.state.get("phone_actions")
        if not isinstance(store, dict):
            store = self.rt.state["phone_actions"] = {}
        now = dt_util.now().timestamp()
        for k in [k for k, v in store.items() if not isinstance(v, dict) or float(v.get("exp") or 0) < now]:
            store.pop(k, None)
        return store

    def payload(self, ask: dict[str, Any], tag: str, title: str) -> dict[str, Any]:
        """Dodatkowe pola powiadomienia aplikacji HA. `ask`: act (rodzaj decyzji), data, yes, no (napisy)."""
        store = self._open()
        for k in [k for k, v in store.items() if v.get("tag") == tag]:      # nowsze powiadomienie zastępuje starsze: tamte przyciski gasną
            store.pop(k, None)
        while len(store) >= MAX_OPEN:
            store.pop(min(store, key=lambda k: store[k].get("exp") or 0))
        token = secrets.token_hex(8)
        store[token] = {"act": str(ask["act"]), "data": dict(ask.get("data") or {}), "tag": tag, "title": title,
                        "exp": dt_util.now().timestamp() + TTL_H * 3600.0}
        self.rt._save_state()  # noqa: SLF001
        return {"tag": tag, "actions": [
            {"action": f"{PREFIX}{token}_Y", "title": str(ask.get("yes") or "Zatwierdź"), "authenticationRequired": True},
            {"action": f"{PREFIX}{token}_N", "title": str(ask.get("no") or "Odrzuć"), "authenticationRequired": True}]}

    def start(self) -> Callable[[], None]:
        hass: HomeAssistant = self.rt.hass

        @callback
        def _on(event) -> None:
            action = str((event.data or {}).get("action") or "")
            if action.startswith(PREFIX):
                hass.async_create_task(self._handle(action, event.context))

        return hass.bus.async_listen(EVENT, _on)

    async def _handle(self, action: str, context) -> None:
        token, _, answer = action[len(PREFIX):].partition("_")
        item = self._open().get(token)
        if item is None or answer not in ("Y", "N"):
            await self._reply("bms_decyzja", "EMS: decyzja", "Ta propozycja jest już nieaktualna albo została rozpatrzona. Aktualny stan zobaczysz w panelu.")
            return
        if not await is_admin_context(self.rt.hass, context):
            await self._reply(item["tag"], item["title"], "Nie wykonano: użytkownik zalogowany w tym telefonie nie jest administratorem Home Assistanta.")
            return
        self._open().pop(token, None)              # jednorazowy, także przy podwójnym dotknięciu
        self.rt._save_state()  # noqa: SLF001
        fn = self.handlers.get(item["act"])
        try:
            text = await fn(answer == "Y", item["data"]) if fn else "Nieznana decyzja."
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EMS: decyzja z telefonu (%s) nieudana: %s", item["act"], err)
            text = f"Nie udało się: {err}"
        self.rt.log.add("notify", f"Decyzja z telefonu, {item['title']}: {text}", "info")
        await self._reply(item["tag"], item["title"], text)

    async def _reply(self, tag: str, title: str, text: str) -> None:
        svc = self.rt.monitor.notifier._service()  # noqa: SLF001
        if not supports(svc):
            return
        try:
            await self.rt.hass.services.async_call("notify", svc, {"title": title, "message": text, "data": {"tag": tag}})
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("EMS: odpowiedź na telefon nieudana: %s", err)

    # ------------------------------------------------------------------ decyzje
    async def _plan(self, yes: bool, data: dict) -> str:
        from .automation import async_auto_apply     # tutaj, bo automation korzysta z monitora

        rt, times = self.rt, {str(k): str(v) for k, v in (data.get("times") or {}).items()}
        if not yes:
            for k, v in times.items():
                inbox.act(rt.state, "reject", key=k, proposed=v)
            rt._save_state()  # noqa: SLF001
            await rt.monitor.notifier.dismiss("plan_decision")
            return "Odrzucono. Godziny zostają bez zmian."
        props = (rt.plan() or {}).get("proposals") or {}
        ok = {k: {**props[k], "required": True, "confidence": "high"} for k, v in times.items()     # świadoma zgoda = „potwierdź ręcznie”
              if isinstance(props.get(k), dict) and not props[k].get("skip") and str(props[k].get("proposed")) == v}
        if len(ok) != len(times):
            return "Nie zmieniono nic: plan przeliczył się od czasu tego powiadomienia. Zatwierdź aktualną propozycję w panelu (dzwonek)."
        res = await async_auto_apply(rt, rt.hass, {"proposals": ok}, dry_run=False)
        await rt.monitor.notifier.dismiss("plan_decision")
        n = len(res.get("applied") or {})
        skipped = res.get("skipped") or []
        if not n:
            return "Nie zmieniono nic. " + (skipped[0] if skipped else "Godziny są już takie jak w planie.")
        return f"Zatwierdzono, zmienione godziny: {n}." + (f" Pominięto: {'; '.join(skipped)}." if skipped else "")

    async def _outage(self, yes: bool, data: dict) -> str:
        watch = self.rt.outage_watch
        watch.decide(str(data.get("key") or ""), yes)
        await watch.tick(dt_util.now(), wait=False)
        return "Przygotuję baterię przed wyłączeniem prądu." if yes else "Nie przygotowuję baterii."

    async def _inverter(self, yes: bool, _data: dict) -> str:
        return await self.rt.inv_watch.decide(yes)

    async def _pv_caution(self, yes: bool, _data: dict) -> str:
        if not yes:
            self.rt.pv_caution_dismiss()
            return "Odrzucono. Ostrożność prognozy bez zmian."
        await self.rt.pv_caution_apply()
        return "Zmieniono ostrożność prognozy PV. Cofniesz to w panelu."
