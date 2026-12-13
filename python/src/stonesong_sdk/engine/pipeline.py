"""The check resolution pipeline. See "Resolution pipeline" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Generic, TypeVar

from stonesong_sdk.dice import Expression, RollResult
from stonesong_sdk.engine._common import evaluate_dice_free, in_safe_range, require_no_dice
from stonesong_sdk.engine.checks import CheckRequest, CheckResult
from stonesong_sdk.engine.modifiers import Modifier, Operation, Target, apply_operation, select
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource, SystemRandom

__all__ = ["Hook", "Pipeline", "Resolution", "Stage", "StagedPipeline", "resolve_check"]


class Stage(StrEnum):
    """Pipeline stages, in the order they run."""

    BUILD = "build"
    MODIFY = "modify"
    ROLL = "roll"
    EVALUATE = "evaluate"
    FINALIZE = "finalize"


@dataclass(slots=True)
class Resolution:
    """The mutable state of one check passing through a pipeline.

    Each stage owns some fields (see ``spec/engine.md``); hooks should change
    only what their stage owns. Hooks that roll dice must use :attr:`rng`.
    """

    request: CheckRequest
    rng: RandomSource
    effective: list[Modifier] = field(default_factory=list)
    suppressed: list[Modifier] = field(default_factory=list)
    base_expression: str = ""
    expression: str = ""
    roll: RollResult | None = None
    total: int = 0
    success: bool | None = None
    margin: int | None = None
    tags: set[str] = field(default_factory=set)
    result: CheckResult | None = None


Hook = Callable[[Resolution], None]


def _build(resolution: Resolution) -> None:
    """The request was validated when created; nothing to do by default."""


def select_for_roll(
    target: Target, modifiers: Iterable[Modifier], roll: str, tags: set[str]
) -> tuple[list[Modifier], list[Modifier], str]:
    """The shared ``modify`` step of checks and damage parts.

    Reports dice where they are not allowed, applies groups, adds the values of
    effective ``tag`` modifiers to tags, and returns the effective and
    suppressed modifiers and the base expression text.
    """
    matching = [m for m in modifiers if m.matches(target)]
    for modifier in matching:
        if modifier.value is not None and not modifier.operation.allows_dice_in_checks:
            require_no_dice(modifier.value, modifier.id)
    effective, suppressed = select(matching)
    tags.update(m.text for m in effective if m.operation is Operation.TAG)
    chosen = next((m for m in effective if m.operation is Operation.SET), None)
    return effective, suppressed, chosen.text if chosen else roll


def combined_expression(base: str, effective: Iterable[Modifier]) -> str:
    """The base expression in parentheses, then `` + (value)`` for each ``add``."""
    return f"({base})" + "".join(f" + ({m.text})" for m in effective if m.operation is Operation.ADD)


def roll_expression(text: str, rng: RandomSource, variables: Mapping[str, int], subject: str) -> RollResult:
    """Evaluate text, attaching subject to errors."""
    try:
        return Expression.parse(text).evaluate(rng, variables)
    except SpecError as error:
        raise error.with_subject(subject) from None


def apply_after_roll(total: int, effective: Iterable[Modifier], variables: Mapping[str, int]) -> int:
    """Apply the ``multiply`` through ``maximum`` phases to a rolled total."""
    for modifier in effective:
        if modifier.value is not None and not modifier.operation.allows_dice_in_checks:
            amount = evaluate_dice_free(modifier.value, variables, modifier.id)
            total = apply_operation(total, modifier, amount)
    return total


def _modify(resolution: Resolution) -> None:
    request = resolution.request
    resolution.effective, resolution.suppressed, resolution.base_expression = select_for_roll(
        request.target, request.modifiers, request.roll.text, resolution.tags
    )


def _roll(resolution: Resolution) -> None:
    resolution.expression = combined_expression(resolution.base_expression, resolution.effective)
    request = resolution.request
    resolution.roll = roll_expression(resolution.expression, resolution.rng, request.variables, request.name)
    resolution.total = resolution.roll.total


def _evaluate(resolution: Resolution) -> None:
    request = resolution.request
    total = apply_after_roll(resolution.total, resolution.effective, request.variables)
    resolution.total = total
    if request.target_number is None:
        resolution.success = resolution.margin = None
        return
    margin = total - request.target_number
    if not in_safe_range(margin):
        raise SpecError(ErrorCode.OVERFLOW, subject=request.name)
    resolution.success = request.comparator.compare(total, request.target_number)
    resolution.margin = margin


def _finalize(resolution: Resolution) -> None:
    request = resolution.request
    assert resolution.roll is not None, "the roll stage did not produce a roll"
    resolution.result = CheckResult(
        name=request.name,
        expression=resolution.expression,
        roll=resolution.roll,
        total=resolution.total,
        target_number=request.target_number,
        comparator=request.comparator,
        success=resolution.success,
        margin=resolution.margin,
        applied=tuple(m.id for m in resolution.effective),
        suppressed=tuple(m.id for m in resolution.suppressed),
        tags=tuple(sorted(resolution.tags)),
    )


_DEFAULTS: dict[Stage, Hook] = {
    Stage.BUILD: _build,
    Stage.MODIFY: _modify,
    Stage.ROLL: _roll,
    Stage.EVALUATE: _evaluate,
    Stage.FINALIZE: _finalize,
}


R = TypeVar("R")


class StagedPipeline(Generic[R]):
    """Ordered hooks per stage, shared by the check, damage, and intake pipelines.

    A new pipeline holds the default hook (order 0) for each stage that has
    one. Hooks with a negative order run before it; positive, after it; equal
    orders run in registration order.
    """

    __slots__ = ("_counter", "_hooks", "_stages")

    def __init__(self, stages: Iterable[StrEnum], defaults: Mapping[StrEnum, Callable[[R], None]]) -> None:
        self._stages = tuple(stages)
        self._hooks: dict[StrEnum, list[tuple[int, int, Callable[[R], None]]]] = {stage: [] for stage in self._stages}
        self._counter = 0
        for stage, hook in defaults.items():
            self.add_hook(stage, hook)

    def _stage(self, stage: StrEnum | str) -> StrEnum:
        for candidate in self._stages:
            if candidate == stage:
                return candidate
        raise ValueError(f"unknown stage: {stage!r}")

    def add_hook(self, stage: StrEnum | str, hook: Callable[[R], None], order: int = 0) -> None:
        """Register hook to run during stage (a stage enum member; its string value is also accepted)."""
        if not isinstance(order, int) or isinstance(order, bool):
            raise TypeError("order must be an integer")
        hooks = self._hooks[self._stage(stage)]
        hooks.append((order, self._counter, hook))
        hooks.sort(key=lambda entry: (entry[0], entry[1]))
        self._counter += 1

    def hooks(self, stage: StrEnum | str) -> list[Callable[[R], None]]:
        """The hooks of stage, in the order they run."""
        return [hook for _, _, hook in self._hooks[self._stage(stage)]]

    def _run(self, resolution: R) -> None:
        for stage in self._stages:
            for _, _, hook in self._hooks[stage]:
                hook(resolution)


class Pipeline(StagedPipeline[Resolution]):
    """Resolves checks through ordered stages of hooks.

    Each new pipeline holds the engine's default hook (order 0) for every
    stage. Hooks with a negative order run before it; positive, after it;
    equal orders run in registration order.

        >>> from stonesong_sdk.engine import CheckRequest, Pipeline, Stage
        >>> from stonesong_sdk.rng import Xoshiro128StarStar
        >>> def natural_twenty(resolution):
        ...     if resolution.roll.dice and resolution.roll.dice[0].rolls[0].value == 20:
        ...         resolution.tags.add("critical")
        >>> pipeline = Pipeline()
        >>> pipeline.add_hook(Stage.EVALUATE, natural_twenty, order=1)
        >>> pipeline.resolve(CheckRequest("attack", "1d20"), Xoshiro128StarStar(42)).total
        15
    """

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(Stage, _DEFAULTS)

    def resolve(self, request: CheckRequest, rng: RandomSource | None = None) -> CheckResult:
        """Run request through every stage and return the check result."""
        resolution = Resolution(request, rng or SystemRandom())
        self._run(resolution)
        assert resolution.result is not None, "the finalize stage did not produce a result"
        return resolution.result


def resolve_check(request: CheckRequest, rng: RandomSource | None = None) -> CheckResult:
    """Resolve request with the default pipeline."""
    return Pipeline().resolve(request, rng)
