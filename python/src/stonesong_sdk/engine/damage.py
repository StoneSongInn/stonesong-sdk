"""Damage rolls and the damage pipeline. See "Damage" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from stonesong_sdk.dice import Expression, RollResult
from stonesong_sdk.engine._common import in_safe_range, is_name, is_safe_int, parse
from stonesong_sdk.engine.modifiers import Modifier, Target
from stonesong_sdk.engine.pipeline import (
    Stage,
    StagedPipeline,
    apply_after_roll,
    combined_expression,
    roll_expression,
    select_for_roll,
)
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource, SystemRandom

__all__ = [
    "DamageHook",
    "DamagePart",
    "DamagePartResult",
    "DamagePipeline",
    "DamageRequest",
    "DamageResolution",
    "DamageResult",
    "PartResolution",
    "resolve_damage",
]

_FIELDS = frozenset({"name", "tags", "parts", "modifiers", "variables"})
_PART_FIELDS = frozenset({"type", "roll", "tags"})


def _tag_set(tags: object) -> frozenset[str] | None:
    if not isinstance(tags, (list, tuple, set, frozenset)) or not all(is_name(t) for t in tags):
        return None
    return frozenset(tags)


@dataclass(frozen=True, slots=True)
class DamagePart:
    """One typed part of a damage roll: a type, a roll, and optional tags."""

    type: str
    roll: str
    tags: frozenset[str] = field(default_factory=frozenset)

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "roll": self.roll, "tags": sorted(self.tags)}


class DamageRequest:
    """A request to roll damage. Validated on creation.

        >>> from stonesong_sdk.engine import DamagePart, DamageRequest, resolve_damage
        >>> from stonesong_sdk.rng import Xoshiro128StarStar
        >>> request = DamageRequest("scimitar", [DamagePart("slashing", "1d6 + 2")])
        >>> resolve_damage(request, Xoshiro128StarStar(42)).total
        7

    Raises:
        SpecError: ``invalid_definition``, ``invalid_variable``, or the parse
            error of a part's roll, with the request's name as subject.
    """

    def __init__(
        self,
        name: str,
        parts: Iterable[DamagePart | Mapping[str, Any]],
        *,
        tags: Iterable[str] = (),
        modifiers: Iterable[Modifier] = (),
        variables: Mapping[str, int] | None = None,
    ) -> None:
        subject = name if is_name(name) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=subject)
        if subject is None:
            raise invalid
        tag_set = _tag_set(list(tags) if isinstance(tags, (list, tuple, set, frozenset)) else tags)
        if tag_set is None:
            raise invalid
        part_list = list(parts) if isinstance(parts, (list, tuple)) else None
        if not part_list:
            raise invalid
        checked = [self._part(part, invalid) for part in part_list]
        rolls = [parse(part.roll, name, invalid) for part in checked]
        values = dict(variables or {})
        if not all(is_safe_int(v) for v in values.values()):
            raise SpecError(ErrorCode.INVALID_VARIABLE, subject=name)
        self.name: str = name
        self.tags: frozenset[str] = tag_set
        self.parts: list[DamagePart] = checked
        self.rolls: list[Expression] = rolls
        self.modifiers: list[Modifier] = list(modifiers)
        self.variables: dict[str, int] = values

    @staticmethod
    def _part(part: object, invalid: SpecError) -> DamagePart:
        if isinstance(part, Mapping):
            if set(part) - _PART_FIELDS:
                raise invalid
            part_tags = _tag_set(part.get("tags", []))
            kind, roll = part.get("type"), part.get("roll")
        elif isinstance(part, DamagePart):
            part_tags = _tag_set(part.tags)
            kind, roll = part.type, part.roll
        else:
            raise invalid
        if not is_name(kind) or "." in kind or not isinstance(roll, str) or part_tags is None:
            raise invalid
        return DamagePart(kind, roll, part_tags)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DamageRequest:
        """Create a request from its serialized form."""
        name = data.get("name") if isinstance(data, Mapping) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if is_name(name) else None)
        if not isinstance(data, Mapping) or not is_name(name) or set(data) - _FIELDS:
            raise invalid
        variables = data.get("variables", {})
        modifiers = data.get("modifiers", [])
        parts = data.get("parts")
        if not isinstance(variables, Mapping) or not isinstance(modifiers, list) or not isinstance(parts, list):
            raise invalid
        return cls(
            data["name"],
            parts,
            tags=data.get("tags", ()),
            modifiers=[Modifier.from_dict(m) for m in modifiers],
            variables=variables,
        )


@dataclass(slots=True)
class PartResolution:
    """The mutable state of one damage part. ``expression`` is the combined
    expression, built in ``modify``; hooks there may replace it."""

    part: DamagePart
    effective: list[Modifier] = field(default_factory=list)
    suppressed: list[Modifier] = field(default_factory=list)
    base_expression: str = ""
    expression: str = ""
    roll: RollResult | None = None
    amount: int = 0


@dataclass(frozen=True, slots=True)
class DamagePartResult:
    """The outcome of one damage part."""

    type: str
    expression: str
    roll: RollResult
    amount: int
    applied: tuple[str, ...]
    suppressed: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "expression": self.expression,
            "roll": self.roll.to_dict(),
            "amount": self.amount,
            "applied": list(self.applied),
            "suppressed": list(self.suppressed),
        }


@dataclass(frozen=True, slots=True)
class DamageResult:
    """The outcome of a damage roll."""

    name: str
    parts: tuple[DamagePartResult, ...]
    total: int
    tags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "parts": [p.to_dict() for p in self.parts], "total": self.total, "tags": list(self.tags)}


@dataclass(slots=True)
class DamageResolution:
    """The mutable state of one damage roll passing through a pipeline.

    ``tags`` starts as the request's tags. Hooks that roll dice must use
    :attr:`rng`.
    """

    request: DamageRequest
    rng: RandomSource
    parts: list[PartResolution] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    total: int = 0
    result: DamageResult | None = None


DamageHook = Callable[[DamageResolution], None]


def _build(resolution: DamageResolution) -> None:
    """Nothing to do by default."""


def _modify(resolution: DamageResolution) -> None:
    request = resolution.request
    resolution.parts = []
    for part in request.parts:
        state = PartResolution(part)
        target = Target(f"damage.{part.type}", request.tags | part.tags)
        state.effective, state.suppressed, state.base_expression = select_for_roll(
            target, request.modifiers, part.roll, resolution.tags
        )
        state.expression = combined_expression(state.base_expression, state.effective)
        resolution.parts.append(state)


def _roll(resolution: DamageResolution) -> None:
    request = resolution.request
    for state in resolution.parts:
        state.roll = roll_expression(state.expression, resolution.rng, request.variables, request.name)
        state.amount = state.roll.total


def _evaluate(resolution: DamageResolution) -> None:
    request = resolution.request
    for state in resolution.parts:
        state.amount = max(0, apply_after_roll(state.amount, state.effective, request.variables))
    total = sum(state.amount for state in resolution.parts)
    if not in_safe_range(total):
        raise SpecError(ErrorCode.OVERFLOW, subject=request.name)
    resolution.total = total


def _finalize(resolution: DamageResolution) -> None:
    parts = []
    for state in resolution.parts:
        assert state.roll is not None, "the roll stage did not roll every part"
        parts.append(DamagePartResult(
            state.part.type, state.expression, state.roll, state.amount,
            tuple(m.id for m in state.effective), tuple(m.id for m in state.suppressed),
        ))
    resolution.result = DamageResult(resolution.request.name, tuple(parts), resolution.total, tuple(sorted(resolution.tags)))


_DEFAULTS: dict[Stage, DamageHook] = {
    Stage.BUILD: _build,
    Stage.MODIFY: _modify,
    Stage.ROLL: _roll,
    Stage.EVALUATE: _evaluate,
    Stage.FINALIZE: _finalize,
}


class DamagePipeline(StagedPipeline[DamageResolution]):
    """Resolves damage rolls through the same stages and hook rules as checks.

        >>> from stonesong_sdk.engine import DamagePipeline, Stage
        >>> def double_dice(resolution):  # a critical hit
        ...     for part in resolution.parts:
        ...         part.expression = Expression.parse(part.expression).scale_dice(2).text
        >>> pipeline = DamagePipeline()
        >>> pipeline.add_hook(Stage.MODIFY, double_dice, order=100)
    """

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(Stage, _DEFAULTS)

    def resolve(self, request: DamageRequest, rng: RandomSource | None = None) -> DamageResult:
        """Run request through every stage and return the damage result."""
        resolution = DamageResolution(request, rng or SystemRandom(), tags=set(request.tags))
        self._run(resolution)
        assert resolution.result is not None, "the finalize stage did not produce a result"
        return resolution.result


def resolve_damage(request: DamageRequest, rng: RandomSource | None = None) -> DamageResult:
    """Resolve request with the default damage pipeline."""
    return DamagePipeline().resolve(request, rng)
