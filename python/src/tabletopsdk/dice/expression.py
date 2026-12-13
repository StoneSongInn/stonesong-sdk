"""The public :class:`Expression` type and the :func:`roll` shortcut."""

from __future__ import annotations

from collections.abc import Mapping

from tabletopsdk.dice._parser import parse
from tabletopsdk.dice.nodes import DiceNode, EvaluationContext, Node
from tabletopsdk.dice.result import RollResult
from tabletopsdk.errors import ErrorCode, SpecError
from tabletopsdk.rng import RandomSource, SystemRandom
from tabletopsdk.rng.source import MAX_SAFE_INTEGER

__all__ = ["Expression", "roll"]


class Expression:
    """A parsed dice expression or formula. See ``spec/expressions.md``.

    Parse once, evaluate many times:

        >>> from tabletopsdk.dice import Expression
        >>> from tabletopsdk.rng import Xoshiro128StarStar
        >>> attack = Expression.parse("1d20 + bonus")
        >>> attack.evaluate(Xoshiro128StarStar(42), {"bonus": 5}).total
        20
    """

    __slots__ = ("_root", "_text")

    def __init__(self, text: str, root: Node) -> None:
        self._text = text
        self._root = root

    @classmethod
    def parse(cls, text: str) -> Expression:
        """Parse ``text``.

        Raises:
            SpecError: A parse error from ``spec/expressions.md``.
        """
        if not isinstance(text, str):
            raise TypeError("expression must be a string")
        return cls(text, parse(text))

    @property
    def text(self) -> str:
        """The expression exactly as given."""
        return self._text

    @property
    def root(self) -> Node:
        """The root node of the expression tree."""
        return self._root

    def canonical(self) -> str:
        """Return the canonical form, for example ``((-2d6) + (3 * 4))``."""
        return self._root.canonical()

    def variables(self) -> tuple[str, ...]:
        """Return the names of the variables the expression uses, sorted."""
        return tuple(sorted(self._root.variables()))

    def dice_nodes(self) -> tuple[DiceNode, ...]:
        """Return the expression's dice terms, in evaluation order."""
        return tuple(node for node in self._root.walk() if isinstance(node, DiceNode))

    def evaluate(self, rng: RandomSource | None = None, variables: Mapping[str, int] | None = None) -> RollResult:
        """Roll the dice and compute the total.

        Args:
            rng: Source of randomness. Defaults to a new :class:`SystemRandom`.
            variables: Values for the expression's variables.

        Raises:
            SpecError: An evaluation error from ``spec/expressions.md``, or
                ``invalid_variable`` if a value is not an integer within
                ``[-(2^53 - 1), 2^53 - 1]``.
        """
        values = dict(variables or {})
        for value in values.values():
            if not isinstance(value, int) or isinstance(value, bool) or abs(value) > MAX_SAFE_INTEGER:
                raise SpecError(ErrorCode.INVALID_VARIABLE)
        context = EvaluationContext(rng or SystemRandom(), values)
        total = self._root.evaluate(context)
        return RollResult(self._text, total, tuple(context.dice))

    def __str__(self) -> str:
        return self._text

    def __repr__(self) -> str:
        return f"Expression({self._text!r})"


def roll(text: str, rng: RandomSource | None = None, variables: Mapping[str, int] | None = None) -> RollResult:
    """Parse and evaluate ``text`` in one step.

        >>> from tabletopsdk.dice import roll
        >>> roll("2d6 + 3").total  # doctest: +SKIP
        10
    """
    return Expression.parse(text).evaluate(rng, variables)
