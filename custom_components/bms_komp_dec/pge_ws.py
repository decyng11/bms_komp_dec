"""Komendy websocket dla konta PGE (tylko administrator).

Celowo nie są to usługi HA: wywołanie usługi trafia z danymi do szyny zdarzeń i może zostać zapisane w historii,
a komenda websocket — nie. Dzięki temu hasło wpisane w panelu nie ląduje w bazie rejestratora.
"""
from __future__ import annotations

import logging

from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)
PREFIX = "bms_komp_dec/"


def register(hass, get_runtime) -> None:
    try:
        import voluptuous as vol
        from homeassistant.components import websocket_api
    except ImportError:          # HA bez komponentu websocket (np. testy)
        return

    def command(name: str, fields: dict, action):
        schema = {vol.Required("type"): PREFIX + name, **fields}

        @websocket_api.websocket_command(schema)
        @websocket_api.require_admin
        @websocket_api.async_response
        async def handler(hass, connection, msg):
            rt = get_runtime(hass)
            if rt is None:
                connection.send_error(msg["id"], "not_ready", "EMS nie jest jeszcze uruchomiony")
                return
            try:
                result = await action(rt.pge, msg, dt_util.now())
            except ValueError as err:
                connection.send_error(msg["id"], "pge", str(err))
                return
            except Exception as err:  # noqa: BLE001 — bez treści: mogłaby zawierać dane logowania
                _LOGGER.error("EMS PGE: komenda %s nieudana (%s)", name, type(err).__name__)
                connection.send_error(msg["id"], "pge", f"Nieoczekiwany błąd ({type(err).__name__})")
                return
            connection.send_result(msg["id"], result)

        websocket_api.async_register_command(hass, handler)

    async def status(pge, msg, now):
        return pge.status(now)

    async def login(pge, msg, now):
        return await pge.login(msg["email"], msg["password"], now)

    async def account(pge, msg, now):
        return await pge.choose(msg["account_id"], now)

    async def refresh(pge, msg, now):
        return await pge.refresh(now, manual=True)

    async def disconnect(pge, msg, now):
        return await pge.disconnect()

    command("pge_status", {}, status)
    command("pge_login", {vol.Required("email"): str, vol.Required("password"): str}, login)
    command("pge_account", {vol.Required("account_id"): int}, account)
    command("pge_refresh", {}, refresh)
    command("pge_disconnect", {}, disconnect)
