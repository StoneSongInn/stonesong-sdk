"""Conformance vectors for spec/expressions.md."""

import unittest

from stonesong_sdk.dice import Expression
from stonesong_sdk.errors import SpecError
from stonesong_sdk.rng import Xoshiro128StarStar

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


class TransformVectors(unittest.TestCase):
    def test_vectors(self) -> None:
        for case in load("dice/transforms.json"):
            with self.subTest(case["name"]):
                transform = case["transform"]

                def action(case: dict = case, transform: dict = transform) -> str:
                    expression = Expression.parse(case["expression"])
                    if "scale" in transform:
                        return expression.scale_dice(transform["scale"]).text
                    return expression.replace_dice(*transform["replace"]).text

                if "error" in case:
                    with self.assertRaises(SpecError) as raised:
                        action()
                    error = raised.exception
                    self.assertEqual((error.code, error.position), (case["error"]["code"], case["error"].get("position")))
                else:
                    self.assertEqual(action(), case["result"])


if __name__ == "__main__":
    unittest.main()
