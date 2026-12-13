"""The deterministic xoshiro128** generator. See ``spec/rng.md``."""

from __future__ import annotations

from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng.source import RandomSource

__all__ = ["Xoshiro128StarStar"]

_MASK32 = 0xFFFFFFFF
_MASK64 = 0xFFFFFFFFFFFFFFFF


def _rotl(x: int, k: int) -> int:
    return ((x << k) | (x >> (32 - k))) & _MASK32


class Xoshiro128StarStar(RandomSource):
    """xoshiro128** 1.1, seeded with SplitMix64.

    The same seed produces the same sequence in every stonesong-sdk language.
    Not suitable where unpredictability matters; use :class:`SystemRandom`.

    Args:
        seed: An integer in ``[0, 2^64 - 1]``.

    Raises:
        SpecError: ``invalid_seed`` if ``seed`` is not such an integer.
    """

    __slots__ = ("_s",)

    def __init__(self, seed: int) -> None:
        if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= _MASK64:
            raise SpecError(ErrorCode.INVALID_SEED)
        splitmix = _SplitMix64(seed)
        a = splitmix.next()
        b = splitmix.next()
        self._s = [a & _MASK32, a >> 32, b & _MASK32, b >> 32]

    @property
    def state(self) -> tuple[int, int, int, int]:
        """The current four 32-bit state words."""
        return (self._s[0], self._s[1], self._s[2], self._s[3])

    def next_uint32(self) -> int:
        s = self._s
        result = (_rotl((s[1] * 5) & _MASK32, 7) * 9) & _MASK32
        t = (s[1] << 9) & _MASK32
        s[2] ^= s[0]
        s[3] ^= s[1]
        s[1] ^= s[2]
        s[0] ^= s[3]
        s[2] ^= t
        s[3] = _rotl(s[3], 11)
        return result


class _SplitMix64:
    """SplitMix64, used only to expand a seed into generator state."""

    __slots__ = ("_x",)

    def __init__(self, seed: int) -> None:
        self._x = seed

    def next(self) -> int:
        self._x = (self._x + 0x9E3779B97F4A7C15) & _MASK64
        z = self._x
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
        return z ^ (z >> 31)
