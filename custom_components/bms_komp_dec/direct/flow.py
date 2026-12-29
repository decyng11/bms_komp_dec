"""Formularze dodawania i opcji falownika (tryb bezpośredni). Układ pól jak w ha-solarman (MIT), plus „Zezwól na zapis”."""
from __future__ import annotations

from logging import getLogger
from socket import getaddrinfo, herror, gaierror, timeout
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import BooleanSelector, SelectSelector, SelectSelectorConfig

from .common import async_listdir, strepr
from .luxpower import TRANSPORT as LUX, serials
from .serialrtu import BAUDS, TRANSPORT as SERIAL, SerialPortError, list_ports, probe, valid_port
from .const import (
    BRANDS_FILE, CONF_ADDITIONAL_OPTIONS, CONF_ALLOW_WRITE, CONF_BAUD, CONF_BATTERY_LIFE_CYCLE_RATING, CONF_BATTERY_NOMINAL_VOLTAGE,
    CONF_HOST, CONF_LOOKUP_FILE, CONF_MB_SLAVE_ID, CONF_MOD, CONF_MPPT, CONF_PACK, CONF_PHASE, CONF_PORT, CONF_SERIALS,
    CONF_TRANSPORT, DEFAULT_, IP_ANY, LOOKUP_CUSTOM_DIRECTORY_PATH, LOOKUP_DIRECTORY_PATH, SUGGESTED_VALUE,
)

_LOGGER = getLogger(__name__)

CONF_NAME = "name"


def creation_schema() -> dict:
    return {vol.Required(CONF_NAME, default=DEFAULT_[CONF_NAME]): str}


def _d(key, **extra):
    return {"default": DEFAULT_[key], "description": {SUGGESTED_VALUE: DEFAULT_[key]}, **extra}


def configuration_schema(serials: bool = True) -> dict:
    """Pola połączenia. `serials` = numery seryjne LuxPower: przy marce z listy pokazujemy je tylko, gdy ich potrzebuje."""
    d = _d
    return {
        vol.Required(CONF_HOST, **d(CONF_HOST)): str,
        vol.Optional(CONF_PORT, **d(CONF_PORT)): cv.port,
        vol.Optional(CONF_TRANSPORT, **d(CONF_TRANSPORT)): SelectSelector(SelectSelectorConfig(
            options=["tcp", "modbus_tcp", "modbus_rtu", "goodwe_udp", "eybond", "luxpower"], mode="dropdown", translation_key="transport")),
        **({vol.Optional(CONF_SERIALS, **d(CONF_SERIALS)): str} if serials else {}),
        vol.Optional(CONF_LOOKUP_FILE, **d(CONF_LOOKUP_FILE)): str,
        vol.Optional(CONF_ALLOW_WRITE, default=DEFAULT_[CONF_ALLOW_WRITE]): BooleanSelector(),
        **additional_schema(),
    }


FIND = "auto"


def brand_schema(brands: list[dict[str, Any]], host: str | None = None) -> vol.Schema:
    """Wybór marki falownika (albo „rozpoznaj”) i jego adres."""
    return vol.Schema({
        vol.Required("brand", default=FIND): SelectSelector(SelectSelectorConfig(
            options=[{"value": FIND, "label": "Rozpoznaj sam po adresie IP"}, *[{"value": b["id"], "label": b["label"]} for b in brands]], mode="dropdown")),
        (vol.Required(CONF_HOST, description={SUGGESTED_VALUE: host}) if host else vol.Required(CONF_HOST)): str,
    })


def guide_text(b: dict[str, Any]) -> str:
    """Instrukcja podłączenia marki jako lista do formularza."""
    text = "\n".join(f"{i}. {s}" for i, s in enumerate(b["guide"], 1))
    return text + ("\n\n" + "\n".join(f"- {n}" for n in b["notes"]) if b["notes"] else "")


async def find_brand(hass: HomeAssistant, brand: str, host: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """(wybrana albo rozpoznana marka, pełna lista). Rozpoznanie tylko czyta."""
    from .maps import catalog, identify
    brands = await hass.async_add_executor_job(catalog)
    known = {b["id"]: b for b in brands}
    if brand != FIND:
        return known.get(brand), brands
    found = await identify(host)
    return (known.get(found[0]["id"]) if found else None), brands


def brand_values(b: dict[str, Any], host: str) -> dict[str, Any]:
    return {CONF_HOST: host, CONF_PORT: b["port"], CONF_TRANSPORT: b["transport"], CONF_LOOKUP_FILE: b["profile"], CONF_ADDITIONAL_OPTIONS: {CONF_MB_SLAVE_ID: b["slave"]}}


def additional_schema() -> dict:
    d = _d
    return {
        vol.Required(CONF_ADDITIONAL_OPTIONS): section(
            vol.Schema({
                vol.Optional(CONF_MOD, **d(CONF_MOD)): vol.All(vol.Coerce(int), vol.Range(min=0, max=2)),
                vol.Optional(CONF_MPPT, **d(CONF_MPPT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
                vol.Optional(CONF_PHASE, **d(CONF_PHASE)): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
                vol.Optional(CONF_PACK, **d(CONF_PACK)): vol.All(vol.Coerce(int), vol.Range(min=-1, max=20)),
                vol.Optional(CONF_BATTERY_NOMINAL_VOLTAGE, **d(CONF_BATTERY_NOMINAL_VOLTAGE)): cv.positive_float,
                vol.Optional(CONF_BATTERY_LIFE_CYCLE_RATING, **d(CONF_BATTERY_LIFE_CYCLE_RATING)): cv.positive_int,
                vol.Optional(CONF_MB_SLAVE_ID, **d(CONF_MB_SLAVE_ID)): cv.positive_int,
            }),
            {"collapsed": True},
        ),
    }


def cable_schema(ports: list[dict[str, str]]) -> dict:
    """Pola połączenia kablem: port z listy podłączonych (można wpisać własny), prędkość („auto” = wykryj)."""
    return {
        vol.Required(CONF_HOST, default=ports[0]["path"] if ports else ""): SelectSelector(SelectSelectorConfig(
            options=[{"value": p["path"], "label": p["label"]} for p in ports], mode="dropdown", custom_value=True)),
        vol.Optional(CONF_BAUD, default="auto"): SelectSelector(SelectSelectorConfig(
            options=["auto", *[str(b) for b in BAUDS]], mode="dropdown", translation_key="baud")),
        vol.Optional(CONF_LOOKUP_FILE, **_d(CONF_LOOKUP_FILE)): str,
        vol.Optional(CONF_ALLOW_WRITE, default=DEFAULT_[CONF_ALLOW_WRITE]): BooleanSelector(),
        **additional_schema(),
    }


async def resolve_cable(user_input: dict[str, Any], current: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, str] | None]:
    """Sprawdza kabel na żywo (sam odczyt) i uzupełnia prędkość oraz numer Modbus. Zwraca (dane, błędy formularza).

    `current` = opcje działającego wpisu na tym samym porcie: port jest zajęty przez nas, więc nie sondujemy go drugi raz."""
    out = {**user_input, CONF_TRANSPORT: SERIAL, CONF_HOST: str(user_input.get(CONF_HOST) or "").strip()}
    extra = dict(out.get(CONF_ADDITIONAL_OPTIONS) or {})
    raw = str(out.get(CONF_BAUD) or "auto")
    baud = int(raw) if raw.isdigit() else 0
    if not valid_port(out[CONF_HOST]):
        return out, {"base": "port_missing"}
    if current is not None:
        out[CONF_BAUD] = baud or int(current.get(CONF_BAUD, DEFAULT_[CONF_BAUD]))
        return out, None
    slave = int(extra.get(CONF_MB_SLAVE_ID, DEFAULT_[CONF_MB_SLAVE_ID]) or 1)
    try:
        found = await probe(out[CONF_HOST], baud, slave)
    except SerialPortError as err:
        return out, {"base": f"port_{err.reason}"}
    except OSError as err:
        _LOGGER.warning("EMS: kabel RS485 %s: %s", out[CONF_HOST], strepr(err))
        return out, {"base": "port_failed"}
    if not found:
        return out, {"base": "no_reply"}
    out[CONF_BAUD] = found["baud"]
    out[CONF_ADDITIONAL_OPTIONS] = {**extra, CONF_MB_SLAVE_ID: found["slave"]}
    return out, None


async def data_schema(hass: HomeAssistant, schema: dict[str, Any]) -> vol.Schema:
    """Dodaje listę profili: „Auto”, dołączone definicje i własne z podfolderu custom/."""
    schema[CONF_LOOKUP_FILE] = vol.In(
        [DEFAULT_[CONF_LOOKUP_FILE]]
        + [f for f in await async_listdir(hass.config.path(LOOKUP_DIRECTORY_PATH)) if f != BRANDS_FILE]
        + await async_listdir(hass.config.path(LOOKUP_CUSTOM_DIRECTORY_PATH), "custom/")
    )
    return vol.Schema(schema)


def validate_connection(user_input: dict[str, Any]) -> dict[str, str] | None:
    """Sprawdza tylko, czy host da się zamienić na adres; nie łączy się z falownikiem."""
    error = "unknown"
    if user_input.get(CONF_TRANSPORT) == LUX:
        try:
            serials(user_input.get(CONF_SERIALS))
        except ValueError:
            return {"base": "serials"}
    try:
        if host := user_input.get(CONF_HOST, IP_ANY):
            getaddrinfo(host, user_input.get(CONF_PORT, DEFAULT_[CONF_PORT]), family=0, type=0, proto=0, flags=0)
    except herror:
        error = "invalid_host"
    except timeout:
        error = "timeout_connect"
    except gaierror:
        error = "cannot_connect"
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("EMS: walidacja adresu falownika nieudana: %s", strepr(err))
    else:
        return None
    return {"base": error}


def remove_defaults(user_input: dict[str, Any]) -> dict[str, Any]:
    """Zapisuje tylko wartości inne niż domyślne (jak ha-solarman)."""
    for k in list(user_input.keys()):
        if k == CONF_ADDITIONAL_OPTIONS:
            for sub in list(user_input[k].keys()):
                if user_input[k][sub] == DEFAULT_.get(sub):
                    del user_input[k][sub]
            if not user_input[k]:
                del user_input[k]
        elif user_input[k] == DEFAULT_.get(k):
            del user_input[k]
    return user_input
