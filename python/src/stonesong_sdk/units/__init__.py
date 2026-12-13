"""Units (layer 3): unit templates and units. See ``spec/units.md``.

Units know nothing about any particular game and do not depend on rulesets: a
ruleset (or the caller) supplies the :class:`UnitTemplate`.

Example:
    >>> from stonesong_sdk.rng import Xoshiro128StarStar
    >>> from stonesong_sdk.units import Unit, UnitTemplate
    >>> template = UnitTemplate.from_dict({
    ...     "stats": {"ability.dex": {"base": 10}, "ability.dex_mod": {"formula": "(ability.dex - 10) / 2"}},
    ...     "checks": {"initiative": {"roll": "1d20 + ability.dex_mod"}},
    ... })
    >>> scout = Unit.from_dict({"id": "scout", "stats": {"ability.dex": {"base": 16}}}, template)
    >>> scout.check("initiative", rng=Xoshiro128StarStar(42)).total
    18
"""

from stonesong_sdk.units.intake import (
    DamageInstance,
    InstanceResult,
    IntakeHook,
    IntakePipeline,
    IntakeResolution,
    IntakeResult,
    IntakeStage,
    Pipelines,
    ResourceSpend,
)
from stonesong_sdk.units.templates import (
    ActionDefinition,
    ActionPart,
    CheckDefinition,
    ConditionDefinition,
    DamageEntry,
    OnSuccess,
    ResourceDefinition,
    ActionSave,
    UnitTemplate,
)
from stonesong_sdk.units.unit import ActionResult, ResourceEntry, ResourceState, Unit, UnitResolution

__all__ = [
    "ActionDefinition",
    "ActionPart",
    "ActionResult",
    "CheckDefinition",
    "ConditionDefinition",
    "DamageEntry",
    "DamageInstance",
    "InstanceResult",
    "OnSuccess",
    "IntakeHook",
    "IntakePipeline",
    "IntakeResolution",
    "IntakeResult",
    "IntakeStage",
    "Pipelines",
    "ResourceDefinition",
    "ResourceEntry",
    "ResourceSpend",
    "ResourceState",
    "ActionSave",
    "Unit",
    "UnitResolution",
    "UnitTemplate",
]
