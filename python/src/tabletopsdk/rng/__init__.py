"""Random number generation (layer 0). See ``spec/rng.md``.

Example:
    >>> from tabletopsdk.rng import Xoshiro128StarStar
    >>> rng = Xoshiro128StarStar(seed=42)
    >>> rng.int_between(1, 20)
    15
"""

from tabletopsdk.rng.source import RandomSource, SystemRandom
from tabletopsdk.rng.xoshiro import Xoshiro128StarStar

__all__ = ["RandomSource", "SystemRandom", "Xoshiro128StarStar"]
