"""Intencje Assist (Home Assistant ładuje ten moduł sam). Odpowiadają na pytania o EMS i niczym nie sterują."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent
from homeassistant.util import dt as dt_util

from . import voice

_CATEGORIES = ("washer", "dishwasher", "dryer")


def _runtime(hass: HomeAssistant):
    from . import _get_runtime          # import w środku: ten moduł bywa ładowany, zanim integracja wystartuje
    return _get_runtime(hass)


class _Answer(intent.IntentHandler):
    def __init__(self, intent_type: str, description: str, answer, slot_schema: dict | None = None) -> None:
        self.intent_type = intent_type
        self.description = description          # opis widzi też asystent AI, jeśli jest ustawiony w Assist
        self._answer = answer
        self._slots_def = slot_schema

    @property
    def slot_schema(self) -> dict | None:       # w HA to właściwość bez settera — nie można jej po prostu przypisać
        return self._slots_def

    async def async_handle(self, intent_obj):
        rt = _runtime(intent_obj.hass)
        response = intent_obj.create_response()
        if rt is None:
            response.async_set_speech("EMS nie działa teraz.")
            return response
        response.async_set_speech(self._answer(rt, dt_util.now(), intent_obj.slots))
        return response


def _can_run(rt, now, slots) -> str:
    category = str((slots.get("bms_urzadzenie") or {}).get("value") or "")
    if category not in _CATEGORIES:
        return "Podpowiadam tylko o pralce, zmywarce i suszarce."
    return voice.can_run(rt, category, now)


async def async_setup_intents(hass: HomeAssistant) -> None:
    for handler in (
        _Answer("BmsBateria", "Stan domowej baterii (magazynu energii).", lambda rt, now, _s: voice.battery(rt, now)),
        _Answer("BmsCzyMoge", "Czy teraz warto włączyć pralkę (washer), zmywarkę (dishwasher) albo suszarkę (dryer).", _can_run,
                {"bms_urzadzenie": str}),
        _Answer("BmsProdukcja", "Ile prądu wyprodukowały dziś panele.", lambda rt, _now, _s: voice.pv_today(rt)),
        _Answer("BmsCena", "Ile teraz kosztuje prąd.", lambda rt, now, _s: voice.price(rt, now)),
        _Answer("BmsWylaczenie", "Zapowiedziane wyłączenia prądu pod adresem domu.", lambda rt, now, _s: voice.outage(rt, now)),
    ):
        intent.async_register(hass, handler)
