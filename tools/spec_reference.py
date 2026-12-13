"""Reference implementation of spec/rng.md and spec/expressions.md.

This module is a test oracle used by ``tools/gen_vectors.py`` to produce the
conformance vectors in ``spec/conformance/``. It favors a direct transcription
of the specification over speed or API design. It is not the Python package:
``python/src/stonesong_sdk`` is implemented independently and tested against the
vectors, so a mistake here shows up as a disagreement between the two.

Uses only the Python standard library (see ADR-0002).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

MASK32 = 0xFFFFFFFF
MASK64 = 0xFFFFFFFFFFFFFFFF
MAX_SAFE = 2**53 - 1

MAX_LENGTH = 1000
MAX_DICE_COUNT = 1000
MAX_DICE_SIDES = 1_000_000

FUNCTIONS: dict[str, tuple[int, int | None]] = {
    # name: (minimum arguments, maximum arguments or None for unlimited)
    "min": (1, None),
    "max": (1, None),
    "abs": (1, 1),
    "clamp": (3, 3),
}


class SpecError(Exception):
    """An error with a specification code and character position."""

    def __init__(self, code: str, position: int | None = None, subject: str | None = None) -> None:
        super().__init__(f"{code} at {position} in {subject}")
        self.code = code
        self.position = position
        self.subject = subject

    def with_subject(self, subject: str | None) -> SpecError:
        """Return this error with ``subject`` filled in if it has none."""
        return self if self.subject is not None else SpecError(self.code, self.position, subject)

    def to_json(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code}
        if self.position is not None:
            result["position"] = self.position
        if self.subject is not None:
            result["subject"] = self.subject
        return result


# ---------------------------------------------------------------------------
# RNG (spec/rng.md)
# ---------------------------------------------------------------------------


def _rotl32(x: int, k: int) -> int:
    return ((x << k) | (x >> (32 - k))) & MASK32


class Xoshiro128StarStar:
    def __init__(self, seed: int) -> None:
        if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= MASK64:
            raise SpecError("invalid_seed")
        x = seed

        def splitmix64_next() -> int:
            nonlocal x
            x = (x + 0x9E3779B97F4A7C15) & MASK64
            z = x
            z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
            z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
            return z ^ (z >> 31)

        a = splitmix64_next()
        b = splitmix64_next()
        self.s = [a & MASK32, a >> 32, b & MASK32, b >> 32]
        self.draws = 0

    def next_uint32(self) -> int:
        s = self.s
        result = (_rotl32((s[1] * 5) & MASK32, 7) * 9) & MASK32
        t = (s[1] << 9) & MASK32
        s[2] ^= s[0]
        s[3] ^= s[1]
        s[1] ^= s[2]
        s[0] ^= s[3]
        s[2] ^= t
        s[3] = _rotl32(s[3], 11)
        self.draws += 1
        return result

    def int_between(self, lo: int, hi: int) -> int:
        if not (-MAX_SAFE <= lo <= hi <= MAX_SAFE) or hi - lo + 1 > 2**32:
            raise SpecError("invalid_range")
        n = hi - lo + 1
        limit = 2**32 - (2**32 % n)
        while True:
            x = self.next_uint32()
            if x < limit:
                return lo + x % n


# ---------------------------------------------------------------------------
# Lexer (spec/expressions.md, "Lexing words")
# ---------------------------------------------------------------------------

WORD_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.%")
SINGLE = {"+": "op", "-": "op", "*": "op", "/": "op", "(": "lparen", ")": "rparen", ",": "comma"}
WHITESPACE = frozenset(" \t\r\n")

INTEGER_RE = re.compile(r"[0-9]+")
DICE_RE = re.compile(r"([0-9]*)d([0-9]+|%)(?:(kh|kl|dh|dl|k)([0-9]*))?", re.IGNORECASE)
IDENT_RE = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")

SELECTOR_MODES = {
    "k": "keep_highest",
    "kh": "keep_highest",
    "kl": "keep_lowest",
    "dh": "drop_highest",
    "dl": "drop_lowest",
}


@dataclass
class Token:
    kind: str  # int, dice, ident, op, lparen, rparen, comma, end
    text: str
    position: int
    value: Any = None


def lex(expression: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(expression):
        ch = expression[i]
        if ch in WHITESPACE:
            i += 1
        elif ch in SINGLE:
            tokens.append(Token(SINGLE[ch], ch, i))
            i += 1
        elif ch in WORD_CHARS:
            start = i
            while i < len(expression) and expression[i] in WORD_CHARS:
                i += 1
            tokens.append(classify_word(expression[start:i], start))
        else:
            raise SpecError("unexpected_character", i)
    tokens.append(Token("end", "", len(expression)))
    return tokens


def classify_word(word: str, position: int) -> Token:
    if INTEGER_RE.fullmatch(word):
        value = int(word)
        if value > MAX_SAFE:
            raise SpecError("number_out_of_range", position)
        return Token("int", word, position, value)

    match = DICE_RE.fullmatch(word)
    if match:
        count_text, sides_text, selector_text, selector_count_text = match.groups()
        count = int(count_text) if count_text else 1
        if not 1 <= count <= MAX_DICE_COUNT:
            raise SpecError("dice_count_out_of_range", position)
        sides = 100 if sides_text == "%" else int(sides_text)
        if not 1 <= sides <= MAX_DICE_SIDES:
            raise SpecError("dice_sides_out_of_range", position)
        selector = None
        if selector_text:
            mode = SELECTOR_MODES[selector_text.lower()]
            n = int(selector_count_text) if selector_count_text else 1
            upper = count if mode.startswith("keep") else count - 1
            if not 1 <= n <= upper:
                raise SpecError("selector_count_out_of_range", position)
            selector = {"mode": mode, "count": n}
        return Token("dice", word, position, (count, sides, selector))

    if IDENT_RE.fullmatch(word):
        return Token("ident", word, position, word)

    raise SpecError("invalid_token", position)


# ---------------------------------------------------------------------------
# Parser (spec/grammar/expression.ebnf)
# ---------------------------------------------------------------------------


@dataclass
class Node:
    kind: str  # num, dice, var, unary, binary, call
    position: int
    value: Any = None  # num: int; dice: (count, sides, selector); var/call: name; unary/binary: operator
    children: tuple[Node, ...] = ()


class Parser:
    def __init__(self, tokens: list[Token], length: int) -> None:
        self.tokens = tokens
        self.index = 0
        self.length = length

    @property
    def token(self) -> Token:
        return self.tokens[self.index]

    def advance(self) -> Token:
        token = self.tokens[self.index]
        self.index += 1
        return token

    def fail(self) -> SpecError:
        if self.token.kind == "end":
            return SpecError("unexpected_end", self.length)
        return SpecError("unexpected_token", self.token.position)

    def parse(self) -> Node:
        node = self.sum()
        if self.token.kind != "end":
            raise self.fail()
        return node

    def sum(self) -> Node:
        node = self.product()
        while self.token.kind == "op" and self.token.text in "+-":
            op = self.advance()
            node = Node("binary", op.position, op.text, (node, self.product()))
        return node

    def product(self) -> Node:
        node = self.unary()
        while self.token.kind == "op" and self.token.text in "*/":
            op = self.advance()
            node = Node("binary", op.position, op.text, (node, self.unary()))
        return node

    def unary(self) -> Node:
        if self.token.kind == "op" and self.token.text in "+-":
            op = self.advance()
            return Node("unary", op.position, op.text, (self.unary(),))
        return self.primary()

    def primary(self) -> Node:
        token = self.token
        if token.kind == "int":
            self.advance()
            return Node("num", token.position, token.value)
        if token.kind == "dice":
            self.advance()
            return Node("dice", token.position, token.value)
        if token.kind == "ident":
            self.advance()
            if self.token.kind == "lparen":
                return self.call(token)
            if token.value in FUNCTIONS:
                raise SpecError("reserved_name", token.position)
            return Node("var", token.position, token.value)
        if token.kind == "lparen":
            self.advance()
            node = self.sum()
            if self.token.kind != "rparen":
                raise self.fail()
            self.advance()
            return node
        raise self.fail()

    def call(self, name: Token) -> Node:
        if name.value not in FUNCTIONS:
            raise SpecError("unknown_function", name.position)
        self.advance()  # "("
        args = [self.sum()]
        while self.token.kind == "comma":
            self.advance()
            args.append(self.sum())
        if self.token.kind != "rparen":
            raise self.fail()
        self.advance()
        low, high = FUNCTIONS[name.value]
        if len(args) < low or (high is not None and len(args) > high):
            raise SpecError("wrong_argument_count", name.position)
        return Node("call", name.position, name.value, tuple(args))


def parse(expression: str) -> Node:
    for index, ch in enumerate(expression):
        if ord(ch) > 0x7F:
            raise SpecError("unexpected_character", index)
    if len(expression) > MAX_LENGTH:
        raise SpecError("expression_too_long", MAX_LENGTH)
    tokens = lex(expression)
    if tokens[0].kind == "end":
        raise SpecError("empty_expression", 0)
    return Parser(tokens, len(expression)).parse()


# ---------------------------------------------------------------------------
# Canonical form (spec/expressions.md, "Canonical form")
# ---------------------------------------------------------------------------


def dice_notation(value: tuple[int, int, dict[str, Any] | None]) -> str:
    count, sides, selector = value
    text = f"{count}d{sides}"
    if selector:
        short = {"keep_highest": "kh", "keep_lowest": "kl", "drop_highest": "dh", "drop_lowest": "dl"}
        text += f"{short[selector['mode']]}{selector['count']}"
    return text


def canonical(node: Node) -> str:
    if node.kind == "num":
        return str(node.value)
    if node.kind == "dice":
        return dice_notation(node.value)
    if node.kind == "var":
        return node.value
    if node.kind == "unary":
        return f"({node.value}{canonical(node.children[0])})"
    if node.kind == "binary":
        left, right = node.children
        return f"({canonical(left)} {node.value} {canonical(right)})"
    if node.kind == "call":
        return f"{node.value}({', '.join(canonical(c) for c in node.children)})"
    raise AssertionError(node.kind)


# ---------------------------------------------------------------------------
# Evaluation (spec/expressions.md, "Semantics")
# ---------------------------------------------------------------------------


def _checked(value: int, position: int) -> int:
    if not -MAX_SAFE <= value <= MAX_SAFE:
        raise SpecError("overflow", position)
    return value


def _floor_div(a: int, b: int) -> int:
    return a // b  # Python's // rounds toward negative infinity


def select_kept(values: list[int], selector: dict[str, Any] | None) -> list[bool]:
    count = len(values)
    if selector is None:
        return [True] * count
    mode, n = selector["mode"], selector["count"]
    if mode == "drop_highest":
        mode, n = "keep_lowest", count - n
    elif mode == "drop_lowest":
        mode, n = "keep_highest", count - n
    if mode == "keep_highest":
        order = sorted(range(count), key=lambda i: (-values[i], i))
    else:
        order = sorted(range(count), key=lambda i: (values[i], i))
    kept = set(order[:n])
    return [i in kept for i in range(count)]


class Evaluator:
    def __init__(self, rng: Xoshiro128StarStar, variables: dict[str, int]) -> None:
        self.rng = rng
        self.variables = variables
        self.dice: list[dict[str, Any]] = []

    def eval(self, node: Node) -> int:
        kind = node.kind
        if kind == "num":
            return node.value
        if kind == "var":
            if node.value not in self.variables:
                raise SpecError("unknown_variable", node.position)
            return self.variables[node.value]
        if kind == "dice":
            count, sides, selector = node.value
            values = [self.rng.int_between(1, sides) for _ in range(count)]
            kept = select_kept(values, selector)
            subtotal = sum(v for v, k in zip(values, kept) if k)
            self.dice.append({
                "notation": dice_notation(node.value),
                "position": node.position,
                "count": count,
                "sides": sides,
                "selector": dict(selector) if selector else None,
                "rolls": [{"value": v, "kept": k} for v, k in zip(values, kept)],
                "subtotal": subtotal,
            })
            return _checked(subtotal, node.position)
        if kind == "unary":
            operand = self.eval(node.children[0])
            return _checked(-operand if node.value == "-" else operand, node.position)
        if kind == "binary":
            left = self.eval(node.children[0])
            right = self.eval(node.children[1])
            op = node.value
            if op == "+":
                result = left + right
            elif op == "-":
                result = left - right
            elif op == "*":
                result = left * right
            else:
                if right == 0:
                    raise SpecError("division_by_zero", node.position)
                result = _floor_div(left, right)
            return _checked(result, node.position)
        if kind == "call":
            args = [self.eval(child) for child in node.children]
            name = node.value
            if name == "min":
                result = min(args)
            elif name == "max":
                result = max(args)
            elif name == "abs":
                result = abs(args[0])
            else:
                x, lo, hi = args
                result = max(lo, min(x, hi))
            return _checked(result, node.position)
        raise AssertionError(kind)


def evaluate(expression: str, seed: int, variables: dict[str, int] | None = None) -> dict[str, Any]:
    """Parse and evaluate ``expression`` with a seeded generator; return a RollResult."""
    tree = parse(expression)
    evaluator = Evaluator(Xoshiro128StarStar(seed), dict(variables or {}))
    total = evaluator.eval(tree)
    return {"expression": expression, "total": total, "dice": evaluator.dice}
