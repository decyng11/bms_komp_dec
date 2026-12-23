"""The operators the integration can watch a location at, by key."""

from __future__ import annotations

from typing import Final

from . import Operator
from .enea.operator import Enea
from .energa.operator import Energa
from .pge.operator import PgeDystrybucja
from .stoen.operator import Stoen
from .tauron.operator import Tauron

OPERATORS: Final[dict[str, type[Operator]]] = {
    operator.key: operator for operator in (PgeDystrybucja, Tauron, Energa, Enea, Stoen)
}
