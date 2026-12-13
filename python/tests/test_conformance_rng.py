"""Conformance vectors for spec/rng.md."""

import unittest

from stonesong_sdk.errors import SpecError
from stonesong_sdk.rng import RandomSource, Xoshiro128StarStar

from tests._vectors import load


class _CountingSource(RandomSource):
    """Wraps a source and counts next_uint32() calls."""

    def __init__(self, inner: RandomSource) -> None:
        self.inner = inner
        self.draws = 0

    def next_uint32(self) -> int:
        self.draws += 1
        return self.inner.next_uint32()


class Xoshiro128StarStarVectors(unittest.TestCase):
    def test_vectors(self) -> None:
        for case in load("rng/xoshiro128starstar.json"):
            with self.subTest(case["name"]):
                rng = Xoshiro128StarStar(case["seed"])
                self.assertEqual(list(rng.state), case["state"])
                self.assertEqual([rng.next_uint32() for _ in case["outputs"]], case["outputs"])


class IntBetweenVectors(unittest.TestCase):
    def test_vectors(self) -> None:
        for case in load("rng/int-between.json"):
            with self.subTest(case["name"]):
                rng = _CountingSource(Xoshiro128StarStar(case["seed"]))
                if "error" in case:
                    with self.assertRaises(SpecError) as raised:
                        rng.int_between(case["lo"], case["hi"])
                    self.assertEqual(raised.exception.code, case["error"]["code"])
                    continue
                values = [rng.int_between(case["lo"], case["hi"]) for _ in case["values"]]
                self.assertEqual(values, case["values"])
                self.assertEqual(rng.draws, case["draws"])


if __name__ == "__main__":
    unittest.main()
