"""Unit tests for stonesong_sdk.dice beyond the conformance vectors."""

import doctest
import unittest

import stonesong_sdk.dice
import stonesong_sdk.dice.expression
from stonesong_sdk.dice import Expression, roll
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import Xoshiro128StarStar


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    tests.addTests(doctest.DocTestSuite(stonesong_sdk.dice))
    tests.addTests(doctest.DocTestSuite(stonesong_sdk.dice.expression))
    return tests


class ExpressionApi(unittest.TestCase):
    def test_text_and_str_preserve_input(self) -> None:
        expression = Expression.parse(" 2d6 + 1 ")
        self.assertEqual(expression.text, " 2d6 + 1 ")
        self.assertEqual(str(expression), " 2d6 + 1 ")

    def test_variables_are_sorted_and_unique(self) -> None:
        expression = Expression.parse("max(level, b) + a + level")
        self.assertEqual(expression.variables(), ("a", "b", "level"))

    def test_reusable(self) -> None:
        expression = Expression.parse("1d20")
        first = expression.evaluate(Xoshiro128StarStar(42))
        second = expression.evaluate(Xoshiro128StarStar(42))
        self.assertEqual(first, second)

    def test_roll_defaults_to_system_random(self) -> None:
        total = roll("3d6").total
        self.assertTrue(3 <= total <= 18)

    def test_rejects_non_string(self) -> None:
        with self.assertRaises(TypeError):
            Expression.parse(5)  # type: ignore[arg-type]


class VariableValidation(unittest.TestCase):
    def test_rejects_invalid_values(self) -> None:
        expression = Expression.parse("x")
        for value in (1.5, True, "3", 2**53):
            with self.subTest(value=value), self.assertRaises(SpecError) as raised:
                expression.evaluate(Xoshiro128StarStar(0), {"x": value})  # type: ignore[dict-item]
            self.assertEqual(raised.exception.code, ErrorCode.INVALID_VARIABLE)
            self.assertIsNone(raised.exception.position)


class ErrorMessages(unittest.TestCase):
    def test_message_includes_position(self) -> None:
        with self.assertRaises(SpecError) as raised:
            Expression.parse("1 +")
        self.assertEqual(str(raised.exception), "unexpected end at position 3")


if __name__ == "__main__":
    unittest.main()
