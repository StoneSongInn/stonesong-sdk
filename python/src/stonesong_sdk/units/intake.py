"""Taking damage, the intake pipeline, and the set of pipelines a unit uses.
See "Taking damage" and "Pipelines" in ``spec/units.md``."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from stonesong_sdk.engine import CheckResult, DamagePipeline, Pipeline, ResourceChange, Target
from stonesong_sdk.engine._common import in_safe_range, is_safe_int, require_no_dice
from stonesong_sdk.engine.modifiers import apply_dice_free, select
from stonesong_sdk.engine.pipeline import StagedPipeline
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource
from stonesong_sdk.units.templates import is_damage_type

if TYPE_CHECKING:
    from stonesong_sdk.units.unit import Unit, UnitResolution

__all__ = [
    "DamageInstance",
    "InstanceResult",
    "IntakeHook",
    "IntakePipeline",
    "IntakeResolution",
    "IntakeResult",
    "IntakeStage",
    "Pipelines",
    "ResourceSpend",
]


class IntakeStage(StrEnum):
    """Intake pipeline stages, in the order they run."""

    ADJUST = "adjust"
    APPLY = "apply"


@dataclass(frozen=True, slots=True)
class DamageInstance:
    """An amount of damage of one type."""

    type: str
    amount: int

    @classmethod
    def parse_all(cls, instances: object) -> list[DamageInstance]:
        """Validate instances: ``DamageInstance`` objects or dicts with exactly
        ``type`` and ``amount``.

        Raises:
            SpecError: ``invalid_amount``.
        """
        if not isinstance(instances, (list, tuple)):
            raise SpecError(ErrorCode.INVALID_AMOUNT)
        out = []
        for item in instances:
            if isinstance(item, DamageInstance):
                kind, amount = item.type, item.amount
            elif isinstance(item, dict) and set(item) == {"type", "amount"}:
                kind, amount = item["type"], item["amount"]
            else:
                raise SpecError(ErrorCode.INVALID_AMOUNT)
            if not is_damage_type(kind) or not is_safe_int(amount) or amount < 0:
                raise SpecError(ErrorCode.INVALID_AMOUNT)
            out.append(cls(kind, amount))
        return out


@dataclass(slots=True)
class InstanceResult:
    """An instance and its amount after adjustment."""

    type: str
    amount: int
    adjusted: int

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "amount": self.amount, "adjusted": self.adjusted}


@dataclass(frozen=True, slots=True)
class ResourceSpend:
    """The change to one resource while taking damage."""

    resource: str
    change: ResourceChange

    def to_dict(self) -> dict[str, Any]:
        return {"resource": self.resource, **self.change.to_dict()}


@dataclass(frozen=True, slots=True)
class IntakeResult:
    """The outcome of taking damage: ``tags`` and ``checks`` are what hooks
    added and the check results they made."""

    instances: tuple[InstanceResult, ...]
    total: int
    changes: tuple[ResourceSpend, ...]
    tags: tuple[str, ...]
    checks: tuple[CheckResult, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "instances": [i.to_dict() for i in self.instances],
            "total": self.total,
            "changes": [c.to_dict() for c in self.changes],
            "tags": list(self.tags),
            "checks": [c.to_dict() for c in self.checks],
        }


@dataclass(slots=True)
class IntakeResolution:
    """The mutable state of damage passing through a unit's intake pipeline.

    ``resolution`` is the unit's resolution before the damage; ``instances``
    starts with each amount unadjusted. ``adjust`` hooks change
    ``instances[i].adjusted``; ``apply`` hooks read ``total`` and ``changes``.
    ``request_tags`` describe the damage and ``rng`` is the random source for
    checks hooks make (appended to ``checks``); ``tags`` are the tags hooks add.
    """

    unit: Unit
    resolution: UnitResolution
    instances: list[InstanceResult]
    request_tags: frozenset[str] = frozenset()
    rng: RandomSource | None = None
    total: int = 0
    changes: list[ResourceSpend] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    checks: list[CheckResult] = field(default_factory=list)
    result: IntakeResult | None = None


IntakeHook = Callable[[IntakeResolution], None]


def _adjust(resolution: IntakeResolution) -> None:
    unit = resolution.unit
    variables = {name: outcome.value for name, outcome in resolution.resolution.stats.items()}
    modifiers = [m for m in unit.effective_modifiers() if m.operation.numeric]
    for instance in resolution.instances:
        target = Target(f"damage_taken.{instance.type}", frozenset({"damage_taken"}))
        matching = [m for m in modifiers if m.matches(target)]
        for modifier in matching:
            require_no_dice(modifier.value, modifier.id)  # type: ignore[arg-type]
        effective, _ = select(matching)
        instance.adjusted = max(0, apply_dice_free(instance.adjusted, effective, variables))


def _apply(resolution: IntakeResolution) -> None:
    unit = resolution.unit
    total = sum(instance.adjusted for instance in resolution.instances)
    if not in_safe_range(total):
        raise SpecError(ErrorCode.OVERFLOW, subject=unit.id)
    resolution.total = total
    entry = unit.template.damage
    assert entry is not None, "checked before the pipeline runs"
    remaining = total
    for name in [*entry.buffers, entry.resource]:
        if remaining == 0:
            break
        state = unit.resolve().resources[name]
        take = remaining if name == entry.resource else min(remaining, state.current - state.minimum)
        if take == 0:
            continue
        resolution.changes.append(ResourceSpend(name, unit.change_resource(name, -take)))
        remaining -= take


def _finalize(resolution: IntakeResolution) -> None:
    resolution.result = IntakeResult(
        tuple(resolution.instances), resolution.total, tuple(resolution.changes), tuple(sorted(resolution.tags)),
        tuple(resolution.checks),
    )


class IntakePipeline(StagedPipeline[IntakeResolution]):
    """Applies damage to a unit: ``adjust`` (modifiers on damage taken) then
    ``apply`` (spend buffers, then the damage resource). Hooks follow the
    engine's rules."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(IntakeStage, {IntakeStage.ADJUST: _adjust, IntakeStage.APPLY: _apply})

    def resolve(
        self,
        unit: Unit,
        resolution: UnitResolution,
        instances: Iterable[DamageInstance],
        tags: Iterable[str] = (),
        rng: RandomSource | None = None,
    ) -> IntakeResult:
        """Run the instances through every stage; the unit must have a damage entry."""
        state = IntakeResolution(
            unit, resolution, [InstanceResult(i.type, i.amount, i.amount) for i in instances], frozenset(tags), rng
        )
        self._run(state)
        _finalize(state)
        assert state.result is not None
        return state.result


@dataclass(frozen=True, slots=True)
class Pipelines:
    """The check, damage, and intake pipelines a unit uses; each new set holds
    only the default hooks."""

    check: Pipeline = field(default_factory=Pipeline)
    damage: DamagePipeline = field(default_factory=DamagePipeline)
    intake: IntakePipeline = field(default_factory=IntakePipeline)
