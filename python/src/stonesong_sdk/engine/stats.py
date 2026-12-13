"""Stats and stat blocks. See "Stats" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from stonesong_sdk.dice import Expression
from stonesong_sdk.engine._common import evaluate_dice_free, is_name, is_safe_int, parse, require_no_dice
from stonesong_sdk.engine.modifiers import Modifier, ModifierOutcome, Target, apply_dice_free, select
from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = ["Stat", "StatBlock"]

_FIELDS = frozenset({"base", "formula", "tags"})


@dataclass(frozen=True, slots=True, init=False)
class Stat:
    """A named integer: either a fixed base or a dice-free formula.

    Raises:
        SpecError: ``invalid_definition``, ``dice_not_allowed``, or the parse
            error of ``formula``, with the stat's name as subject.
    """

    name: str
    base: int | None
    formula: Expression | None
    tags: frozenset[str]

    def __init__(self, name: str, *, base: int | None = None, formula: str | None = None, tags: Iterable[str] = ()) -> None:
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        tag_list = list(tags) if isinstance(tags, (list, tuple, set, frozenset)) else None
        if not is_name(name) or (base is None) == (formula is None):
            raise invalid
        if tag_list is None or not all(is_name(tag) for tag in tag_list):
            raise invalid
        expression = None
        if base is not None:
            if not is_safe_int(base):
                raise invalid
        else:
            expression = parse(formula, name, invalid)
            require_no_dice(expression, name)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "base", base)
        object.__setattr__(self, "formula", expression)
        object.__setattr__(self, "tags", frozenset(tag_list))

    @property
    def target(self) -> Target:
        return Target(self.name, self.tags)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"base": self.base} if self.formula is None else {"formula": self.formula.text}
        if self.tags:
            data["tags"] = sorted(self.tags)
        return data


class StatBlock:
    """A set of stats, resolved together with modifiers.

        >>> from stonesong_sdk.engine import Modifier, ModifierTarget, Operation, StatBlock
        >>> block = StatBlock.from_dict({"stats": {
        ...     "strength": {"base": 15},
        ...     "strength_mod": {"formula": "(strength - 10) / 2"},
        ... }})
        >>> belt = Modifier("belt", ModifierTarget.named("strength"), Operation.SET, "21")
        >>> block.resolve([belt])["strength_mod"].value
        5
    """

    __slots__ = ("_stats",)

    def __init__(self, stats: Iterable[Stat]) -> None:
        by_name: dict[str, Stat] = {}
        for stat in stats:
            if stat.name in by_name:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=stat.name)
            by_name[stat.name] = stat
        self._stats = {name: by_name[name] for name in sorted(by_name)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StatBlock:
        """Create a stat block from its serialized form, validating stats in name order."""
        if not isinstance(data, Mapping) or set(data) != {"stats"} or not isinstance(data["stats"], Mapping):
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        stats = []
        for name in sorted(data["stats"]):
            spec = data["stats"][name]
            if not isinstance(spec, Mapping) or set(spec) - _FIELDS:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
            stats.append(Stat(name, base=spec.get("base"), formula=spec.get("formula"), tags=spec.get("tags", ())))
        return cls(stats)

    def to_dict(self) -> dict[str, Any]:
        return {"stats": {name: stat.to_dict() for name, stat in self._stats.items()}}

    @property
    def stats(self) -> Mapping[str, Stat]:
        """The stats, by name, in name order."""
        return dict(self._stats)

    def resolve(self, modifiers: Iterable[Modifier] = ()) -> dict[str, ModifierOutcome]:
        """Resolve every stat with the given modifiers, in name order.

        Raises:
            SpecError: In the order ``spec/engine.md`` defines: dice in
                modifiers, cycles, then evaluation errors.
        """
        modifier_list = list(modifiers)
        stats = self._stats
        matching = {name: [m for m in modifier_list if m.operation.numeric and m.matches(stat.target)] for name, stat in stats.items()}

        for name in stats:
            for modifier in matching[name]:
                require_no_dice(modifier.value, modifier.id)

        dependencies: dict[str, list[str]] = {}
        for name, stat in stats.items():
            used = set(stat.formula.variables()) if stat.formula else set()
            for modifier in matching[name]:
                used.update(modifier.value.variables())
            dependencies[name] = sorted(used & stats.keys())
        cyclic = [name for name in stats if _reaches(name, name, dependencies)]
        if cyclic:
            raise SpecError(ErrorCode.CIRCULAR_DEPENDENCY, subject=cyclic[0])

        results: dict[str, ModifierOutcome] = {}

        def resolve(name: str) -> int:
            if name in results:
                return results[name].value
            for dependency in dependencies[name]:
                resolve(dependency)
            variables = {d: results[d].value for d in dependencies[name]}
            stat = stats[name]
            base = stat.base if stat.formula is None else evaluate_dice_free(stat.formula, variables, name)
            effective, suppressed = select(matching[name])
            value = apply_dice_free(base, effective, variables)  # type: ignore[arg-type]
            results[name] = ModifierOutcome(value, tuple(m.id for m in effective), tuple(m.id for m in suppressed))
            return value

        for name in stats:
            resolve(name)
        return {name: results[name] for name in stats}


def _reaches(start: str, goal: str, dependencies: Mapping[str, list[str]]) -> bool:
    seen: set[str] = set()
    pending = list(dependencies[start])
    while pending:
        name = pending.pop()
        if name == goal:
            return True
        if name not in seen:
            seen.add(name)
            pending.extend(dependencies[name])
    return False
