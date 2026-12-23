"""Cities that PGE Dystrybucja lists by their districts.

TERYT, and so the geocoder, knows Łódź as one locality. PGE Dystrybucja
lists its outages by the city's five districts (the former delegatury)
instead, as "Łódź-Bałuty" and so on, each with a locality code (SIMC) and a
commune code of its own. An address in Łódź therefore matches outages in any
of them, and a district alone is a place to watch that the geocoder does not
know.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Final
import unicodedata


@dataclass(frozen=True, slots=True)
class District:
    """A part of a city that the feed lists as a locality of its own."""

    name: str
    city_id: str
    commune_id: str
    city: str
    parent_id: str
    voivodeship: str


_LODZ: Final = "0957650"

# The codes are those the feed uses.
DISTRICTS: Final = tuple(
    District(f"Łódź-{part}", city_id, commune_id, "Łódź", _LODZ, "łódzkie")
    for part, city_id, commune_id in (
        ("Bałuty", "0957666", "106102"),
        ("Górna", "0957985", "106103"),
        ("Polesie", "0958269", "106104"),
        ("Śródmieście", "0958430", "106105"),
        ("Widzew", "0958453", "106106"),
    )
)

# Spaces, hyphens and dashes (U+2010 to U+2015).
_SEPARATORS: Final = re.compile(r"[\s\-\u2010-\u2015]+")


def locality_ids(city_id: str) -> frozenset[str]:
    """Return the codes the feed may give a locality: its own and its districts'."""
    return frozenset(
        {city_id, *(d.city_id for d in DISTRICTS if d.parent_id == city_id)}
    )


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return _SEPARATORS.sub(" ", text).strip()


def split_district(query: str) -> tuple[District, str] | None:
    """Recognize a district at the start of a query.

    ``"Łódź-Polesie"`` and ``"lodz polesie"`` give the district and ``""``;
    ``"Łódź-Polesie, Pietrusińskiego 5"`` the district and the rest after
    the comma.
    """
    head, _, rest = query.partition(",")
    key = _key(head)
    district = next((d for d in DISTRICTS if _key(d.name) == key), None)
    return (district, rest.strip()) if district else None
