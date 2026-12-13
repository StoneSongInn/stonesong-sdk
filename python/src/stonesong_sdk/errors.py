"""Errors defined by the stonesong-sdk specification.

Every failure the specification describes is raised as a :class:`SpecError`
carrying a stable :class:`ErrorCode` and, where the specification defines one,
a zero-based character ``position`` in the input expression.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = ["ErrorCode", "SpecError"]


class ErrorCode(StrEnum):
    """Error codes from the specification (``spec/``)."""

    # Random number generation
    INVALID_SEED = "invalid_seed"
    INVALID_RANGE = "invalid_range"

    # Expression parsing
    UNEXPECTED_CHARACTER = "unexpected_character"
    EXPRESSION_TOO_LONG = "expression_too_long"
    EMPTY_EXPRESSION = "empty_expression"
    INVALID_TOKEN = "invalid_token"
    NUMBER_OUT_OF_RANGE = "number_out_of_range"
    DICE_COUNT_OUT_OF_RANGE = "dice_count_out_of_range"
    DICE_SIDES_OUT_OF_RANGE = "dice_sides_out_of_range"
    SELECTOR_COUNT_OUT_OF_RANGE = "selector_count_out_of_range"
    UNKNOWN_FUNCTION = "unknown_function"
    WRONG_ARGUMENT_COUNT = "wrong_argument_count"
    RESERVED_NAME = "reserved_name"
    UNEXPECTED_TOKEN = "unexpected_token"
    UNEXPECTED_END = "unexpected_end"

    # Expression evaluation
    UNKNOWN_VARIABLE = "unknown_variable"
    INVALID_VARIABLE = "invalid_variable"
    DIVISION_BY_ZERO = "division_by_zero"
    OVERFLOW = "overflow"

    # Engine
    INVALID_DEFINITION = "invalid_definition"
    INVALID_MODIFIER = "invalid_modifier"
    INVALID_AMOUNT = "invalid_amount"
    DICE_NOT_ALLOWED = "dice_not_allowed"
    CIRCULAR_DEPENDENCY = "circular_dependency"

    # Units
    UNKNOWN_RESOURCE = "unknown_resource"
    UNKNOWN_CHECK = "unknown_check"
    UNKNOWN_CONDITION = "unknown_condition"

    # Rulesets
    UNKNOWN_RULESET = "unknown_ruleset"
    UNKNOWN_ACTION = "unknown_action"
    UNKNOWN_UNIT = "unknown_unit"


class SpecError(ValueError):
    """An error defined by the specification.

    Attributes:
        code: The specification's error code.
        position: Zero-based character offset in the expression, or ``None``
            when the error has no position.
        subject: The stat, check, or modifier involved (engine errors), or
            ``None``.
    """

    def __init__(
        self,
        code: ErrorCode,
        position: int | None = None,
        message: str | None = None,
        *,
        subject: str | None = None,
    ) -> None:
        self.code = code
        self.position = position
        self.subject = subject
        within = f" in {subject}" if subject is not None else ""
        where = f" at position {position}" if position is not None else ""
        super().__init__(message or f"{code.value.replace('_', ' ')}{within}{where}")

    def with_subject(self, subject: str | None) -> SpecError:
        """Return this error with ``subject`` set, unless it already has one."""
        if self.subject is not None or subject is None:
            return self
        return SpecError(self.code, self.position, subject=subject)
