"""How a PGE Dystrybucja outage relates to a watched location.

PGE publishes affected addresses with TERYT codes, so matching compares
identifiers (locality SIMC, street ULIC) and only falls back to names when an
identifier is missing. The outage outlines in the feed are too rough for this:
in a sample most affected addresses lay outside their outage's polygon.
"""

from __future__ import annotations

from collections.abc import Iterable
import re

from ...matching import Location, MatchedOutage, Proximity, relate_listing
from ...models import Outage, OutageAddress
from .districts import locality_ids

_STREET_PREFIX = re.compile(r"^(?:ul|al|pl|os|rondo|skwer|bulw)\.?\s+")
_WHITESPACE = re.compile(r"\s+")


def normalize_name(name: str) -> str:
    """Normalize a locality or street name for comparison."""
    name = _WHITESPACE.sub(" ", name).strip().casefold()
    return _STREET_PREFIX.sub("", name)


def _same_locality(address: OutageAddress, location: Location) -> bool:
    if address.city_id and location.city_id:
        return address.city_id in locality_ids(location.city_id)
    if (
        address.commune_id
        and location.commune_id
        and address.commune_id != location.commune_id
    ):
        return False
    return normalize_name(address.city) == normalize_name(location.city)


def _same_street(address: OutageAddress, location: Location) -> bool:
    if address.street is None or location.street is None:
        return False
    if address.street_id and location.street_id:
        return address.street_id == location.street_id
    return normalize_name(address.street) == normalize_name(location.street)


def classify_address(address: OutageAddress, location: Location) -> Proximity | None:
    """Relate one affected address of an outage to a location."""
    if not _same_locality(address, location):
        same_commune = location.commune_id and address.commune_id == location.commune_id
        return Proximity.SAME_COMMUNE if same_commune else None
    return relate_listing(
        address.house_numbers,
        location,
        street_named=address.street is not None,
        on_watched_street=_same_street(address, location),
        plot_named=address.house_numbers.names_plot(location.plot),
    )


def classify(outage: Outage, location: Location) -> Proximity | None:
    """Return the most specific relation between an outage and a location."""
    found = (classify_address(address, location) for address in outage.addresses)
    return min(
        (proximity for proximity in found if proximity is not None),
        key=lambda proximity: proximity.rank,
        default=None,
    )


def match_outages(outages: Iterable[Outage], location: Location) -> list[MatchedOutage]:
    """Return every outage related to ``location``, most specific first."""
    matched = [
        MatchedOutage(outage, proximity)
        for outage in outages
        if (proximity := classify(outage, location)) is not None
    ]
    matched.sort(key=lambda item: (item.proximity.rank, item.outage.start))
    return matched
