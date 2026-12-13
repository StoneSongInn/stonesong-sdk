"""Dice notation and formulas (layer 1). See ``spec/expressions.md``.

Example:
    >>> from stonesong_sdk.dice import roll
    >>> from stonesong_sdk.rng import Xoshiro128StarStar
    >>> roll("4d6kh3", Xoshiro128StarStar(7)).total
    14
"""

from stonesong_sdk.dice.expression import Expression, roll
from stonesong_sdk.dice.result import DiceRoll, DieRoll, RollResult, Selector, SelectorMode

__all__ = ["DiceRoll", "DieRoll", "Expression", "RollResult", "Selector", "SelectorMode", "roll"]
