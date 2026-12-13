"""Recursive-descent parser for ``spec/grammar/expression.ebnf``."""

from __future__ import annotations

from typing import cast

from stonesong_sdk.dice._lexer import DiceSpec, Kind, Token, tokenize
from stonesong_sdk.dice.nodes import (
    FUNCTIONS,
    BinaryNode,
    CallNode,
    DiceNode,
    Node,
    NumberNode,
    UnaryNode,
    VariableNode,
)
from stonesong_sdk.errors import ErrorCode, SpecError

MAX_LENGTH = 1000


def parse(text: str) -> Node:
    """Parse ``text`` into an expression tree, applying the checks in spec order."""
    for index, ch in enumerate(text):
        if ord(ch) > 0x7F:
            raise SpecError(ErrorCode.UNEXPECTED_CHARACTER, index)
    if len(text) > MAX_LENGTH:
        raise SpecError(ErrorCode.EXPRESSION_TOO_LONG, MAX_LENGTH)
    tokens = tokenize(text)
    if tokens[0].kind is Kind.END:
        raise SpecError(ErrorCode.EMPTY_EXPRESSION, 0)
    return _Parser(tokens).parse()


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._index = 0

    @property
    def _peek(self) -> Token:
        return self._tokens[self._index]

    def _next(self) -> Token:
        token = self._tokens[self._index]
        self._index += 1
        return token

    def _is_operator(self, symbols: str) -> bool:
        return self._peek.kind is Kind.OPERATOR and self._peek.text in symbols

    def _error(self) -> SpecError:
        token = self._peek
        if token.kind is Kind.END:
            return SpecError(ErrorCode.UNEXPECTED_END, token.position)
        return SpecError(ErrorCode.UNEXPECTED_TOKEN, token.position)

    def _expect(self, kind: Kind) -> None:
        if self._peek.kind is not kind:
            raise self._error()
        self._next()

    def parse(self) -> Node:
        node = self._sum()
        if self._peek.kind is not Kind.END:
            raise self._error()
        return node

    def _sum(self) -> Node:
        node = self._product()
        while self._is_operator("+-"):
            op = self._next()
            node = BinaryNode(op.text, node, self._product(), op.position)
        return node

    def _product(self) -> Node:
        node = self._unary()
        while self._is_operator("*/"):
            op = self._next()
            node = BinaryNode(op.text, node, self._unary(), op.position)
        return node

    def _unary(self) -> Node:
        if self._is_operator("+-"):
            op = self._next()
            return UnaryNode(op.text, self._unary(), op.position)
        return self._primary()

    def _primary(self) -> Node:
        token = self._peek
        if token.kind is Kind.INTEGER:
            self._next()
            return NumberNode(cast(int, token.value), token.position)
        if token.kind is Kind.DICE:
            self._next()
            spec = cast(DiceSpec, token.value)
            return DiceNode(spec.count, spec.sides, spec.selector, token.position)
        if token.kind is Kind.IDENTIFIER:
            self._next()
            if self._peek.kind is Kind.LPAREN:
                return self._call(token)
            if token.text in FUNCTIONS:
                raise SpecError(ErrorCode.RESERVED_NAME, token.position)
            return VariableNode(token.text, token.position)
        if token.kind is Kind.LPAREN:
            self._next()
            node = self._sum()
            self._expect(Kind.RPAREN)
            return node
        raise self._error()

    def _call(self, name: Token) -> Node:
        if name.text not in FUNCTIONS:
            raise SpecError(ErrorCode.UNKNOWN_FUNCTION, name.position)
        self._next()  # "("
        arguments = [self._sum()]
        while self._peek.kind is Kind.COMMA:
            self._next()
            arguments.append(self._sum())
        self._expect(Kind.RPAREN)
        low, high, _ = FUNCTIONS[name.text]
        if len(arguments) < low or (high is not None and len(arguments) > high):
            raise SpecError(ErrorCode.WRONG_ARGUMENT_COUNT, name.position)
        return CallNode(name.text, tuple(arguments), name.position)
