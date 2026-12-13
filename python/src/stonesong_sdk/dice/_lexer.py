"""Tokenizer for expressions. See "Lexing words" in ``spec/expressions.md``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from stonesong_sdk.dice.result import Selector, SelectorMode
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng.source import MAX_SAFE_INTEGER

MAX_DICE_COUNT = 1000
MAX_DICE_SIDES = 1_000_000

_WORD_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.%")
_WHITESPACE = frozenset(" \t\r\n")
_INTEGER = re.compile(r"[0-9]+")
_DICE = re.compile(r"([0-9]*)d([0-9]+|%)(?:(kh|kl|dh|dl|k)([0-9]*))?", re.IGNORECASE)
_IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")
_SELECTOR_MODES = {
    "k": SelectorMode.KEEP_HIGHEST,
    "kh": SelectorMode.KEEP_HIGHEST,
    "kl": SelectorMode.KEEP_LOWEST,
    "dh": SelectorMode.DROP_HIGHEST,
    "dl": SelectorMode.DROP_LOWEST,
}


class Kind(Enum):
    INTEGER = "integer"
    DICE = "dice"
    IDENTIFIER = "identifier"
    OPERATOR = "operator"
    LPAREN = "("
    RPAREN = ")"
    COMMA = ","
    END = "end"


_PUNCTUATION = {
    "+": Kind.OPERATOR,
    "-": Kind.OPERATOR,
    "*": Kind.OPERATOR,
    "/": Kind.OPERATOR,
    "(": Kind.LPAREN,
    ")": Kind.RPAREN,
    ",": Kind.COMMA,
}


@dataclass(frozen=True, slots=True)
class DiceSpec:
    count: int
    sides: int
    selector: Selector | None


@dataclass(frozen=True, slots=True)
class Token:
    kind: Kind
    text: str
    position: int
    value: int | str | DiceSpec | None = None


def tokenize(text: str) -> list[Token]:
    """Split ``text`` (already checked to be ASCII) into tokens ending with END."""
    tokens: list[Token] = []
    i, length = 0, len(text)
    while i < length:
        ch = text[i]
        if ch in _WHITESPACE:
            i += 1
        elif ch in _PUNCTUATION:
            tokens.append(Token(_PUNCTUATION[ch], ch, i))
            i += 1
        elif ch in _WORD_CHARS:
            start = i
            while i < length and text[i] in _WORD_CHARS:
                i += 1
            tokens.append(_classify(text[start:i], start))
        else:
            raise SpecError(ErrorCode.UNEXPECTED_CHARACTER, i)
    tokens.append(Token(Kind.END, "", length))
    return tokens


def _classify(word: str, position: int) -> Token:
    if _INTEGER.fullmatch(word):
        value = int(word)
        if value > MAX_SAFE_INTEGER:
            raise SpecError(ErrorCode.NUMBER_OUT_OF_RANGE, position)
        return Token(Kind.INTEGER, word, position, value)
    if match := _DICE.fullmatch(word):
        return Token(Kind.DICE, word, position, _dice_spec(match, position))
    if _IDENTIFIER.fullmatch(word):
        return Token(Kind.IDENTIFIER, word, position, word)
    raise SpecError(ErrorCode.INVALID_TOKEN, position)


def _dice_spec(match: re.Match[str], position: int) -> DiceSpec:
    count_text, sides_text, mode_text, selector_count_text = match.groups()
    count = int(count_text) if count_text else 1
    if not 1 <= count <= MAX_DICE_COUNT:
        raise SpecError(ErrorCode.DICE_COUNT_OUT_OF_RANGE, position)
    sides = 100 if sides_text == "%" else int(sides_text)
    if not 1 <= sides <= MAX_DICE_SIDES:
        raise SpecError(ErrorCode.DICE_SIDES_OUT_OF_RANGE, position)
    selector = None
    if mode_text:
        mode = _SELECTOR_MODES[mode_text.lower()]
        n = int(selector_count_text) if selector_count_text else 1
        keeping = mode in (SelectorMode.KEEP_HIGHEST, SelectorMode.KEEP_LOWEST)
        if not 1 <= n <= (count if keeping else count - 1):
            raise SpecError(ErrorCode.SELECTOR_COUNT_OUT_OF_RANGE, position)
        selector = Selector(mode, n)
    return DiceSpec(count, sides, selector)
