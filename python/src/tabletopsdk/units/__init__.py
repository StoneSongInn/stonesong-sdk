"""Units (layer 3): unit templates and units. See ``spec/units.md``.

Units know nothing about any particular game and do not depend on rulesets: a
ruleset (or the caller) supplies the :class:`UnitTemplate`.

Example:
    >>> from tabletopsdk.rng import Xoshiro128StarStar
    >>> from tabletopsdk.units import Unit, UnitTemplate
    >>> template = UnitTemplate.from_dict({
    ...     "stats": {"ability.dex": {"base": 10}, "ability.dex_mod": {"formula": "(ability.dex - 10) / 2"}},
    ...     "checks": {"initiative": {"roll": "1d20 + ability.dex_mod"}},
    ... })
    >>> scout = Unit.from_dict({"id": "scout", "stats": {"ability.dex": {"base": 16}}}, template)
    >>> scout.check("initiative", rng=Xoshiro128StarStar(42)).total
    18
"""

from tabletopsdk.units.templates import CheckDefinition, ResourceDefinition, UnitTemplate
from tabletopsdk.units.unit import ResourceEntry, ResourceState, Unit, UnitResolution

__all__ = [
    "CheckDefinition",
    "ResourceDefinition",
    "ResourceEntry",
    "ResourceState",
    "Unit",
    "UnitResolution",
    "UnitTemplate",
]
