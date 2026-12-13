"""Conformance vectors for spec/units.md and spec/rulesets.md."""

import unittest
from typing import Any

from tabletopsdk.engine import Modifier
from tabletopsdk.rulesets import Registry, default_registry, resolve_config
from tabletopsdk.rng import Xoshiro128StarStar
from tabletopsdk.units import Unit, UnitTemplate

from tests._vectors import load_file
from tests.test_conformance_engine import EngineVectorTest


def make_unit(template: dict[str, Any], unit: dict[str, Any]) -> Unit:
    return Unit.from_dict(unit, UnitTemplate.from_dict(template))


def run_operation(unit: Unit, op: dict[str, Any]) -> Any:
    kind = op["op"]
    if kind == "resolve":
        return unit.resolve().to_dict()
    if kind == "variables":
        return unit.variables()
    if kind == "change_resource":
        return unit.change_resource(op["resource"], op["amount"]).to_dict()
    if kind == "set_resource":
        return unit.set_resource(op["resource"], op["amount"]).to_dict()
    if kind == "add_modifier":
        unit.add_modifier(Modifier.from_dict(op["modifier"]))
        return None
    if kind == "remove_modifier":
        return unit.remove_modifier(op["id"])
    raise AssertionError(f"unknown operation {kind}")


class UnitVectors(EngineVectorTest):
    def test_resolve(self) -> None:
        for case in load_file("units/resolve.json")["cases"]:
            with self.subTest(case["name"]):
                self.run_case(case, lambda case=case: make_unit(case["template"], case["unit"]).resolve().to_dict())

    def test_operations(self) -> None:
        data = load_file("units/operations.json")
        for case in data["cases"]:
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    unit = make_unit(data["template"], case["unit"])
                    results = [run_operation(unit, op) for op in case["operations"]]
                    return {"results": results, "unit": unit.to_dict()}
                self.run_case(case, action)

    def test_checks(self) -> None:
        data = load_file("units/checks.json")
        for case in data["cases"]:
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    unit = make_unit(data["template"], case["unit"])
                    call = case["check"]
                    return unit.check(
                        call["name"],
                        target_number=call.get("target_number"),
                        modifiers=[Modifier.from_dict(m) for m in call.get("modifiers", [])],
                        variables=call.get("variables"),
                        rng=Xoshiro128StarStar(case["seed"]),
                    ).to_dict()
                self.run_case(case, action)

    def test_actions(self) -> None:
        data = load_file("units/actions.json")
        template = UnitTemplate.from_dict(data["template"])
        for case in data["cases"]:
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    actor = Unit.from_dict(case["actor"], template)
                    target = Unit.from_dict(case["target"], template)
                    call = case["act"]
                    result = actor.act(
                        call["name"],
                        target,
                        modifiers=[Modifier.from_dict(m) for m in call.get("modifiers", [])],
                        variables=call.get("variables"),
                        rng=Xoshiro128StarStar(case["seed"]),
                    ).to_dict()
                    return {**result, "target_resources": target.resolve().to_dict()["resources"]}
                self.run_case(case, action)

    def test_damage(self) -> None:
        data = load_file("units/damage.json")
        for case in data["cases"]:
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    unit = make_unit(case.get("template", data["template"]), case["unit"])
                    results = [unit.take_damage(call).to_dict() for call in case["calls"]]
                    resources = unit.resolve().resources
                    return {
                        "results": results,
                        "hit_points": resources["hit_points"].current,
                        "temporary_hit_points": resources["temporary_hit_points"].current,
                    }
                self.run_case(case, action)


class RulesetVectors(EngineVectorTest):
    def test_compose(self) -> None:
        for case in load_file("rulesets/compose.json")["cases"]:
            with self.subTest(case["name"]):
                def action(case: dict[str, Any] = case) -> dict[str, Any]:
                    registry = Registry()
                    for document in case["documents"]:
                        registry.register(document)
                    ruleset = registry.compose(case["base"], case["overlays"])
                    return {
                        "components": list(ruleset.components),
                        "template": ruleset.template.to_dict(),
                        "units": dict(ruleset.units),
                    }
                self.run_case(case, action)

    def test_config(self) -> None:
        for case in load_file("rulesets/config.json")["cases"]:
            with self.subTest(case["name"]):
                self.run_case(case, lambda case=case: resolve_config(case.get("explicit"), case.get("environment"), case.get("file")).to_dict())

    def test_bundled(self) -> None:
        for case in load_file("rulesets/bundled.json")["cases"]:
            with self.subTest(case["name"]):
                ruleset = default_registry().compose(case["base"], case["overlays"])
                got = {
                    "components": list(ruleset.components),
                    "template": ruleset.template.to_dict(),
                    "resolution": ruleset.create_unit(case["unit"]).resolve().to_dict(),
                }
                self.assertEqual(got, case["result"])


if __name__ == "__main__":
    unittest.main()
