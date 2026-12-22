"""Kto może zmieniać: domownik bez uprawnień administratora tylko ogląda.

Home Assistant przed wywołaniem metody encji ustawia na niej kontekst usługi. Wywołania bez użytkownika
(automatyzacje, sam EMS) przechodzą; wywołania użytkownika — tylko gdy jest administratorem.
"""
from __future__ import annotations

from homeassistant.exceptions import Unauthorized


async def is_admin_context(hass, context) -> bool:
    uid = getattr(context, "user_id", None)
    if not uid:
        return True
    user = await hass.auth.async_get_user(uid)
    return bool(user is not None and user.is_admin)


async def require_admin_for_entity(entity) -> None:
    # kontekst odczytany PRZED pierwszym await — równoległe wywołanie mogłoby go podmienić
    context = getattr(entity, "_context", None)
    if getattr(context, "user_id", None) and not await is_admin_context(entity.hass, context):
        raise Unauthorized(context=context, permission="admin")
