"""Random number generation (layer 0). See ``spec/rng.md``.

Example:
    >>> from stonesong_sdk.rng import Xoshiro128StarStar
    >>> rng = Xoshiro128StarStar(seed=42)
    >>> rng.int_between(1, 20)
    15
"""

from stonesong_sdk.rng.source import RandomSource, SystemRandom
from stonesong_sdk.rng.xoshiro import Xoshiro128StarStar

__all__ = ["RandomSource", "SystemRandom", "Xoshiro128StarStar"]
