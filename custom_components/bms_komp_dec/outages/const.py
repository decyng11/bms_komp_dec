"""Constants for the Power Outages Poland integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final
from zoneinfo import ZoneInfo

DOMAIN: Final = "poland_power_outages"

GEOCODER_URL: Final = "https://services.gugik.gov.pl/uug/"
PLOT_SERVICE_URL: Final = "https://uldk.gugik.gov.pl/"

USER_AGENT: Final = "HomeAssistant-BMSKompDec"
HTTP_TIMEOUT: Final = 30.0

# The feed is cached server-side for 300 s.
UPDATE_INTERVAL: Final = timedelta(minutes=5)

CONF_OPERATOR: Final = "operator"
CONF_CITY: Final = "city"
CONF_CITY_ID: Final = "city_id"
CONF_COMMUNE_ID: Final = "commune_id"
CONF_COMMUNE: Final = "commune"
CONF_STREET: Final = "street"
CONF_STREET_ID: Final = "street_id"
CONF_HOUSE_NUMBER: Final = "house_number"
CONF_PLOT: Final = "plot"
CONF_PLOT_ID: Final = "plot_id"

CONF_SCOPE: Final = "scope"
CONF_INCLUDE_UNCERTAIN: Final = "include_uncertain"
CONF_OUTAGE_KINDS: Final = "outage_kinds"
CONF_LOOKAHEAD_DAYS: Final = "lookahead_days"
CONF_SHOW_REVOKED: Final = "show_revoked"
CONF_REMINDER_HOURS: Final = "reminder_hours"

DEFAULT_OPTIONS: Final = {
    CONF_SCOPE: "address",
    CONF_INCLUDE_UNCERTAIN: True,
    CONF_OUTAGE_KINDS: ["planned", "failure"],
    CONF_LOOKAHEAD_DAYS: 14,
    CONF_SHOW_REVOKED: False,
    CONF_REMINDER_HOURS: 12,
}

# Fired on the event bus for every outage event of every watched address, so
# that one automation can serve them all.
EVENT_OUTAGE: Final = f"{DOMAIN}_event"

ISSUE_FEED_BLOCKED: Final = "feed_blocked"
ISSUE_REGION_UNKNOWN: Final = "region_unknown"
ISSUE_NOT_SERVED: Final = "not_served"

TIMEZONE: Final = ZoneInfo("Europe/Warsaw")
