"""Validation and evaluation helpers shared by the engine modules."""

from __future__ import annotations

import re
from collections.abc import Mapping

from stonesong_sdk.dice import Expression
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource
from stonesong_sdk.rng.source import MAX_SAFE_INTEGER

_NAME = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")


def is_name(value: object) -> bool:
    """Whether value is a valid name (the expression IDENTIFIER rule)."""
    return isinstance(value, str) and _NAME.fullmatch(value) is not None


def is_safe_int(value: object) -> bool:
    """Whether value is an integer within [-(2^53 - 1), 2^53 - 1] (bools excluded)."""
    return isinstance(value, int) and not isinstance(value, bool) and -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER


def in_safe_range(value: int) -> bool:
    return -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER


def parse(text: object, subject: str | None, invalid: SpecError) -> Expression:
    """Parse expression text, attaching subject to parse errors."""
    if not isinstance(text, str):
        raise invalid
    try:
        return Expression.parse(text)
    except SpecError as error:
        raise error.with_subject(subject) from None


def require_no_dice(expression: Expression, subject: str) -> None:
    """Raise dice_not_allowed at the first dice term, if any."""
    dice = expression.dice_nodes()
    if dice:
        raise SpecError(ErrorCode.DICE_NOT_ALLOWED, dice[0].position, subject=subject)


class _NoDice(RandomSource):
    """A random source for expressions already known to contain no dice."""

    def next_uint32(self) -> int:  # pragma: no cover - unreachable by construction
        raise AssertionError("dice-free expression rolled a die")


NO_DICE = _NoDice()


def evaluate_dice_free(expression: Expression, variables: Mapping[str, int], subject: str) -> int:
    """Evaluate a dice-free expression, attaching subject to errors."""
    try:
        return expression.evaluate(NO_DICE, variables).total
    except SpecError as error:
        raise error.with_subject(subject) from None
