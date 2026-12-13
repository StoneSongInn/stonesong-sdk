"""Dice notation and formulas (layer 1). See ``spec/expressions.md``.

Example:
    >>> from tabletopsdk.dice import roll
    >>> from tabletopsdk.rng import Xoshiro128StarStar
    >>> roll("4d6kh3", Xoshiro128StarStar(7)).total
    14
"""

from tabletopsdk.dice.expression import Expression, roll
from tabletopsdk.dice.result import DiceRoll, DieRoll, RollResult, Selector, SelectorMode

__all__ = ["DiceRoll", "DieRoll", "Expression", "RollResult", "Selector", "SelectorMode", "roll"]
