"""Check requests and results. See "Checks" in ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from stonesong_sdk.dice import Expression, RollResult
from stonesong_sdk.engine._common import is_name, is_safe_int, parse
from stonesong_sdk.engine.modifiers import Modifier, Target
from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = ["CheckRequest", "CheckResult", "Comparator"]

_FIELDS = frozenset({"name", "tags", "roll", "target_number", "comparator", "modifiers", "variables"})


class Comparator(StrEnum):
    """How a check's total is compared with its target number."""

    AT_LEAST = "at_least"
    GREATER_THAN = "greater_than"
    AT_MOST = "at_most"
    LESS_THAN = "less_than"
    EQUAL = "equal"

    def compare(self, total: int, target_number: int) -> bool:
        if self is Comparator.AT_LEAST:
            return total >= target_number
        if self is Comparator.GREATER_THAN:
            return total > target_number
        if self is Comparator.AT_MOST:
            return total <= target_number
        if self is Comparator.LESS_THAN:
            return total < target_number
        return total == target_number


class CheckRequest:
    """A request to roll a check. Validated on creation.

    The request is mutable so that ``build`` and ``modify`` hooks can adjust
    it; assigning an invalid value to an attribute is not re-validated.
    ``comparator`` takes a :class:`Comparator`; its string value is also
    accepted.

    Raises:
        SpecError: ``invalid_definition``, ``invalid_variable``, or the parse
            error of ``roll``, with the check's name as subject.
    """

    def __init__(
        self,
        name: str,
        roll: str,
        *,
        tags: Iterable[str] = (),
        target_number: int | None = None,
        comparator: Comparator = Comparator.AT_LEAST,
        modifiers: Iterable[Modifier] = (),
        variables: Mapping[str, int] | None = None,
    ) -> None:
        subject = name if is_name(name) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=subject)
        if subject is None:
            raise invalid
        tag_list = list(tags) if isinstance(tags, (list, tuple, set, frozenset)) else None
        if tag_list is None or not all(is_name(tag) for tag in tag_list):
            raise invalid
        if not isinstance(roll, str):
            raise invalid
        if target_number is not None and not is_safe_int(target_number):
            raise invalid
        if comparator not in list(Comparator):
            raise invalid
        self.name: str = name
        self.tags: frozenset[str] = frozenset(tag_list)
        self.roll: Expression = parse(roll, name, invalid)
        self.target_number: int | None = target_number
        self.comparator: Comparator = Comparator(comparator)
        self.modifiers: list[Modifier] = list(modifiers)
        values = dict(variables or {})
        if not all(is_safe_int(v) for v in values.values()):
            raise SpecError(ErrorCode.INVALID_VARIABLE, subject=name)
        self.variables: dict[str, int] = values

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CheckRequest:
        """Create a request from its serialized form."""
        name = data.get("name") if isinstance(data, Mapping) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if is_name(name) else None)
        if not isinstance(data, Mapping) or not is_name(name) or set(data) - _FIELDS or "roll" not in data:
            raise invalid
        variables = data.get("variables", {})
        modifiers = data.get("modifiers", [])
        if not isinstance(variables, Mapping) or not isinstance(modifiers, list):
            raise invalid
        return cls(
            data["name"],
            data["roll"],
            tags=data.get("tags", ()),
            target_number=data.get("target_number"),
            comparator=data.get("comparator", Comparator.AT_LEAST),
            modifiers=[Modifier.from_dict(m) for m in modifiers],
            variables=variables,
        )

    @property
    def target(self) -> Target:
        return Target(self.name, self.tags)


@dataclass(frozen=True, slots=True)
class CheckResult:
    """The outcome of a check."""

    name: str
    expression: str
    roll: RollResult
    total: int
    target_number: int | None
    comparator: Comparator
    success: bool | None
    margin: int | None
    applied: tuple[str, ...]
    suppressed: tuple[str, ...]
    tags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return the serialized form defined in ``spec/engine.md``."""
        return {
            "name": self.name,
            "expression": self.expression,
            "roll": self.roll.to_dict(),
            "total": self.total,
            "target_number": self.target_number,
            "comparator": self.comparator.value,
            "success": self.success,
            "margin": self.margin,
            "applied": list(self.applied),
            "suppressed": list(self.suppressed),
            "tags": list(self.tags),
        }
