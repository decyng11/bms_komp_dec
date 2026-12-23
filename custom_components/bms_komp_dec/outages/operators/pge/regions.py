"""PGE Dystrybucja distribution regions (rejony energetyczne).

The feed can be filtered by region, which cuts a poll from megabytes to tens
of kilobytes. There is no published list of regions, so the region serving a
location is recognized from outages published around it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable

from ...matching import Location
from ...models import Outage, OutageAddress

_COUNTY_CODE_LENGTH = 4


def detect_region(outages: Iterable[Outage], location: Location) -> str | None:
    """Guess the region serving ``location`` from outages published nearby.

    Looks for outages in the same locality first, then in the same commune,
    then in the same county, and picks the region that appears most often.
    """
    outages = list(outages)
    commune = location.commune_id
    county = commune[:_COUNTY_CODE_LENGTH] if commune else None

    tests: list[Callable[[OutageAddress], bool]] = [
        lambda address: (
            address.city_id is not None and address.city_id == location.city_id
        )
    ]
    if commune:
        tests.append(lambda address: address.commune_id == commune)
    if county:
        tests.append(
            lambda address: (address.commune_id or "")[:_COUNTY_CODE_LENGTH] == county
        )

    for test in tests:
        votes = Counter(
            outage.region_id
            for outage in outages
            for address in outage.addresses
            if test(address)
        )
        if votes:
            return votes.most_common(1)[0][0]
    return None


def region_name(outages: Iterable[Outage], region_id: str) -> str | None:
    """Return the name the feed gives a region."""
    return next(
        (o.region_name for o in outages if o.region_id == region_id and o.region_name),
        None,
    )
