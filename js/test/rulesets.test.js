// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  CONFIG_FILE,
  Config,
  ENVIRONMENT_VARIABLE,
  ErrorCode,
  INSTALLERS,
  IntakeStage,
  Registry,
  RulesetDefinition,
  SpecError,
  Stage,
  Xoshiro128StarStar,
  defaultRegistry,
  load,
  resolveConfig,
} from "../src/index.js";
import * as rulesets from "../src/rulesets/index.js";
import { loadFile, runCase } from "./vectors.js";

/** @typedef {import("../src/units/intake.js").Pipelines} Pipelines */

let vectorCount = 0;

describe("ruleset compose vectors", () => {
  for (const c of loadFile("rulesets/compose.json").cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const registry = new Registry();
        for (const data of c.documents) {
          registry.register(data);
        }
        const ruleset = registry.compose(c.base, c.overlays);
        return { components: ruleset.components, template: ruleset.template, units: Object.fromEntries(ruleset.units) };
      }),
    );
  }
});

describe("ruleset config vectors", () => {
  for (const c of loadFile("rulesets/config.json").cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => resolveConfig({ explicit: c.explicit, environment: c.environment, file: c.file })),
    );
  }
});

describe("bundled ruleset vectors", () => {
  for (const c of loadFile("rulesets/bundled.json").cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const ruleset = defaultRegistry().compose(c.base, c.overlays);
        return {
          components: ruleset.components,
          template: ruleset.template,
          resolution: ruleset.createUnit(c.unit).resolve(),
        };
      }),
    );
  }
});

test("every ruleset vector ran", () => {
  assert.equal(vectorCount, 45);
});

/**
 * @param {string} id
 * @param {Record<string, any>} [fields]
 */
function doc(id, fields = {}) {
  return { id, name: id, version: "1", license: "MIT", ...fields };
}

/**
 * @param {string} tag
 * @param {string[]} log
 */
function tagger(tag, log) {
  /** @param {Pipelines} pipelines */
  return (pipelines) => {
    pipelines.check.addHook(
      Stage.EVALUATE,
      (resolution) => {
        log.push(tag);
        resolution.tags.add(tag);
      },
      1,
    );
  };
}

/**
 * Assert that action throws a SpecError with code and subject.
 * @param {() => unknown} action
 * @param {string} code
 * @param {string | null} subject
 */
function throwsSpec(action, code, subject) {
  assert.throws(action, (/** @type {any} */ error) => {
    assert.ok(error instanceof SpecError);
    assert.deepEqual([error.code, error.subject], [code, subject]);
    return true;
  });
}

describe("composition", () => {
  test("installers run in composition order", () => {
    /** @type {string[]} */
    const log = [];
    const registry = new Registry();
    registry.register(doc("over"), tagger("over", log));
    registry.register(doc("base", { checks: { c: { roll: "1d20" } } }), tagger("base", log));
    const unit = registry.compose("base", ["over"]).createUnit({ id: "u" });
    const result = unit.check("c", { rng: new Xoshiro128StarStar(0) });
    assert.deepEqual(log, ["base", "over"]);
    assert.deepEqual(result.tags, ["base", "over"]);
  });

  test("each pipeline is new", () => {
    const ruleset = defaultRegistry().compose("core");
    const first = ruleset.pipelines();
    first.check.addHook(Stage.BUILD, () => {});
    assert.notEqual(ruleset.pipelines(), first);
    assert.equal(ruleset.pipelines().check.hooks(Stage.BUILD).length, 1);
  });

  test("installers receive every pipeline", () => {
    const registry = new Registry();
    registry.register(doc("x"), (pipelines) => {
      pipelines.damage.addHook(Stage.FINALIZE, () => {});
      pipelines.intake.addHook(IntakeStage.APPLY, () => {});
    });
    const pipelines = registry.compose("x").pipelines();
    assert.equal(pipelines.damage.hooks(Stage.FINALIZE).length, 2);
    assert.equal(pipelines.intake.hooks(IntakeStage.APPLY).length, 2);
  });

  test("ready-made units", () => {
    const registry = new Registry();
    registry.register(
      doc("x", { stats: { level: { base: 1 } }, units: { rat: { name: "Rat", stats: { level: { base: 2 } } } } }),
    );
    const ruleset = registry.compose("x");
    const rat = ruleset.unit("rat", "rat_1");
    assert.deepEqual([rat.id, rat.name, rat.variables()], ["rat_1", "Rat", new Map([["level", 2]])]);
    throwsSpec(() => ruleset.unit("wolf", "wolf_1"), ErrorCode.UNKNOWN_UNIT, "wolf");
  });

  test("components are frozen", () => {
    assert.ok(Object.isFrozen(defaultRegistry().compose("core").components));
  });

  test("register a definition", () => {
    const registry = new Registry();
    const definition = registry.register(new RulesetDefinition(doc("x")));
    assert.equal(registry.get("x"), definition);
    assert.equal(registry.get("y"), null);
    assert.ok(registry.has("x"));
    assert.deepEqual(registry.ids(), ["x"]);
  });

  test("a definition round trips", () => {
    const data = doc("x", { extends: "core", stats: { a: { base: 1 } } });
    assert.deepEqual(new RulesetDefinition(data).toJSON(), {
      ...data,
      resources: {},
      checks: {},
      actions: {},
      conditions: {},
      damage: null,
      units: {},
    });
  });

  test("an installer must be a function", () => {
    assert.throws(() => new RulesetDefinition(doc("x"), /** @type {any} */ ("no")), TypeError);
  });

  test("the default registry holds the bundled rulesets", () => {
    assert.deepEqual(defaultRegistry().ids(), ["core", "srd52"]);
    assert.ok(Object.isFrozen(INSTALLERS));
  });

  test("default registries are independent", () => {
    defaultRegistry().register(doc("extra"));
    assert.ok(!defaultRegistry().has("extra"));
  });
});

describe("configuration", () => {
  const file = '{"ruleset": "basic", "overlays": ["x"]}';

  test("resolveConfig takes sources in precedence order", () => {
    assert.deepEqual(resolveConfig({ explicit: { ruleset: "core" }, environment: "x", file }), new Config("core"));
    assert.deepEqual(resolveConfig({ environment: "srd52", file }), new Config("srd52"));
    assert.deepEqual(resolveConfig({ environment: "", file }), new Config("basic", ["x"]));
    assert.deepEqual(resolveConfig({ file }), new Config("basic", ["x"]));
    assert.deepEqual(resolveConfig(), new Config("core"));
  });

  test("an explicit Config is returned as is", () => {
    const config = new Config("core", ["a"]);
    assert.equal(resolveConfig({ explicit: config }), config);
  });

  test("load composes from the default registry", () => {
    assert.deepEqual(load(new Config("core")).components, ["core"]);
    assert.deepEqual(load().components, ["core"]);
    throwsSpec(() => load({ ruleset: "missing" }), ErrorCode.UNKNOWN_RULESET, "missing");
  });

  test("an invalid config", () => {
    throwsSpec(() => new Config("Core"), ErrorCode.INVALID_DEFINITION, "config");
  });

  test("the source names are exported", () => {
    assert.equal(ENVIRONMENT_VARIABLE, "STONESONG_SDK_RULESET");
    assert.equal(CONFIG_FILE, "stonesong-sdk.json");
  });

  test("the rulesets subpath exports the same API", () => {
    assert.equal(rulesets.Registry, Registry);
    assert.equal(rulesets.load, load);
  });
});
