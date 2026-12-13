"""Unit tests for stonesong_sdk.engine beyond the conformance vectors."""

import doctest
import unittest

import stonesong_sdk.engine
import stonesong_sdk.engine.damage
import stonesong_sdk.engine.modifiers
import stonesong_sdk.engine.pipeline
import stonesong_sdk.engine.resources
import stonesong_sdk.engine.stats
from stonesong_sdk.engine import (
    CheckRequest,
    Modifier,
    ModifierTarget,
    Operation,
    Pipeline,
    Resolution,
    Resource,
    Stage,
    Stat,
    StatBlock,
    Target,
    TargetKind,
    resolve_check,
)
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import Xoshiro128StarStar


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    for module in (
        stonesong_sdk.engine,
        stonesong_sdk.engine.damage,
        stonesong_sdk.engine.modifiers,
        stonesong_sdk.engine.pipeline,
        stonesong_sdk.engine.resources,
        stonesong_sdk.engine.stats,
    ):
        tests.addTests(doctest.DocTestSuite(module))
    return tests


class PipelineHooks(unittest.TestCase):
    def test_hooks_run_in_order_around_defaults(self) -> None:
        calls: list[str] = []
        pipeline = Pipeline()
        pipeline.add_hook(Stage.ROLL, lambda r: calls.append(f"after:{r.roll is not None}"), order=1)
        pipeline.add_hook(Stage.ROLL, lambda r: calls.append(f"before:{r.roll is not None}"), order=-1)
        pipeline.add_hook(Stage.ROLL, lambda r: calls.append("after-second"), order=1)
        pipeline.resolve(CheckRequest("c", "1d20"), Xoshiro128StarStar(0))
        self.assertEqual(calls, ["before:False", "after:True", "after-second"])

    def test_stages_run_in_order(self) -> None:
        seen: list[str] = []
        pipeline = Pipeline()
        for stage in reversed(Stage):
            pipeline.add_hook(stage, lambda r, s=stage: seen.append(s.value))
        pipeline.resolve(CheckRequest("c", "1"), Xoshiro128StarStar(0))
        self.assertEqual(seen, ["build", "modify", "roll", "evaluate", "finalize"])

    def test_build_hook_can_add_modifiers(self) -> None:
        pipeline = Pipeline()
        pipeline.add_hook(Stage.BUILD, lambda r: r.request.modifiers.append(Modifier("aid", "c", "add", "2")))
        result = pipeline.resolve(CheckRequest("c", "10"), Xoshiro128StarStar(0))
        self.assertEqual((result.total, result.applied), (12, ("aid",)))

    def test_modify_hook_can_replace_the_roll(self) -> None:
        def advantage(resolution: Resolution) -> None:
            resolution.base_expression = "2d20kh1"

        pipeline = Pipeline()
        pipeline.add_hook(Stage.MODIFY, advantage, order=1)
        result = pipeline.resolve(CheckRequest("c", "1d20"), Xoshiro128StarStar(3))
        self.assertEqual(result.expression, "(2d20kh1)")
        self.assertEqual(result.total, 18)  # 2d20 with seed 3 rolls 1 and 18

    def test_evaluate_hook_can_tag_and_change_success(self) -> None:
        def natural(resolution: Resolution) -> None:
            first = resolution.roll.dice[0].rolls[0].value
            if first == 1:
                resolution.tags.add("fumble")
                resolution.success = False

        pipeline = Pipeline()
        pipeline.add_hook(Stage.EVALUATE, natural, order=1)
        request = CheckRequest("c", "2d20kl1 + 100", target_number=10)
        result = pipeline.resolve(request, Xoshiro128StarStar(3))
        self.assertEqual((result.tags, result.success, result.total), (("fumble",), False, 101))

    def test_hook_errors_propagate(self) -> None:
        def boom(resolution: Resolution) -> None:
            raise RuntimeError("hook failed")

        pipeline = Pipeline()
        pipeline.add_hook(Stage.FINALIZE, boom, order=-1)
        with self.assertRaises(RuntimeError):
            pipeline.resolve(CheckRequest("c", "1"))

    def test_pipelines_are_independent(self) -> None:
        first = Pipeline()
        first.add_hook(Stage.FINALIZE, lambda r: None)
        self.assertEqual(len(first.hooks(Stage.FINALIZE)), 2)
        self.assertEqual(len(Pipeline().hooks(Stage.FINALIZE)), 1)

    def test_rejects_non_integer_order(self) -> None:
        with self.assertRaises(TypeError):
            Pipeline().add_hook(Stage.BUILD, lambda r: None, order=1.5)  # type: ignore[arg-type]


class Construction(unittest.TestCase):
    def test_typed_constructors_match_from_dict(self) -> None:
        typed = Modifier("m", "#t", "add", "2", source="s", priority=1, group="g")
        loaded = Modifier.from_dict(typed.to_dict())
        self.assertEqual(typed.to_dict(), loaded.to_dict())

    def test_modifier_targets(self) -> None:
        tagged = Modifier("m", ModifierTarget.tagged("attack"), Operation.ADD, "1")
        self.assertEqual(tagged.target, ModifierTarget.parse("#attack"))
        self.assertEqual(tagged.to_dict()["target"], "#attack")
        self.assertTrue(tagged.matches(Target("hit", frozenset({"attack"}))))
        self.assertFalse(tagged.matches(Target("attack")))
        named = Modifier("m", ModifierTarget.named("attack"), Operation.ADD, "1")
        self.assertEqual((named.target.kind, str(named.target)), (TargetKind.NAME, "attack"))
        self.assertTrue(named.matches(Target("attack")))
        self.assertEqual(Modifier("m", "attack", "add", "1").to_dict(), named.to_dict())

    def test_invalid_modifier_target(self) -> None:
        for target in (ModifierTarget.tagged("Bad"), ModifierTarget.named(""), "#", 5):
            with self.subTest(target), self.assertRaises(SpecError) as raised:
                Modifier("m", target, Operation.ADD, "1")  # type: ignore[arg-type]
            self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.INVALID_MODIFIER, "m"))

    def test_stat_block_rejects_duplicate_names(self) -> None:
        with self.assertRaises(SpecError) as raised:
            StatBlock([Stat("a", base=1), Stat("a", base=2)])
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.INVALID_DEFINITION, "a"))

    def test_stat_block_round_trips(self) -> None:
        data = {"stats": {"a": {"base": 1}, "b": {"formula": "a + 1", "tags": ["t"]}}}
        self.assertEqual(StatBlock.from_dict(data).to_dict(), data)

    def test_resource_reports_state(self) -> None:
        hp = Resource(maximum=10, current=4, minimum=-2)
        hp.change(-10)
        self.assertEqual(hp.to_dict(), {"current": -2, "minimum": -2, "maximum": 10})

    def test_failed_resource_operations_change_nothing(self) -> None:
        hp = Resource(maximum=10)
        with self.assertRaises(SpecError):
            hp.change(1.5)  # type: ignore[arg-type]
        self.assertEqual(hp.current, 10)

    def test_resolve_check_defaults_to_system_random(self) -> None:
        self.assertTrue(1 <= resolve_check(CheckRequest("c", "1d20")).total <= 20)

    def test_error_message_names_subject(self) -> None:
        with self.assertRaises(SpecError) as raised:
            CheckRequest("c", "1d20 +")
        self.assertEqual(str(raised.exception), "unexpected end in c at position 6")


if __name__ == "__main__":
    unittest.main()
