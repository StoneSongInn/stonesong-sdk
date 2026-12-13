"""Expression tree nodes. Each node renders and evaluates itself."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field

from stonesong_sdk.dice.result import DiceRoll, DieRoll, Selector
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import RandomSource
from stonesong_sdk.rng.source import MAX_SAFE_INTEGER

__all__ = [
    "BinaryNode",
    "CallNode",
    "DiceNode",
    "EvaluationContext",
    "FUNCTIONS",
    "Node",
    "NumberNode",
    "UnaryNode",
    "VariableNode",
]


@dataclass(slots=True)
class EvaluationContext:
    """State shared by the nodes of one evaluation."""

    rng: RandomSource
    variables: Mapping[str, int]
    dice: list[DiceRoll] = field(default_factory=list)


def _checked(value: int, position: int) -> int:
    if not -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER:
        raise SpecError(ErrorCode.OVERFLOW, position)
    return value


class Node(ABC):
    """A node of a parsed expression."""

    position: int

    @abstractmethod
    def evaluate(self, context: EvaluationContext) -> int:
        """Compute this node's value, rolling dice from ``context.rng``."""

    @abstractmethod
    def canonical(self) -> str:
        """Return this node's canonical text form."""

    def variables(self) -> set[str]:
        """Return the names of the variables this node refers to."""
        return set()

    def children(self) -> tuple[Node, ...]:
        """Return this node's operands, in evaluation order."""
        return ()

    def walk(self) -> Iterator[Node]:
        """Yield this node and its descendants, depth-first in evaluation order."""
        yield self
        for child in self.children():
            yield from child.walk()


@dataclass(frozen=True, slots=True)
class NumberNode(Node):
    value: int
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        return self.value

    def canonical(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class VariableNode(Node):
    name: str
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        try:
            return context.variables[self.name]
        except KeyError:
            raise SpecError(ErrorCode.UNKNOWN_VARIABLE, self.position) from None

    def canonical(self) -> str:
        return self.name

    def variables(self) -> set[str]:
        return {self.name}


@dataclass(frozen=True, slots=True)
class DiceNode(Node):
    count: int
    sides: int
    selector: Selector | None
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        values = [context.rng.int_between(1, self.sides) for _ in range(self.count)]
        kept = self.selector.kept(values) if self.selector else [True] * self.count
        subtotal = sum(v for v, k in zip(values, kept) if k)
        context.dice.append(
            DiceRoll(
                notation=self.canonical(),
                position=self.position,
                count=self.count,
                sides=self.sides,
                selector=self.selector,
                rolls=tuple(DieRoll(v, k) for v, k in zip(values, kept)),
                subtotal=subtotal,
            )
        )
        return _checked(subtotal, self.position)

    def canonical(self) -> str:
        suffix = f"{self.selector.mode.short}{self.selector.count}" if self.selector else ""
        return f"{self.count}d{self.sides}{suffix}"


@dataclass(frozen=True, slots=True)
class UnaryNode(Node):
    operator: str
    operand: Node
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        value = self.operand.evaluate(context)
        return _checked(-value if self.operator == "-" else value, self.position)

    def canonical(self) -> str:
        return f"({self.operator}{self.operand.canonical()})"

    def variables(self) -> set[str]:
        return self.operand.variables()

    def children(self) -> tuple[Node, ...]:
        return (self.operand,)


@dataclass(frozen=True, slots=True)
class BinaryNode(Node):
    operator: str
    left: Node
    right: Node
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        a = self.left.evaluate(context)
        b = self.right.evaluate(context)
        if self.operator == "+":
            result = a + b
        elif self.operator == "-":
            result = a - b
        elif self.operator == "*":
            result = a * b
        else:
            if b == 0:
                raise SpecError(ErrorCode.DIVISION_BY_ZERO, self.position)
            result = a // b  # rounds toward negative infinity
        return _checked(result, self.position)

    def canonical(self) -> str:
        return f"({self.left.canonical()} {self.operator} {self.right.canonical()})"

    def variables(self) -> set[str]:
        return self.left.variables() | self.right.variables()

    def children(self) -> tuple[Node, ...]:
        return (self.left, self.right)


#: Built-in functions: name -> (minimum arguments, maximum or None, implementation).
#: Implementations receive the evaluated arguments as one list.
FUNCTIONS: dict[str, tuple[int, int | None, Callable[[list[int]], int]]] = {
    "min": (1, None, min),
    "max": (1, None, max),
    "abs": (1, 1, lambda args: abs(args[0])),
    "clamp": (3, 3, lambda args: max(args[1], min(args[0], args[2]))),
}


@dataclass(frozen=True, slots=True)
class CallNode(Node):
    name: str
    arguments: tuple[Node, ...]
    position: int

    def evaluate(self, context: EvaluationContext) -> int:
        values = [argument.evaluate(context) for argument in self.arguments]
        function = FUNCTIONS[self.name][2]
        return _checked(function(values), self.position)

    def canonical(self) -> str:
        return f"{self.name}({', '.join(argument.canonical() for argument in self.arguments)})"

    def variables(self) -> set[str]:
        return set().union(*(argument.variables() for argument in self.arguments))

    def children(self) -> tuple[Node, ...]:
        return self.arguments
