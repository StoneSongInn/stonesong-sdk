"""Unit tests for tabletopsdk.units beyond the conformance vectors."""

import doctest
import unittest

import tabletopsdk.units
import tabletopsdk.units.templates
import tabletopsdk.units.unit
from tabletopsdk.engine import Modifier, ModifierTarget, Operation, Resolution, Stage, Stat
from tabletopsdk.errors import ErrorCode, SpecError
from tabletopsdk.rng import Xoshiro128StarStar
from tabletopsdk.units import CheckDefinition, ResourceDefinition, ResourceEntry, Unit, UnitTemplate


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    for module in (tabletopsdk.units, tabletopsdk.units.templates, tabletopsdk.units.unit):
        tests.addTests(doctest.DocTestSuite(module))
    return tests


TEMPLATE = UnitTemplate(
    stats=[Stat("level", base=2)],
    resources=[ResourceDefinition("hit_points", "8 + level * 5")],
    checks=[CheckDefinition("save", "1d20 + level", tags=["save"])],
)


class Construction(unittest.TestCase):
    def test_typed_template_matches_from_dict(self) -> None:
        data = TEMPLATE.to_dict()
        self.assertEqual(UnitTemplate.from_dict(data).to_dict(), data)

    def test_typed_unit_matches_from_dict(self) -> None:
        typed = Unit(
            "u", template=TEMPLATE, name="U", tags=["b", "a"], stats=[Stat("level", base=3)],
            resources=[ResourceEntry("ki", maximum="level", current=1)],
            modifiers=[Modifier("m", ModifierTarget.named("level"), Operation.ADD, "1")],
        )
        loaded = Unit.from_dict(typed.to_dict(), TEMPLATE)
        self.assertEqual(typed.to_dict(), loaded.to_dict())
        self.assertEqual(typed.resolve(), loaded.resolve())

    def test_template_rejects_duplicate_names(self) -> None:
        with self.assertRaises(SpecError) as raised:
            UnitTemplate(resources=[ResourceDefinition("hp", "1"), ResourceDefinition("hp", "2")])
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.INVALID_DEFINITION, "hp"))

    def test_unit_resource_without_definition_needs_maximum(self) -> None:
        with self.assertRaises(SpecError) as raised:
            Unit("u", resources=[ResourceEntry("ki", current=1)])
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.INVALID_DEFINITION, "ki"))

    def test_default_template_is_empty(self) -> None:
        self.assertEqual(Unit("u").resolve().to_dict(), {"stats": {}, "resources": {}})


class Behavior(unittest.TestCase):
    def test_failed_resolution_changes_nothing(self) -> None:
        unit = Unit.from_dict({"id": "u", "resources": {"hit_points": {"current": 5}}}, TEMPLATE)
        unit.add_modifier(Modifier("bad", ModifierTarget.named("level"), Operation.ADD, "missing"))
        with self.assertRaises(SpecError):
            unit.resolve()
        self.assertEqual(unit.to_dict()["resources"], {"hit_points": {"current": 5}})

    def test_failed_operation_keeps_clamping(self) -> None:
        unit = Unit.from_dict({"id": "u", "resources": {"hit_points": {"current": 99}}}, TEMPLATE)
        with self.assertRaises(SpecError):
            unit.change_resource("hit_points", 1.5)  # type: ignore[arg-type]
        self.assertEqual(unit.to_dict()["resources"], {"hit_points": {"current": 18}})

    def test_unit_pipeline_hooks_apply_to_checks(self) -> None:
        unit = Unit("u", template=TEMPLATE)

        def tag(resolution: Resolution) -> None:
            resolution.tags.add("seen")

        unit.pipeline.add_hook(Stage.FINALIZE, tag, order=-1)
        result = unit.check("save", rng=Xoshiro128StarStar(1))
        self.assertEqual(result.tags, ("seen",))

    def test_add_modifier_requires_a_modifier(self) -> None:
        with self.assertRaises(TypeError):
            Unit("u").add_modifier({"id": "m"})  # type: ignore[arg-type]

    def test_modifiers_property_is_a_copy(self) -> None:
        unit = Unit("u", modifiers=[Modifier("m", ModifierTarget.named("x"), Operation.ADD, "1")])
        self.assertEqual(len(unit.modifiers), 1)
        self.assertIsInstance(unit.modifiers, tuple)

    def test_check_uses_system_random_by_default(self) -> None:
        self.assertTrue(3 <= Unit("u", template=TEMPLATE).check("save").total <= 22)


if __name__ == "__main__":
    unittest.main()
