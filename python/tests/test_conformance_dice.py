"""Conformance vectors for spec/expressions.md."""

import unittest

from tabletopsdk.dice import Expression
from tabletopsdk.errors import SpecError
from tabletopsdk.rng import Xoshiro128StarStar

from tests._vectors import load


class ParseVectors(unittest.TestCase):
    def test_vectors(self) -> None:
        for case in load("dice/parse.json"):
            with self.subTest(case["expression"][:60]):
                if "error" in case:
                    with self.assertRaises(SpecError) as raised:
                        Expression.parse(case["expression"])
                    self.assertEqual(raised.exception.code, case["error"]["code"])
                    self.assertEqual(raised.exception.position, case["error"]["position"])
                else:
                    self.assertEqual(Expression.parse(case["expression"]).canonical(), case["canonical"])


class EvaluateVectors(unittest.TestCase):
    def test_vectors(self) -> None:
        for case in load("dice/evaluate.json"):
            with self.subTest(case["expression"], variables=case.get("variables")):
                expression = Expression.parse(case["expression"])
                rng = Xoshiro128StarStar(case["seed"])
                if "error" in case:
                    with self.assertRaises(SpecError) as raised:
                        expression.evaluate(rng, case.get("variables"))
                    self.assertEqual(raised.exception.code, case["error"]["code"])
                    self.assertEqual(raised.exception.position, case["error"]["position"])
                else:
                    result = expression.evaluate(rng, case.get("variables"))
                    self.assertEqual(result.to_dict(), case["result"])


if __name__ == "__main__":
    unittest.main()
