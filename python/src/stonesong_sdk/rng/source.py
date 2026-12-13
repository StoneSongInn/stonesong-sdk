"""The :class:`RandomSource` interface and the system (cryptographic) source."""

from __future__ import annotations

import secrets
from abc import ABC, abstractmethod

from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = ["MAX_SAFE_INTEGER", "RandomSource", "SystemRandom"]

#: Largest integer every implementation represents exactly (2^53 - 1).
MAX_SAFE_INTEGER = 2**53 - 1

_TWO_32 = 2**32


class RandomSource(ABC):
    """A source of uniformly distributed random integers.

    Subclasses implement :meth:`next_uint32`; :meth:`int_between` is derived
    from it exactly as ``spec/rng.md`` requires, so every source produces
    identical ranges from identical 32-bit outputs.
    """

    @abstractmethod
    def next_uint32(self) -> int:
        """Return the next integer in ``[0, 2^32 - 1]``."""

    def int_between(self, lo: int, hi: int) -> int:
        """Return a uniformly distributed integer in ``[lo, hi]`` (inclusive).

        Raises:
            SpecError: ``invalid_range`` unless ``lo <= hi``, both are within
                ``[-(2^53 - 1), 2^53 - 1]``, and the range spans at most 2^32
                values.
        """
        if (
            not _is_int(lo)
            or not _is_int(hi)
            or not -MAX_SAFE_INTEGER <= lo <= hi <= MAX_SAFE_INTEGER
            or hi - lo + 1 > _TWO_32
        ):
            raise SpecError(ErrorCode.INVALID_RANGE)
        n = hi - lo + 1
        limit = _TWO_32 - (_TWO_32 % n)
        while True:
            x = self.next_uint32()
            if x < limit:
                return lo + x % n


class SystemRandom(RandomSource):
    """A non-deterministic source backed by the operating system's CSPRNG."""

    def next_uint32(self) -> int:
        return secrets.randbits(32)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
