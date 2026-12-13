"""Unit tests for stonesong_sdk.rng beyond the conformance vectors."""

import doctest
import unittest

import stonesong_sdk.rng
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import SystemRandom, Xoshiro128StarStar


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    tests.addTests(doctest.DocTestSuite(stonesong_sdk.rng))
    return tests


class SeedValidation(unittest.TestCase):
    def test_rejects_invalid_seeds(self) -> None:
        for seed in (-1, 2**64, 1.5, True, "1", None):
            with self.subTest(seed=seed), self.assertRaises(SpecError) as raised:
                Xoshiro128StarStar(seed)  # type: ignore[arg-type]
            self.assertEqual(raised.exception.code, ErrorCode.INVALID_SEED)

    def test_accepts_full_64_bit_range(self) -> None:
        Xoshiro128StarStar(2**64 - 1).next_uint32()


class IntBetweenValidation(unittest.TestCase):
    def test_rejects_non_integers(self) -> None:
        rng = Xoshiro128StarStar(0)
        for lo, hi in ((1.0, 6), (1, 6.0), (False, 1), (1, True)):
            with self.subTest(lo=lo, hi=hi), self.assertRaises(SpecError):
                rng.int_between(lo, hi)  # type: ignore[arg-type]


class SystemRandomTest(unittest.TestCase):
    def test_values_stay_in_range(self) -> None:
        rng = SystemRandom()
        values = {rng.int_between(1, 6) for _ in range(500)}
        self.assertTrue(values <= set(range(1, 7)))
        self.assertGreater(len(values), 1)

    def test_next_uint32_range(self) -> None:
        rng = SystemRandom()
        self.assertTrue(all(0 <= rng.next_uint32() < 2**32 for _ in range(100)))


if __name__ == "__main__":
    unittest.main()
