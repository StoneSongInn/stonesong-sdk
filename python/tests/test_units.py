"""Unit tests for stonesong_sdk.units beyond the conformance vectors."""

import doctest
import unittest

import stonesong_sdk.dice
import stonesong_sdk.units
import stonesong_sdk.units.intake
import stonesong_sdk.units.templates
import stonesong_sdk.units.unit
from stonesong_sdk.engine import DamageResolution, Modifier, ModifierTarget, Operation, Resolution, Stage, Stat
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import Xoshiro128StarStar
from stonesong_sdk.units import (
    CheckDefinition,
    ConditionDefinition,
    DamageInstance,
    IntakeResolution,
    IntakeStage,
    ResourceDefinition,
    ResourceEntry,
    Unit,
    UnitTemplate,
)


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    for module in (stonesong_sdk.units, stonesong_sdk.units.intake, stonesong_sdk.units.templates, stonesong_sdk.units.unit):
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

        unit.pipelines.check.add_hook(Stage.FINALIZE, tag, order=-1)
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


COMBAT = UnitTemplate.from_dict({
    "stats": {"armor_class": {"base": 10}},
    "resources": {"hit_points": {"maximum": "20"}, "shield": {"maximum": "10", "initial": "0"}},
    "actions": {"hit": {"check": {"roll": "20", "tags": ["attack"]}, "against": "armor_class",
                        "damage": [{"type": "fire", "roll": "1d6"}]}},
    "damage": {"resource": "hit_points", "buffers": ["shield"]},
})


class Combat(unittest.TestCase):
    def test_damage_hooks_can_double_dice(self) -> None:
        actor, target = Unit("a", template=COMBAT), Unit("t", template=COMBAT)

        def critical(resolution: DamageResolution) -> None:
            for part in resolution.parts:
                part.expression = stonesong_sdk.dice.Expression.parse(part.expression).scale_dice(2).text

        actor.pipelines.damage.add_hook(Stage.MODIFY, critical, order=1)
        result = actor.act("hit", target, rng=Xoshiro128StarStar(42))
        assert result.damage is not None
        self.assertEqual(result.damage.parts[0].expression, "2d6")

    def test_intake_hooks_run_on_the_target(self) -> None:
        actor, target = Unit("a", template=COMBAT), Unit("t", template=COMBAT, tags=["fireproof"])

        def immune(resolution: IntakeResolution) -> None:
            if "fireproof" in resolution.unit.tags:
                for instance in resolution.instances:
                    if instance.type == "fire":
                        instance.adjusted = 0
            resolution.tags.add("immune")

        target.pipelines.intake.add_hook(IntakeStage.ADJUST, immune, order=1)
        result = actor.act("hit", target, rng=Xoshiro128StarStar(42))
        assert result.intake is not None
        self.assertEqual((result.intake.total, result.intake.tags, result.intake.changes), (0, ("immune",), ()))
        self.assertEqual(target.resolve().resources["hit_points"].current, 20)

    def test_take_damage_accepts_instances_and_dicts(self) -> None:
        unit = Unit("t", template=COMBAT)
        self.assertEqual(unit.take_damage([DamageInstance("cold", 3)]).total, 3)
        self.assertEqual(unit.take_damage(({"type": "cold", "amount": 2},)).total, 2)
        self.assertEqual(unit.resolve().resources["hit_points"].current, 15)

    def test_tag_modifiers_keep_their_text(self) -> None:
        modifier = Modifier("adv", ModifierTarget.tagged("attack"), Operation.TAG, "advantage")
        self.assertIsNone(modifier.value)
        self.assertEqual(modifier.to_dict()["value"], "advantage")
        self.assertEqual(Modifier.from_dict(modifier.to_dict()), modifier)

    def test_template_actions_and_unit_actions_merge(self) -> None:
        unit = Unit.from_dict({"id": "u", "actions": {"kick": {"check": {"roll": "1d20"}}}}, COMBAT)
        self.assertEqual(list(unit.actions), ["hit", "kick"])



class Conditions(unittest.TestCase):
    def test_typed_template_checks_includes(self) -> None:
        with self.assertRaises(SpecError) as raised:
            UnitTemplate(conditions=[ConditionDefinition("stunned", includes=frozenset({"dazed"}))])
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.UNKNOWN_CONDITION, "dazed"))
        loop = [ConditionDefinition("a", includes=frozenset({"b"})), ConditionDefinition("b", includes=frozenset({"a"}))]
        with self.assertRaises(SpecError) as raised:
            UnitTemplate(conditions=loop)
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.CIRCULAR_DEPENDENCY, "a"))

    def test_typed_unit_matches_from_dict(self) -> None:
        template = UnitTemplate(conditions=[ConditionDefinition("dazed", tags=frozenset({"slow"}))])
        typed = Unit("u", template=template, conditions=["dazed", "dazed"])
        self.assertEqual(typed.conditions, ("dazed",))
        self.assertEqual(Unit.from_dict(typed.to_dict(), template).effective_tags(), ["condition.dazed", "slow"])

    def test_take_damage_passes_tags_and_rng_to_hooks(self) -> None:
        unit, rng = Unit("t", template=COMBAT), Xoshiro128StarStar(1)
        seen = []
        unit.pipelines.intake.add_hook(IntakeStage.APPLY, lambda r: seen.append((r.request_tags, r.rng)))
        unit.take_damage([DamageInstance("cold", 1)], ["critical_hit"], rng)
        self.assertEqual(seen, [(frozenset({"critical_hit"}), rng)])


if __name__ == "__main__":
    unittest.main()
