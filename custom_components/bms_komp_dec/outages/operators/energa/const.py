"""Constants of Energa Operator."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

SITE_URL: Final = "https://energa-operator.pl"
OUTAGES_PAGE_URL: Final = f"{SITE_URL}/uslugi/awarie-i-wylaczenia/wylaczenia-biezace"
LIST_URL: Final = f"{SITE_URL}/__system/api/document/EXTERNAL_DOCUMENT-305647"
"""The list of outages, always the latest; half a megabyte, never cached."""

LIST_CACHE_TTL: Final = timedelta(minutes=4)
