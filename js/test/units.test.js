// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  CheckDefinition,
  DamageInstance,
  ErrorCode,
  Expression,
  IntakeStage,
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

describe("unit action vectors", () => {
  const data = loadFile("units/actions.json");
  const template = UnitTemplate.fromJSON(data.template);
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const actor = Unit.fromJSON(c.actor, template);
        const target = Unit.fromJSON(c.target, template);
        const call = c.act;
        const result = actor.act(call.name, target, {
          modifiers: (call.modifiers ?? []).map((/** @type {any} */ m) => Modifier.fromJSON(m)),
          variables: call.variables,
          rng: new Xoshiro128StarStar(c.seed),
        });
        return { ...result.toJSON(), target_resources: target.resolve().toJSON().resources };
      }),
    );
  }
});

describe("unit damage vectors", () => {
  const data = loadFile("units/damage.json");
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const unit = makeUnit(c.template ?? data.template, c.unit);
        const results = c.calls.map((/** @type {any} */ call) => unit.takeDamage(call));
        const resources = unit.resolve().resources;
        return {
          results,
          hit_points: resources.get("hit_points")?.current,
          temporary_hit_points: resources.get("temporary_hit_points")?.current,
        };
      }),
    );
  }
});

test("every unit vector ran", () => {
  assert.equal(vectorCount, 119);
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
    unit.pipelines.check.addHook(Stage.FINALIZE, (resolution) => resolution.tags.add("seen"), -1);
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

const COMBAT = UnitTemplate.fromJSON({
  stats: { armor_class: { base: 10 } },
  resources: { hit_points: { maximum: "20" }, shield: { maximum: "10", initial: "0" } },
  actions: {
    hit: {
      check: { roll: "20", tags: ["attack"] },
      against: "armor_class",
      damage: [{ type: "fire", roll: "1d6" }],
    },
  },
  damage: { resource: "hit_points", buffers: ["shield"] },
});

describe("combat", () => {
  test("damage hooks can double dice", () => {
    const actor = new Unit("a", { template: COMBAT });
    const target = new Unit("t", { template: COMBAT });
    actor.pipelines.damage.addHook(
      Stage.MODIFY,
      (resolution) => {
        for (const part of resolution.parts) {
          part.expression = Expression.parse(part.expression).scaleDice(2).text;
        }
      },
      1,
    );
    const result = actor.act("hit", target, { rng: new Xoshiro128StarStar(42) });
    assert.equal(result.damage?.parts[0].expression, "2d6");
  });

  test("intake hooks run on the target", () => {
    const actor = new Unit("a", { template: COMBAT });
    const target = new Unit("t", { template: COMBAT, tags: ["fireproof"] });
    target.pipelines.intake.addHook(
      IntakeStage.ADJUST,
      (resolution) => {
        if (resolution.unit.tags.includes("fireproof")) {
          for (const instance of resolution.instances) {
            if (instance.type === "fire") {
              instance.adjusted = 0;
            }
          }
        }
        resolution.tags.add("immune");
      },
      1,
    );
    const result = actor.act("hit", target, { rng: new Xoshiro128StarStar(42) });
    assert.deepEqual(plain(result.intake), { instances: plain(result.intake?.instances), total: 0, changes: [], tags: ["immune"] });
    assert.equal(target.resolve().resources.get("hit_points")?.current, 20);
  });

  test("takeDamage accepts instances and plain objects", () => {
    const unit = new Unit("t", { template: COMBAT });
    assert.equal(unit.takeDamage([new DamageInstance("cold", 3)]).total, 3);
    assert.equal(unit.takeDamage([{ type: "cold", amount: 2 }]).total, 2);
    assert.equal(unit.resolve().resources.get("hit_points")?.current, 15);
    throwsSpec(() => unit.takeDamage([{ type: "cold", amount: -1 }]), ErrorCode.INVALID_AMOUNT, null);
    throwsSpec(() => new Unit("x").takeDamage([]), ErrorCode.INVALID_DEFINITION, "x");
  });

  test("tag modifiers keep their text", () => {
    const modifier = new Modifier({ id: "adv", target: ModifierTarget.tagged("attack"), operation: Operation.TAG, value: "advantage" });
    assert.equal(modifier.value, null);
    assert.equal(modifier.toJSON().value, "advantage");
    assert.deepEqual(Modifier.fromJSON(modifier.toJSON()), modifier);
  });

  test("template actions and unit actions merge", () => {
    const unit = Unit.fromJSON({ id: "u", actions: { kick: { check: { roll: "1d20" } } } }, COMBAT);
    assert.deepEqual([...unit.actions.keys()], ["hit", "kick"]);
    throwsSpec(() => unit.act("nope", unit), ErrorCode.UNKNOWN_ACTION, "nope");
  });

  test("initial sets the starting amount", () => {
    assert.equal(new Unit("u", { template: COMBAT }).resolve().resources.get("shield")?.current, 0);
  });
});
