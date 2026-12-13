"""Modifiers and how they combine. See "Modifiers" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from stonesong_sdk.dice import Expression
from stonesong_sdk.engine._common import evaluate_dice_free, in_safe_range, is_name, is_safe_int, parse, require_no_dice
from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = ["Modifier", "ModifierOutcome", "ModifierTarget", "Operation", "Target", "TargetKind", "apply_modifiers"]


class Operation(StrEnum):
    """Modifier operations, listed in the order of their phases.

    ``TAG`` marks a check or damage roll instead of changing a number; it comes
    before every phase and is ignored for stats and values.
    """

    SET = "set"
    ADD = "add"
    MULTIPLY = "multiply"
    DIVIDE = "divide"
    MINIMUM = "minimum"
    MAXIMUM = "maximum"
    TAG = "tag"

    @property
    def phase(self) -> int:
        """Zero-based phase in which this operation applies; ``-1`` for ``TAG``."""
        return -1 if self is Operation.TAG else _PHASES.index(self)

    @property
    def numeric(self) -> bool:
        """Whether this operation changes a number (every operation but ``TAG``)."""
        return self is not Operation.TAG

    @property
    def allows_dice_in_checks(self) -> bool:
        """Whether a check modifier with this operation may contain dice."""
        return self in (Operation.SET, Operation.ADD)


_PHASES = [operation for operation in Operation if operation is not Operation.TAG]
_OPERATIONS = list(Operation)
_FIELDS = frozenset({"id", "source", "target", "operation", "value", "priority", "group"})


@dataclass(frozen=True, slots=True)
class Target:
    """What a modifier can apply to: a stat or check, by name and tags."""

    name: str
    tags: frozenset[str] = field(default_factory=frozenset)


class TargetKind(StrEnum):
    """Whether a modifier targets one stat or check by name, or every one with a tag."""

    NAME = "name"
    TAG = "tag"


@dataclass(frozen=True, slots=True)
class ModifierTarget:
    """What a modifier applies to: a stat or check name, or a tag.

    Serialized as text: ``"armor_class"`` or ``"#attack"``. Validated when a
    :class:`Modifier` is created.

        >>> from stonesong_sdk.engine import ModifierTarget
        >>> str(ModifierTarget.tagged("attack"))
        '#attack'
        >>> ModifierTarget.parse("#attack") == ModifierTarget.tagged("attack")
        True
    """

    kind: TargetKind
    value: str

    @classmethod
    def named(cls, name: str) -> ModifierTarget:
        """Target the stat or check called name."""
        return cls(TargetKind.NAME, name)

    @classmethod
    def tagged(cls, tag: str) -> ModifierTarget:
        """Target every stat or check with tag."""
        return cls(TargetKind.TAG, tag)

    @classmethod
    def parse(cls, text: str) -> ModifierTarget:
        """Read the serialized form: a name, or ``#`` and a tag."""
        return cls.tagged(text[1:]) if text.startswith("#") else cls.named(text)

    def matches(self, target: Target) -> bool:
        """Whether target is a stat or check this refers to."""
        if self.kind is TargetKind.TAG:
            return self.value in target.tags
        return self.value == target.name

    def __str__(self) -> str:
        return f"#{self.value}" if self.kind is TargetKind.TAG else self.value


@dataclass(frozen=True, slots=True, init=False)
class Modifier:
    """A change to a value, and why. Validated on creation.

    Args:
        id: Identifies the modifier in results.
        target: A :class:`ModifierTarget`. The serialized text form
            (``"armor_class"``, ``"#attack"``) is also accepted.
        operation: An :class:`Operation`. Its string value is also accepted.
        value: Expression text, evaluated with the target's variables; for
            ``TAG``, a name. :attr:`text` keeps it as given; :attr:`value` is
            the parsed expression, or ``None`` for ``TAG``.
        source: What produced the modifier, for display.
        priority: Breaks ties in groups and among ``set`` modifiers.
        group: Modifiers sharing a group do not stack.

    Raises:
        SpecError: ``invalid_modifier``, or the parse error of ``value``.
    """

    id: str
    target: ModifierTarget
    operation: Operation
    value: Expression | None
    text: str
    source: str
    priority: int
    group: str | None

    def __init__(
        self,
        id: str,
        target: ModifierTarget,
        operation: Operation,
        value: str,
        *,
        source: str = "",
        priority: int = 0,
        group: str | None = None,
    ) -> None:
        invalid = SpecError(ErrorCode.INVALID_MODIFIER, subject=id if isinstance(id, str) else None)
        if not is_name(id):
            raise invalid
        if isinstance(target, str):
            target = ModifierTarget.parse(target)
        if not isinstance(target, ModifierTarget) or target.kind not in list(TargetKind) or not is_name(target.value):
            raise invalid
        if operation not in _OPERATIONS:
            raise invalid
        if not isinstance(source, str) or not is_safe_int(priority):
            raise invalid
        if group is not None and not is_name(group):
            raise invalid
        if operation == Operation.TAG:
            if not is_name(value):
                raise invalid
            expression = None
        else:
            expression = parse(value, id, invalid)
        for name, attribute in (
            ("id", id), ("target", target), ("operation", Operation(operation)), ("value", expression), ("text", value),
            ("source", source), ("priority", priority), ("group", group),
        ):
            object.__setattr__(self, name, attribute)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Modifier:
        """Create a modifier from its serialized form."""
        raw_id = data.get("id") if isinstance(data, Mapping) else None
        invalid = SpecError(ErrorCode.INVALID_MODIFIER, subject=raw_id if isinstance(raw_id, str) else None)
        if not isinstance(data, Mapping) or set(data) - _FIELDS:
            raise invalid
        if any(key not in data for key in ("id", "target", "operation", "value")):
            raise invalid
        return cls(
            data["id"], data["target"], data["operation"], data["value"],
            source=data.get("source", ""), priority=data.get("priority", 0), group=data.get("group"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "source": self.source, "target": str(self.target), "operation": self.operation.value,
            "value": self.text, "priority": self.priority, "group": self.group,
        }

    def matches(self, target: Target) -> bool:
        """Whether this modifier applies to target."""
        return self.target.matches(target)


@dataclass(frozen=True, slots=True)
class ModifierOutcome:
    """A value after modifiers, with the ids applied and suppressed."""

    value: int
    applied: tuple[str, ...]
    suppressed: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "applied": list(self.applied), "suppressed": list(self.suppressed)}


def select(modifiers: Sequence[Modifier]) -> tuple[list[Modifier], list[Modifier]]:
    """Apply groups and ``set`` selection to matching modifiers.

    Returns the effective modifiers in application order and the suppressed
    ones in listed order.
    """
    suppressed: set[int] = set()

    def winner(indexes: list[int]) -> int:
        return min(indexes, key=lambda i: (-modifiers[i].priority, i))

    groups: dict[str, list[int]] = {}
    for i, modifier in enumerate(modifiers):
        if modifier.group is not None:
            groups.setdefault(modifier.group, []).append(i)
    for members in groups.values():
        keep = winner(members)
        suppressed.update(i for i in members if i != keep)
    sets = [i for i, m in enumerate(modifiers) if m.operation is Operation.SET and i not in suppressed]
    if sets:
        keep = winner(sets)
        suppressed.update(i for i in sets if i != keep)
    effective = sorted((i for i in range(len(modifiers)) if i not in suppressed), key=lambda i: (modifiers[i].operation.phase, i))
    return [modifiers[i] for i in effective], [modifiers[i] for i in sorted(suppressed)]


def apply_operation(value: int, modifier: Modifier, amount: int) -> int:
    """Apply one non-``set`` modifier whose value evaluated to amount."""
    operation = modifier.operation
    if operation is Operation.ADD:
        result = value + amount
    elif operation is Operation.MULTIPLY:
        result = value * amount
    elif operation is Operation.DIVIDE:
        if amount <= 0:
            raise SpecError(ErrorCode.INVALID_MODIFIER, subject=modifier.id)
        result = value // amount
    elif operation is Operation.MINIMUM:
        result = max(value, amount)
    elif operation is Operation.MAXIMUM:
        result = min(value, amount)
    else:  # pragma: no cover - set is handled by callers
        raise AssertionError(operation)
    if not in_safe_range(result):
        raise SpecError(ErrorCode.OVERFLOW, subject=modifier.id)
    return result


def apply_dice_free(base: int, effective: Iterable[Modifier], variables: Mapping[str, int]) -> int:
    """Apply effective numeric modifiers in application order; ``set`` replaces base."""
    value = base
    for modifier in effective:
        assert modifier.value is not None, "tag modifiers are filtered out before applying"
        amount = evaluate_dice_free(modifier.value, variables, modifier.id)
        value = amount if modifier.operation is Operation.SET else apply_operation(value, modifier, amount)
    return value


def apply_modifiers(
    target: Target,
    base: int,
    modifiers: Iterable[Modifier],
    variables: Mapping[str, int] | None = None,
) -> ModifierOutcome:
    """Apply the modifiers matching target to base, without dice.

        >>> from stonesong_sdk.engine import Modifier, ModifierTarget, Operation, Target, apply_modifiers
        >>> bonus = Modifier("ring", ModifierTarget.named("armor_class"), Operation.ADD, "1")
        >>> apply_modifiers(Target("armor_class"), 15, [bonus]).value
        16

    Raises:
        SpecError: ``dice_not_allowed`` for a matching modifier with dice, or
            an error from evaluating or applying a modifier.
    """
    matching = [m for m in modifiers if m.operation.numeric and m.matches(target)]
    for modifier in matching:
        require_no_dice(modifier.value, modifier.id)
    effective, suppressed = select(matching)
    value = apply_dice_free(base, effective, dict(variables or {}))
    return ModifierOutcome(value, tuple(m.id for m in effective), tuple(m.id for m in suppressed))
