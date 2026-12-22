"""Komendy websocket dla konta PGE i licznika operatora (tylko administrator).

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
                result = await action(rt, msg, dt_util.now())
            except ValueError as err:
                connection.send_error(msg["id"], "account", str(err))
                return
            except Exception as err:  # noqa: BLE001 — bez treści: mogłaby zawierać dane logowania
                _LOGGER.error("EMS: komenda %s nieudana (%s)", name, type(err).__name__)
                connection.send_error(msg["id"], "account", f"Nieoczekiwany błąd ({type(err).__name__})")
                return
            connection.send_result(msg["id"], result)

        websocket_api.async_register_command(hass, handler)

    async def status(rt, msg, now):
        return rt.pge.status(now)

    async def login(rt, msg, now):
        return await rt.pge.login(msg["email"], msg["password"], now)

    async def account(rt, msg, now):
        return await rt.pge.choose(msg["account_id"], now)

    async def refresh(rt, msg, now):
        return await rt.pge.refresh(now, manual=True)

    async def disconnect(rt, msg, now):
        return await rt.pge.disconnect()

    async def osd_status(rt, msg, now):
        return rt.osd.status(now)

    async def osd_login(rt, msg, now):
        return await rt.osd.login(msg["provider"], msg["user"], msg["password"], now)

    async def osd_meter(rt, msg, now):
        return await rt.osd.choose(msg["meter_id"], now)

    async def osd_refresh(rt, msg, now):
        return await rt.osd.refresh(now)

    async def osd_disconnect(rt, msg, now):
        return await rt.osd.disconnect()

    command("pge_status", {}, status)
    command("pge_login", {vol.Required("email"): str, vol.Required("password"): str}, login)
    command("pge_account", {vol.Required("account_id"): int}, account)
    command("pge_refresh", {}, refresh)
    command("pge_disconnect", {}, disconnect)
    command("osd_status", {}, osd_status)
    command("osd_login", {vol.Required("provider"): str, vol.Required("user"): str, vol.Required("password"): str}, osd_login)
    command("osd_meter", {vol.Required("meter_id"): str}, osd_meter)
    command("osd_refresh", {}, osd_refresh)
    command("osd_disconnect", {}, osd_disconnect)
