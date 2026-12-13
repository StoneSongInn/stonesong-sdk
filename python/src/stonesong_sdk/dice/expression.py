"""The public :class:`Expression` type and the :func:`roll` shortcut."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from stonesong_sdk.dice._parser import parse
from stonesong_sdk.dice.nodes import BinaryNode, CallNode, DiceNode, EvaluationContext, Node, UnaryNode
from stonesong_sdk.dice.result import RollResult
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource, SystemRandom
from stonesong_sdk.rng.source import MAX_SAFE_INTEGER

__all__ = ["Expression", "roll"]


class Expression:
    """A parsed dice expression or formula. See ``spec/expressions.md``.

    Parse once, evaluate many times:

        >>> from stonesong_sdk.dice import Expression
        >>> from stonesong_sdk.rng import Xoshiro128StarStar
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

    def scale_dice(self, factor: int) -> Expression:
        """Multiply every dice term's count by factor; see "Dice transforms".

            >>> Expression.parse("1d6 + 2").scale_dice(2).text
            '(2d6 + 2)'

        Raises:
            SpecError: ``invalid_range`` for a factor below 1, or a parse error
                (such as ``dice_count_out_of_range``) in the result.
        """
        if not isinstance(factor, int) or isinstance(factor, bool) or factor < 1:
            raise SpecError(ErrorCode.INVALID_RANGE)
        return self._transform(lambda node: _dice_text(node, node.count * factor))

    def replace_dice(self, index: int, term: str) -> Expression:
        """Replace the dice term at index (evaluation order) with term.

            >>> Expression.parse("1d20 + 5").replace_dice(0, "2d20kh1").text
            '(2d20kh1 + 5)'

        Raises:
            SpecError: ``invalid_range`` if there is no dice term at index or
                term is not exactly one dice term.
        """
        dice = self.dice_nodes()
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(dice):
            raise SpecError(ErrorCode.INVALID_RANGE)
        try:
            replacement = parse(term) if isinstance(term, str) else None
        except SpecError:
            replacement = None
        if not isinstance(replacement, DiceNode):
            raise SpecError(ErrorCode.INVALID_RANGE)
        target = dice[index]
        return self._transform(lambda node: replacement.canonical() if node is target else node.canonical())

    def _transform(self, dice_text: Callable[[DiceNode], str]) -> Expression:
        return Expression.parse(_render(self._root, dice_text))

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


def _dice_text(node: DiceNode, count: int) -> str:
    suffix = f"{node.selector.mode.short}{node.selector.count}" if node.selector else ""
    return f"{count}d{node.sides}{suffix}"


def _render(node: Node, dice_text: Callable[[DiceNode], str]) -> str:
    """The canonical form, with each dice term's text given by dice_text."""
    if isinstance(node, DiceNode):
        return dice_text(node)
    if isinstance(node, UnaryNode):
        return f"({node.operator}{_render(node.operand, dice_text)})"
    if isinstance(node, BinaryNode):
        return f"({_render(node.left, dice_text)} {node.operator} {_render(node.right, dice_text)})"
    if isinstance(node, CallNode):
        return f"{node.name}({', '.join(_render(argument, dice_text) for argument in node.arguments)})"
    return node.canonical()


def roll(text: str, rng: RandomSource | None = None, variables: Mapping[str, int] | None = None) -> RollResult:
    """Parse and evaluate ``text`` in one step.

        >>> from stonesong_sdk.dice import roll
        >>> roll("2d6 + 3").total  # doctest: +SKIP
        10
    """
    return Expression.parse(text).evaluate(rng, variables)
