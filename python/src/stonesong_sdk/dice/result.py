"""Roll results. Serialized form: ``spec/schemas/roll-result.schema.json``."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

__all__ = ["DiceRoll", "DieRoll", "RollResult", "Selector", "SelectorMode"]


class SelectorMode(StrEnum):
    """Which dice a :class:`Selector` keeps or drops."""

    KEEP_HIGHEST = "keep_highest"
    KEEP_LOWEST = "keep_lowest"
    DROP_HIGHEST = "drop_highest"
    DROP_LOWEST = "drop_lowest"

    @property
    def short(self) -> str:
        """The canonical notation suffix: ``kh``, ``kl``, ``dh``, or ``dl``."""
        return {"keep_highest": "kh", "keep_lowest": "kl", "drop_highest": "dh", "drop_lowest": "dl"}[self.value]


@dataclass(frozen=True, slots=True)
class Selector:
    """Keeps or drops some dice of a term, such as ``kh3`` in ``4d6kh3``."""

    mode: SelectorMode
    count: int

    def kept(self, values: list[int]) -> list[bool]:
        """Return, for each rolled value, whether it is kept.

        Ties go to the die rolled earlier, as ``spec/expressions.md`` requires.
        """
        mode, n = self.mode, self.count
        if mode is SelectorMode.DROP_HIGHEST:
            mode, n = SelectorMode.KEEP_LOWEST, len(values) - n
        elif mode is SelectorMode.DROP_LOWEST:
            mode, n = SelectorMode.KEEP_HIGHEST, len(values) - n
        sign = -1 if mode is SelectorMode.KEEP_HIGHEST else 1
        ranked = sorted(range(len(values)), key=lambda i: (sign * values[i], i))
        keep = set(ranked[:n])
        return [i in keep for i in range(len(values))]

    def to_dict(self) -> dict[str, Any]:
        return {"mode": self.mode.value, "count": self.count}


@dataclass(frozen=True, slots=True)
class DieRoll:
    """One rolled die."""

    value: int
    kept: bool

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "kept": self.kept}


@dataclass(frozen=True, slots=True)
class DiceRoll:
    """The outcome of one dice term, such as ``4d6kh3``."""

    notation: str
    position: int
    count: int
    sides: int
    selector: Selector | None
    rolls: tuple[DieRoll, ...]
    subtotal: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "notation": self.notation,
            "position": self.position,
            "count": self.count,
            "sides": self.sides,
            "selector": self.selector.to_dict() if self.selector else None,
            "rolls": [roll.to_dict() for roll in self.rolls],
            "subtotal": self.subtotal,
        }


@dataclass(frozen=True, slots=True)
class RollResult:
    """The result of evaluating an expression."""

    expression: str
    total: int
    dice: tuple[DiceRoll, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return the serialized form defined by the RollResult schema."""
        return {
            "expression": self.expression,
            "total": self.total,
            "dice": [term.to_dict() for term in self.dice],
        }
