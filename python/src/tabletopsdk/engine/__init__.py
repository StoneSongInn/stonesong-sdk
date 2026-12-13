"""The engine (layer 2): modifiers, stats, resources, checks, and the
resolution pipeline. See ``spec/engine.md``.

Example:
    >>> from tabletopsdk.engine import CheckRequest, Modifier, ModifierTarget, Operation, resolve_check
    >>> from tabletopsdk.rng import Xoshiro128StarStar
    >>> bless = Modifier("bless", ModifierTarget.tagged("attack"), Operation.ADD, "1d4")
    >>> request = CheckRequest("attack", "1d20 + 3", tags=["attack"], target_number=15, modifiers=[bless])
    >>> result = resolve_check(request, Xoshiro128StarStar(42))
    >>> result.expression, result.total, result.success
    ('(1d20 + 3) + (1d4)', 19, True)
"""

from tabletopsdk.engine.checks import CheckRequest, CheckResult, Comparator
from tabletopsdk.engine.modifiers import (
    Modifier,
    ModifierOutcome,
    ModifierTarget,
    Operation,
    Target,
    TargetKind,
    apply_modifiers,
)
from tabletopsdk.engine.pipeline import Hook, Pipeline, Resolution, Stage, resolve_check
from tabletopsdk.engine.resources import Resource, ResourceChange
from tabletopsdk.engine.stats import Stat, StatBlock

__all__ = [
    "CheckRequest",
    "CheckResult",
    "Comparator",
    "Hook",
    "Modifier",
    "ModifierOutcome",
    "ModifierTarget",
    "Operation",
    "Pipeline",
    "Resolution",
    "Resource",
    "ResourceChange",
    "Stage",
    "Stat",
    "StatBlock",
    "Target",
    "TargetKind",
    "apply_modifiers",
    "resolve_check",
]
