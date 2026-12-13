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
    case "add_condition":
      return unit.addCondition(op.name);
    case "remove_condition":
      return unit.removeCondition(op.name);
    case "active_conditions":
      return unit.activeConditions();
    case "effective_tags":
      return unit.effectiveTags();
    case "check":
      return unit.check(op.check, { targetNumber: op.target_number ?? null, rng: new Xoshiro128StarStar(op.seed) });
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
        const results = c.calls.map((/** @type {any} */ call) =>
          Array.isArray(call) ? unit.takeDamage(call) : unit.takeDamage(call.instances, { tags: call.tags }),
        );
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

describe("unit condition vectors", () => {
  const data = loadFile("units/conditions.json");
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const unit = makeUnit(c.template ?? data.template, c.unit);
        const results = c.operations.map((/** @type {any} */ op) => runOperation(unit, op));
        return { results, unit };
      }),
    );
  }
});

test("every unit vector ran", () => {
  assert.equal(vectorCount, 173);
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
    assert.deepEqual(plain(result.intake), { instances: plain(result.intake?.instances), total: 0, changes: [], tags: ["immune"], checks: [] });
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

describe("conditions and saves", () => {
  const template = UnitTemplate.fromJSON({
    stats: { level: { base: 2 } },
    resources: { hit_points: { maximum: "20" } },
    checks: { "save.con": { roll: "1d20", tags: ["save"] } },
    actions: {
      breath: { save: { check: "save.con", dc: "10 + level" }, on_success: "half", damage: [{ type: "cold", roll: "4d6" }] },
      bite: { check: { roll: "1d20" }, conditions: ["poisoned", "poisoned"] },
    },
    conditions: {
      poisoned: { modifiers: [{ id: "p", target: "level", operation: "add", value: "1" }], blocked_by: ["immune"] },
      asleep: { includes: ["poisoned"], tags: ["drowsy"] },
    },
    damage: { resource: "hit_points" },
  });

  test("typed definitions match fromJSON", () => {
    const typed = new UnitTemplate({
      stats: [...template.stats.values()],
      resources: [...template.resources.values()],
      checks: [...template.checks.values()],
      actions: [
        new units.ActionDefinition("breath", null, {
          save: new units.ActionSave("save.con", Expression.parse("10 + level")),
          onSuccess: units.OnSuccess.HALF,
          damage: [new units.ActionPart("cold", Expression.parse("4d6"))],
        }),
        new units.ActionDefinition("bite", new CheckDefinition("bite", "1d20"), { conditions: ["poisoned"] }),
      ],
      conditions: [
        new units.ConditionDefinition("poisoned", {
          modifiers: [new Modifier({ id: "p", target: ModifierTarget.named("level"), operation: Operation.ADD, value: "1" })],
          blockedBy: ["immune"],
        }),
        new units.ConditionDefinition("asleep", { includes: ["poisoned"], tags: ["drowsy"] }),
      ],
      damage: template.damage,
    });
    assert.deepEqual(plain(typed), plain(template));
    assert.deepEqual(plain(template.actions.get("bite")).conditions, ["poisoned"]);
    assert.equal(plain(template.actions.get("breath")).on_success, "half");
  });

  test("definitions reject an unknown include and a cycle", () => {
    throwsSpec(() => new UnitTemplate({ conditions: [new units.ConditionDefinition("a", { includes: ["b"] })] }), ErrorCode.UNKNOWN_CONDITION, "b");
    throwsSpec(
      () =>
        new UnitTemplate({
          conditions: [new units.ConditionDefinition("b", { includes: ["a"] }), new units.ConditionDefinition("a", { includes: ["b"] })],
        }),
      ErrorCode.CIRCULAR_DEPENDENCY,
      "a",
    );
    throwsSpec(() => new units.ActionDefinition("x", null), ErrorCode.INVALID_DEFINITION, "x");
  });

  test("conditions change effective tags and modifiers", () => {
    const unit = new Unit("u", { template, conditions: ["asleep", "asleep"] });
    assert.deepEqual(unit.conditions, ["asleep"]);
    assert.deepEqual(unit.activeConditions(), ["asleep", "poisoned"]);
    assert.deepEqual(unit.effectiveTags(), ["condition.asleep", "condition.poisoned", "drowsy"]);
    assert.equal(unit.variables().get("level"), 3);
    assert.equal(unit.removeCondition("poisoned"), false);
    throwsSpec(() => unit.addCondition("nope"), ErrorCode.UNKNOWN_CONDITION, "nope");
    assert.equal(new Unit("i", { template, tags: ["immune"] }).addCondition("poisoned"), false);
  });

  test("intake hooks see request tags and the random source, and can make checks", () => {
    const unit = new Unit("u", { template });
    unit.pipelines.intake.addHook(
      IntakeStage.APPLY,
      (resolution) => {
        if (resolution.requestTags.includes("magic")) {
          resolution.checks.push(resolution.unit.check("save.con", { rng: resolution.rng }));
        }
      },
      1,
    );
    const result = unit.takeDamage([{ type: "cold", amount: 1 }], { tags: ["magic"], rng: new Xoshiro128StarStar(1) });
    assert.equal(result.checks.length, 1);
    assert.equal(plain(result).checks[0].name, "save.con");
    throwsSpec(() => unit.takeDamage([], { tags: ["Bad"] }), ErrorCode.INVALID_DEFINITION, "u");
  });

  test("a save action halves damage on a success", () => {
    const actor = new Unit("a", { template });
    for (let seed = 0; seed < 20; seed++) {
      const target = new Unit("t", { template });
      const result = actor.act("breath", target, { rng: new Xoshiro128StarStar(seed) });
      assert.equal(result.check.name, "save.con");
      const amounts = result.damage?.parts.map((p) => p.amount) ?? [];
      const taken = result.intake?.instances.map((i) => i.amount) ?? [];
      assert.deepEqual(taken, result.check.success ? amounts.map((n) => Math.floor(n / 2)) : amounts);
    }
  });
});
