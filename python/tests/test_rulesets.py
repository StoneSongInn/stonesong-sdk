"""Unit tests for stonesong_sdk.rulesets beyond the conformance vectors."""

import doctest
import pathlib
import tempfile
import unittest

import stonesong_sdk.rulesets
import stonesong_sdk.rulesets.documents
import stonesong_sdk.rulesets.srd52
from stonesong_sdk.engine import Resolution, Stage
from stonesong_sdk.units import IntakeStage, Pipelines
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rng import Xoshiro128StarStar
from stonesong_sdk.rulesets import Config, Registry, RulesetDefinition, default_registry, load, load_config


def load_tests(loader, tests, ignore):  # noqa: ANN001, ANN201 - unittest protocol
    for module in (stonesong_sdk.rulesets, stonesong_sdk.rulesets.documents, stonesong_sdk.rulesets.srd52):
        tests.addTests(doctest.DocTestSuite(module))
    return tests


def doc(id: str, **fields: object) -> dict[str, object]:
    return {"id": id, "name": id, "version": "1", "license": "MIT", **fields}


def tagger(tag: str, log: list[str]):  # noqa: ANN201
    def install(pipelines: Pipelines) -> None:
        def hook(resolution: Resolution) -> None:
            log.append(tag)
            resolution.tags.add(tag)

        pipelines.check.add_hook(Stage.EVALUATE, hook, order=1)

    return install


class Composition(unittest.TestCase):
    def test_installers_run_in_composition_order(self) -> None:
        log: list[str] = []
        registry = Registry()
        registry.register(doc("over"), tagger("over", log))
        registry.register(doc("base", checks={"c": {"roll": "1d20"}}), tagger("base", log))
        unit = registry.compose("base", ["over"]).create_unit({"id": "u"})
        result = unit.check("c", rng=Xoshiro128StarStar(0))
        self.assertEqual(log, ["base", "over"])
        self.assertEqual(result.tags, ("base", "over"))

    def test_each_pipeline_is_new(self) -> None:
        ruleset = default_registry().compose("core")
        first = ruleset.pipelines().check
        first.add_hook(Stage.BUILD, lambda r: None)
        self.assertEqual(len(ruleset.pipelines().check.hooks(Stage.BUILD)), 1)

    def test_register_a_definition(self) -> None:
        registry = Registry()
        definition = registry.register(RulesetDefinition(doc("x")))
        self.assertIs(registry.get("x"), definition)
        self.assertIn("x", registry)
        self.assertEqual(registry.ids(), ["x"])

    def test_definition_round_trips(self) -> None:
        data = doc("x", extends="core", stats={"a": {"base": 1}})
        self.assertEqual(RulesetDefinition(data).to_dict(), {**data, "resources": {}, "checks": {}, "actions": {}, "conditions": {}, "damage": None, "units": {}})

    def test_installers_receive_every_pipeline(self) -> None:
        def install(pipelines: Pipelines) -> None:
            pipelines.damage.add_hook(Stage.FINALIZE, lambda r: None)
            pipelines.intake.add_hook(IntakeStage.APPLY, lambda r: None)

        registry = Registry()
        registry.register(doc("x"), install)
        pipelines = registry.compose("x").pipelines()
        self.assertEqual(len(pipelines.damage.hooks(Stage.FINALIZE)), 2)
        self.assertEqual(len(pipelines.intake.hooks(IntakeStage.APPLY)), 2)

    def test_ready_made_units(self) -> None:
        registry = Registry()
        registry.register(doc("x", stats={"level": {"base": 1}}, units={"rat": {"name": "Rat", "stats": {"level": {"base": 2}}}}))
        ruleset = registry.compose("x")
        rat = ruleset.unit("rat", "rat_1")
        self.assertEqual((rat.id, rat.name, rat.variables()), ("rat_1", "Rat", {"level": 2}))
        with self.assertRaises(SpecError) as raised:
            ruleset.unit("wolf", "wolf_1")
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.UNKNOWN_UNIT, "wolf"))

    def test_installer_must_be_callable(self) -> None:
        with self.assertRaises(TypeError):
            RulesetDefinition(doc("x"), install="no")  # type: ignore[arg-type]

    def test_default_registry_holds_bundled_rulesets(self) -> None:
        self.assertEqual(default_registry().ids(), ["core", "srd52"])

    def test_default_registries_are_independent(self) -> None:
        default_registry().register(doc("extra"))
        self.assertNotIn("extra", default_registry())


class Configuration(unittest.TestCase):
    def test_reads_environment_then_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pathlib.Path(directory, "stonesong-sdk.json").write_text('{"ruleset": "basic", "overlays": ["x"]}', encoding="utf-8")
            self.assertEqual(load_config(environ={"STONESONG_SDK_RULESET": "srd52"}, directory=directory), Config("srd52"))
            self.assertEqual(load_config(environ={}, directory=directory), Config("basic", ["x"]))
            self.assertEqual(load_config(environ={"STONESONG_SDK_RULESET": ""}, directory=directory), Config("basic", ["x"]))

    def test_defaults_to_core_without_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_config(environ={}, directory=directory), Config("core"))

    def test_explicit_wins(self) -> None:
        self.assertEqual(load_config({"ruleset": "core"}, environ={"STONESONG_SDK_RULESET": "x"}), Config("core"))

    def test_load_composes_from_the_default_registry(self) -> None:
        self.assertEqual(load(Config("core")).components, ("core",))
        with self.assertRaises(SpecError) as raised:
            load({"ruleset": "missing"})
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.UNKNOWN_RULESET, "missing"))

    def test_invalid_config(self) -> None:
        with self.assertRaises(SpecError) as raised:
            Config("Core")
        self.assertEqual((raised.exception.code, raised.exception.subject), (ErrorCode.INVALID_DEFINITION, "config"))


if __name__ == "__main__":
    unittest.main()
