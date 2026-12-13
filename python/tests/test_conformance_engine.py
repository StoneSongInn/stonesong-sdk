"""Conformance vectors for spec/engine.md."""

import unittest
from typing import Any

from stonesong_sdk.engine import (
    CheckRequest,
    DamageRequest,
    Modifier,
    Resource,
    StatBlock,
    Target,
    apply_modifiers,
    resolve_check,
    resolve_damage,
)
from stonesong_sdk.errors import SpecError
from stonesong_sdk.rng import Xoshiro128StarStar

from tests._vectors import load


class EngineVectorTest(unittest.TestCase):
    def assert_spec_error(self, raised: SpecError, expected: dict[str, Any]) -> None:
        self.assertEqual(
            (raised.code, raised.position, raised.subject),
            (expected["code"], expected.get("position"), expected.get("subject")),
        )

    def run_case(self, case: dict[str, Any], action) -> None:  # noqa: ANN001
        if "error" in case:
            with self.assertRaises(SpecError) as raised:
                action()
            self.assert_spec_error(raised.exception, case["error"])
        else:
            self.assertEqual(action(), case["result"])


class ModifierVectors(EngineVectorTest):
    def test_vectors(self) -> None:
        for case in load("engine/modifiers.json"):
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    modifiers = [Modifier.from_dict(m) for m in case["modifiers"]]
                    target = Target(case["target"]["name"], frozenset(case["target"].get("tags", [])))
                    return apply_modifiers(target, case["base"], modifiers, case.get("variables")).to_dict()
                self.run_case(case, action)


class StatVectors(EngineVectorTest):
    def test_vectors(self) -> None:
        for case in load("engine/stats.json"):
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    block = StatBlock.from_dict(case["stat_block"])
                    modifiers = [Modifier.from_dict(m) for m in case["modifiers"]]
                    return {"stats": {name: o.to_dict() for name, o in block.resolve(modifiers).items()}}
                self.run_case(case, action)


class ResourceVectors(EngineVectorTest):
    def test_vectors(self) -> None:
        for case in load("engine/resources.json"):
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    resource = Resource.from_dict(case["resource"])
                    initial = resource.current
                    changes = []
                    for operation in case["operations"]:
                        (kind, amount), = operation.items()
                        change = resource.change(amount) if kind == "change" else resource.set(amount)
                        changes.append(change.to_dict())
                    return {"initial": initial, "changes": changes}
                self.run_case(case, action)


class CheckVectors(EngineVectorTest):
    def test_vectors(self) -> None:
        for case in load("engine/checks.json"):
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    request = CheckRequest.from_dict(case["request"])
                    return resolve_check(request, Xoshiro128StarStar(case["seed"])).to_dict()
                self.run_case(case, action)


class DamageVectors(EngineVectorTest):
    def test_vectors(self) -> None:
        for case in load("engine/damage.json"):
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    request = DamageRequest.from_dict(case["request"])
                    return resolve_damage(request, Xoshiro128StarStar(case["seed"])).to_dict()
                self.run_case(case, action)


if __name__ == "__main__":
    unittest.main()
