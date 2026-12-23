"""Constants of Enea Operator."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

SITE_URL: Final = "https://wylaczenia.operator.enea.pl"
OUTAGES_PAGE_URL: Final = f"{SITE_URL}/"
PRINT_URL: Final = f"{SITE_URL}/page_print.php"
"""A district's outages, as the page for printing them lists them."""

SEARCH_URL: Final = f"{SITE_URL}/local/eneaosd_unpl/inc_ws_unplaged_search.php"
"""The search of planned outages behind the address field of the site."""

LIST_CACHE_TTL: Final = timedelta(minutes=4)
# Until the district is known it is searched for: every 30 minutes at first,
# then twice as long after each miss, up to 6 hours.
UNKNOWN_DISTRICT_UPDATE_INTERVAL: Final = timedelta(minutes=30)
UNKNOWN_DISTRICT_MAX_UPDATE_INTERVAL: Final = timedelta(hours=6)

DISTRICTS: Final[dict[int, str]] = {
    1: "Zielona Góra",
    2: "Żary",
    3: "Wolsztyn",
    4: "Świebodzin",
    5: "Nowa Sól",
    6: "Krosno Odrzańskie",
    7: "Poznań",
    8: "Wałcz",
    9: "Września",
    10: "Szamotuły",
    11: "Piła",
    12: "Opalenica",
    13: "Leszno",
    15: "Gniezno",
    16: "Chodzież",
    17: "Bydgoszcz",
    18: "Świecie",
    19: "Nakło",
    20: "Mogilno",
    21: "Inowrocław",
    22: "Chojnice",
    23: "Szczecin",
    24: "Stargard",
    25: "Międzyzdroje",
    26: "Gryfice",
    27: "Goleniów",
    28: "Gorzów Wielkopolski",
    29: "Sulęcin",
    30: "Międzychód",
    31: "Dębno",
    32: "Choszczno",
}
"""Enea's distribution districts (rejony dystrybucji), by its numbers."""
