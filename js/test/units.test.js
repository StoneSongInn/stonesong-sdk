// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  CheckDefinition,
  ErrorCode,
  Modifier,
  ModifierTarget,
  Operation,
  ResourceDefinition,
  ResourceEntry,
  SpecError,
  Stage,
  Stat,
  Unit,
  UnitTemplate,
  Xoshiro128StarStar,
} from "../src/index.js";
import * as units from "../src/units/index.js";
import { loadFile, runCase } from "./vectors.js";

/**
 * @param {any} template
 * @param {any} unit
 */
function makeUnit(template, unit) {
  return Unit.fromJSON(unit, UnitTemplate.fromJSON(template));
}

/**
 * @param {Unit} unit
 * @param {any} op
 */
function runOperation(unit, op) {
  switch (op.op) {
    case "resolve":
      return unit.resolve();
    case "variables":
      return Object.fromEntries(unit.variables());
    case "change_resource":
      return unit.changeResource(op.resource, op.amount);
    case "set_resource":
      return unit.setResource(op.resource, op.amount);
    case "add_modifier":
      unit.addModifier(Modifier.fromJSON(op.modifier));
      return null;
    case "remove_modifier":
      return unit.removeModifier(op.id);
    default:
      throw new Error(`unknown operation ${op.op}`);
  }
}

let vectorCount = 0;

describe("unit resolve vectors", () => {
  for (const c of loadFile("units/resolve.json").cases) {
    vectorCount++;
    test(c.name, () => runCase(c, () => makeUnit(c.template, c.unit).resolve()));
  }
});

describe("unit operation vectors", () => {
  const data = loadFile("units/operations.json");
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const unit = makeUnit(data.template, c.unit);
        const results = c.operations.map((/** @type {any} */ op) => runOperation(unit, op));
        return { results, unit };
      }),
    );
  }
});

describe("unit check vectors", () => {
  const data = loadFile("units/checks.json");
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const unit = makeUnit(data.template, c.unit);
        const call = c.check;
        return unit.check(call.name, {
          targetNumber: call.target_number ?? null,
          modifiers: (call.modifiers ?? []).map((/** @type {any} */ m) => Modifier.fromJSON(m)),
          variables: call.variables,
          rng: new Xoshiro128StarStar(c.seed),
        });
      }),
    );
  }
});

test("every unit vector ran", () => {
  assert.equal(vectorCount, 61);
});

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

const TEMPLATE = new UnitTemplate({
  stats: [new Stat("level", { base: 2 })],
  resources: [new ResourceDefinition("hit_points", "8 + level * 5")],
  checks: [new CheckDefinition("save", "1d20 + level", { tags: ["save"] })],
});

/** @param {unknown} value */
const plain = (value) => JSON.parse(JSON.stringify(value));

describe("unit construction", () => {
  test("a typed template matches fromJSON", () => {
    const data = plain(TEMPLATE);
    assert.deepEqual(plain(UnitTemplate.fromJSON(data)), data);
  });

  test("a typed unit matches fromJSON", () => {
    const typed = new Unit("u", {
      template: TEMPLATE,
      name: "U",
      tags: ["b", "a"],
      stats: [new Stat("level", { base: 3 })],
      resources: [new ResourceEntry("ki", { maximum: "level", current: 1 })],
      modifiers: [new Modifier({ id: "m", target: ModifierTarget.named("level"), operation: Operation.ADD, value: "1" })],
    });
    const loaded = Unit.fromJSON(plain(typed), TEMPLATE);
    assert.deepEqual(plain(typed), plain(loaded));
    assert.deepEqual(plain(typed.resolve()), plain(loaded.resolve()));
    assert.deepEqual(typed.tags, ["a", "b"]);
  });

  test("a template rejects duplicate names", () => {
    throwsSpec(
      () => new UnitTemplate({ resources: [new ResourceDefinition("hp", "1"), new ResourceDefinition("hp", "2")] }),
      ErrorCode.INVALID_DEFINITION,
      "hp",
    );
  });

  test("a unit resource without a definition needs a maximum", () => {
    throwsSpec(
      () => new Unit("u", { resources: [new ResourceEntry("ki", { current: 1 })] }),
      ErrorCode.INVALID_DEFINITION,
      "ki",
    );
  });

  test("the default template is empty", () => {
    assert.deepEqual(plain(new Unit("u").resolve()), { stats: {}, resources: {} });
  });

  test("template getters return name-ordered copies", () => {
    const template = UnitTemplate.fromJSON({ resources: { b: { maximum: "1" }, a: { maximum: "2" } } });
    assert.deepEqual([...template.resources.keys()], ["a", "b"]);
    template.resources.delete("a");
    assert.ok(template.resources.has("a"));
  });
});

describe("unit behavior", () => {
  test("a failed resolution changes nothing", () => {
    const unit = Unit.fromJSON({ id: "u", resources: { hit_points: { current: 5 } } }, TEMPLATE);
    unit.addModifier(new Modifier({ id: "bad", target: ModifierTarget.named("level"), operation: Operation.ADD, value: "missing" }));
    assert.throws(() => unit.resolve(), SpecError);
    assert.deepEqual(unit.toJSON().resources, { hit_points: { current: 5 } });
  });

  test("a failed operation keeps clamping", () => {
    const unit = Unit.fromJSON({ id: "u", resources: { hit_points: { current: 99 } } }, TEMPLATE);
    throwsSpec(() => unit.changeResource("hit_points", 1.5), ErrorCode.INVALID_AMOUNT, null);
    assert.deepEqual(unit.toJSON().resources, { hit_points: { current: 18 } });
  });

  test("an unknown resource is reported before resolving", () => {
    const unit = new Unit("u", { template: TEMPLATE });
    unit.addModifier(new Modifier({ id: "bad", target: ModifierTarget.named("level"), operation: Operation.ADD, value: "missing" }));
    throwsSpec(() => unit.setResource("ki", 1), ErrorCode.UNKNOWN_RESOURCE, "ki");
    throwsSpec(() => unit.check("nope"), ErrorCode.UNKNOWN_CHECK, "nope");
  });

  test("unit pipeline hooks apply to checks", () => {
    const unit = new Unit("u", { template: TEMPLATE });
    unit.pipeline.addHook(Stage.FINALIZE, (resolution) => resolution.tags.add("seen"), -1);
    const result = unit.check("save", { rng: new Xoshiro128StarStar(1) });
    assert.deepEqual(result.tags, ["seen"]);
  });

  test("addModifier requires a Modifier", () => {
    assert.throws(() => new Unit("u").addModifier(/** @type {any} */ ({ id: "m" })), TypeError);
  });

  test("the modifiers property is a frozen copy", () => {
    const unit = new Unit("u", {
      modifiers: [new Modifier({ id: "m", target: ModifierTarget.named("x"), operation: Operation.ADD, value: "1" })],
    });
    assert.equal(unit.modifiers.length, 1);
    assert.ok(Object.isFrozen(unit.modifiers));
    assert.equal(unit.removeModifier("m"), true);
    assert.equal(unit.removeModifier("m"), false);
    assert.equal(unit.modifiers.length, 0);
  });

  test("check uses SystemRandom by default", () => {
    const total = new Unit("u", { template: TEMPLATE }).check("save").total;
    assert.ok(total >= 3 && total <= 22);
  });

  test("variables is a Map of resolved stat values", () => {
    const unit = new Unit("u", { template: TEMPLATE });
    assert.deepEqual(unit.variables(), new Map([["level", 2]]));
  });

  test("the units subpath exports the same API", () => {
    assert.equal(units.Unit, Unit);
    assert.equal(units.UnitTemplate, UnitTemplate);
  });
});
