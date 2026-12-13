"""The check resolution pipeline. See "Resolution pipeline" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from tabletopsdk.dice import Expression, RollResult
from tabletopsdk.engine._common import evaluate_dice_free, in_safe_range, require_no_dice
from tabletopsdk.engine.checks import CheckRequest, CheckResult
from tabletopsdk.engine.modifiers import Modifier, Operation, apply_operation, select
from tabletopsdk.errors import ErrorCode, SpecError
from tabletopsdk.rng import RandomSource, SystemRandom

__all__ = ["Hook", "Pipeline", "Resolution", "Stage", "resolve_check"]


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


def _modify(resolution: Resolution) -> None:
    request = resolution.request
    matching = [m for m in request.modifiers if m.matches(request.target)]
    for modifier in matching:
        if not modifier.operation.allows_dice_in_checks:
            require_no_dice(modifier.value, modifier.id)
    resolution.effective, resolution.suppressed = select(matching)
    chosen = next((m for m in resolution.effective if m.operation is Operation.SET), None)
    resolution.base_expression = chosen.value.text if chosen else request.roll.text


def _roll(resolution: Resolution) -> None:
    adds = "".join(f" + ({m.value.text})" for m in resolution.effective if m.operation is Operation.ADD)
    resolution.expression = f"({resolution.base_expression}){adds}"
    name = resolution.request.name
    try:
        resolution.roll = Expression.parse(resolution.expression).evaluate(resolution.rng, resolution.request.variables)
    except SpecError as error:
        raise error.with_subject(name) from None
    resolution.total = resolution.roll.total


def _evaluate(resolution: Resolution) -> None:
    request = resolution.request
    total = resolution.total
    for modifier in resolution.effective:
        if not modifier.operation.allows_dice_in_checks:
            amount = evaluate_dice_free(modifier.value, request.variables, modifier.id)
            total = apply_operation(total, modifier, amount)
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


class Pipeline:
    """Resolves checks through ordered stages of hooks.

    Each new pipeline holds the engine's default hook (order 0) for every
    stage. Hooks with a negative order run before it; positive, after it;
    equal orders run in registration order.

        >>> from tabletopsdk.engine import CheckRequest, Pipeline, Stage
        >>> from tabletopsdk.rng import Xoshiro128StarStar
        >>> def natural_twenty(resolution):
        ...     if resolution.roll.dice and resolution.roll.dice[0].rolls[0].value == 20:
        ...         resolution.tags.add("critical")
        >>> pipeline = Pipeline()
        >>> pipeline.add_hook(Stage.EVALUATE, natural_twenty, order=1)
        >>> pipeline.resolve(CheckRequest("attack", "1d20"), Xoshiro128StarStar(42)).total
        15
    """

    __slots__ = ("_counter", "_hooks")

    def __init__(self) -> None:
        self._hooks: dict[Stage, list[tuple[int, int, Hook]]] = {stage: [] for stage in Stage}
        self._counter = 0
        for stage, hook in _DEFAULTS.items():
            self.add_hook(stage, hook)

    def add_hook(self, stage: Stage, hook: Hook, order: int = 0) -> None:
        """Register hook to run during stage (a :class:`Stage`; its string value is also accepted)."""
        if not isinstance(order, int) or isinstance(order, bool):
            raise TypeError("order must be an integer")
        self._hooks[Stage(stage)].append((order, self._counter, hook))
        self._hooks[Stage(stage)].sort(key=lambda entry: (entry[0], entry[1]))
        self._counter += 1

    def hooks(self, stage: Stage) -> list[Hook]:
        """The hooks of stage, in the order they run."""
        return [hook for _, _, hook in self._hooks[Stage(stage)]]

    def resolve(self, request: CheckRequest, rng: RandomSource | None = None) -> CheckResult:
        """Run request through every stage and return the check result."""
        resolution = Resolution(request, rng or SystemRandom())
        for stage in Stage:
            for _, _, hook in self._hooks[stage]:
                hook(resolution)
        assert resolution.result is not None, "the finalize stage did not produce a result"
        return resolution.result


def resolve_check(request: CheckRequest, rng: RandomSource | None = None) -> CheckResult:
    """Resolve request with the default pipeline."""
    return Pipeline().resolve(request, rng)
