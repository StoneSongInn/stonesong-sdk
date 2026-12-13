"""The engine (layer 2): modifiers, stats, resources, checks, damage,
and the resolution pipelines. See ``spec/engine.md``.

Example:
    >>> from stonesong_sdk.engine import CheckRequest, Modifier, ModifierTarget, Operation, resolve_check
    >>> from stonesong_sdk.rng import Xoshiro128StarStar
    >>> bless = Modifier("bless", ModifierTarget.tagged("attack"), Operation.ADD, "1d4")
    >>> request = CheckRequest("attack", "1d20 + 3", tags=["attack"], target_number=15, modifiers=[bless])
    >>> result = resolve_check(request, Xoshiro128StarStar(42))
    >>> result.expression, result.total, result.success
    ('(1d20 + 3) + (1d4)', 19, True)
"""

from stonesong_sdk.engine.checks import CheckRequest, CheckResult, Comparator
from stonesong_sdk.engine.damage import (
    DamageHook,
    DamagePart,
    DamagePartResult,
    DamagePipeline,
    DamageRequest,
    DamageResolution,
    DamageResult,
    PartResolution,
    resolve_damage,
)
from stonesong_sdk.engine.modifiers import (
    Modifier,
    ModifierOutcome,
    ModifierTarget,
    Operation,
    Target,
    TargetKind,
    apply_modifiers,
)
from stonesong_sdk.engine.pipeline import Hook, Pipeline, Resolution, Stage, StagedPipeline, resolve_check
from stonesong_sdk.engine.resources import Resource, ResourceChange
from stonesong_sdk.engine.stats import Stat, StatBlock

__all__ = [
    "CheckRequest",
    "CheckResult",
    "Comparator",
    "DamageHook",
    "DamagePart",
    "DamagePartResult",
    "DamagePipeline",
    "DamageRequest",
    "DamageResolution",
    "DamageResult",
    "Hook",
    "Modifier",
    "ModifierOutcome",
    "ModifierTarget",
    "Operation",
    "PartResolution",
    "Pipeline",
    "Resolution",
    "Resource",
    "ResourceChange",
    "Stage",
    "StagedPipeline",
    "Stat",
    "StatBlock",
    "Target",
    "TargetKind",
    "apply_modifiers",
    "resolve_check",
    "resolve_damage",
]
