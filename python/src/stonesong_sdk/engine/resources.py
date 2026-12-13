"""Resources: quantities that are spent and restored. See ``spec/engine.md``."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from stonesong_sdk.engine._common import in_safe_range, is_safe_int
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng.source import MAX_SAFE_INTEGER

__all__ = ["Resource", "ResourceChange"]


@dataclass(frozen=True, slots=True)
class ResourceChange:
    """The outcome of changing a resource."""

    before: int
    after: int
    requested: int
    applied: int

    def to_dict(self) -> dict[str, int]:
        return {"before": self.before, "after": self.after, "requested": self.requested, "applied": self.applied}


class Resource:
    """A clamped quantity, such as hit points.

        >>> from stonesong_sdk.engine import Resource
        >>> hp = Resource(maximum=12)
        >>> hp.change(-20).applied
        -12

    Raises:
        SpecError: ``invalid_definition`` for an invalid range.
    """

    __slots__ = ("_current", "_maximum", "_minimum")

    def __init__(self, maximum: int, current: int | None = None, minimum: int = 0) -> None:
        current = maximum if current is None else current
        if not all(is_safe_int(v) for v in (maximum, current, minimum)):
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        if minimum > maximum or maximum - minimum > MAX_SAFE_INTEGER:
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        self._minimum = minimum
        self._maximum = maximum
        self._current = max(minimum, min(current, maximum))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Resource:
        if not isinstance(data, Mapping) or set(data) - {"current", "minimum", "maximum"} or "maximum" not in data:
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        return cls(data["maximum"], data.get("current"), data.get("minimum", 0))

    def to_dict(self) -> dict[str, int]:
        return {"current": self._current, "minimum": self._minimum, "maximum": self._maximum}

    @property
    def current(self) -> int:
        return self._current

    @property
    def minimum(self) -> int:
        return self._minimum

    @property
    def maximum(self) -> int:
        return self._maximum

    def change(self, amount: int) -> ResourceChange:
        """Add amount (negative to spend), clamped to the range."""
        if not is_safe_int(amount):
            raise SpecError(ErrorCode.INVALID_AMOUNT)
        return self._apply(amount)

    def set(self, amount: int) -> ResourceChange:
        """Set the amount, clamped to the range."""
        if not is_safe_int(amount):
            raise SpecError(ErrorCode.INVALID_AMOUNT)
        return self._apply(amount - self._current)

    def _apply(self, requested: int) -> ResourceChange:
        if not in_safe_range(requested):
            raise SpecError(ErrorCode.OVERFLOW)
        before = self._current
        after = max(self._minimum, min(before + requested, self._maximum))
        self._current = after
        return ResourceChange(before, after, requested, after - before)

    def __repr__(self) -> str:
        return f"Resource(current={self._current}, minimum={self._minimum}, maximum={self._maximum})"
