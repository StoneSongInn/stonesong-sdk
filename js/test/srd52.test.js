// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  INSTALLERS,
  IntakeStage,
  Modifier,
  ModifierTarget,
  Operation,
  Pipelines,
  Stage,
  Xoshiro128StarStar,
  defaultRegistry,
  srd52,
} from "../src/index.js";
import { loadFile, runCase } from "./vectors.js";

/** @typedef {import("../src/units/unit.js").Unit} Unit */

const ruleset = defaultRegistry().compose("srd52");

/**
 * A ready-made unit (`{"ready_made": name, "conditions"?: [names]}`, given
 * each listed condition with addCondition) or a unit from data.
 * @param {any} data
 * @returns {Unit}
 */
function unit(data) {
  if (!("ready_made" in data)) {
    return ruleset.createUnit(data);
  }
  const subject = ruleset.unit(data.ready_made, data.ready_made);
  for (const name of data.conditions ?? []) {
    subject.addCondition(name);
  }
  return subject;
}

/**
 * The values of the listed stats only.
 * @param {Unit} subject
 * @param {Record<string, number>} expected
 */
function listed(subject, expected) {
  const values = subject.variables();
  return Object.fromEntries(Object.keys(expected).map((name) => [name, values.get(name)]));
}

/** @param {any} value */
function json(value) {
  return JSON.parse(JSON.stringify(value));
}

/** @param {any[] | undefined} modifiers */
function modifiers(modifiers) {
  return (modifiers ?? []).map((m) => Modifier.fromJSON(m));
}

let vectorCount = 0;

describe("srd52 template vectors", () => {
  const data = loadFile("rulesets/srd52/template.json");
  test("the composed template", () => assert.deepEqual(json(ruleset.template), data.template));
  for (const c of data.cases) {
    vectorCount++;
    test(c.name, () => assert.deepEqual(listed(unit(c.unit), c.result.variables), c.result.variables));
  }
});

describe("srd52 unit vectors", () => {
  for (const c of loadFile("rulesets/srd52/units.json").cases) {
    vectorCount++;
    test(c.name, () => {
      const subject = ruleset.unit(c.name, c.name);
      assert.deepEqual(listed(subject, c.result.variables), c.result.variables);
      assert.deepEqual([...subject.actions.keys()], c.result.actions);
    });
  }
});

describe("srd52 check vectors", () => {
  for (const c of loadFile("rulesets/srd52/checks.json").cases) {
    vectorCount++;
    test(c.name, () => {
      const result = unit(c.unit).check(c.check.name, {
        targetNumber: c.check.target_number ?? null,
        modifiers: modifiers(c.check.modifiers),
        rng: new Xoshiro128StarStar(c.seed),
      });
      assert.deepEqual(json(result), c.result);
    });
  }
});

describe("srd52 action vectors", () => {
  for (const c of loadFile("rulesets/srd52/actions.json").cases) {
    vectorCount++;
    test(c.name, () => {
      const actor = unit(c.actor);
      const target = unit(c.target);
      const result = actor.act(c.act.name, target, {
        modifiers: modifiers(c.act.modifiers),
        rng: new Xoshiro128StarStar(c.seed),
      });
      assert.deepEqual({ ...json(result), target_resources: json(target.resolve()).resources }, c.result);
    });
  }
});

describe("srd52 damage vectors", () => {
  for (const c of loadFile("rulesets/srd52/damage.json").cases) {
    vectorCount++;
    test(c.name, () => {
      const target = unit(c.target);
      const intake = target.takeDamage(c.instances, {
        tags: c.tags ?? [],
        rng: c.seed === undefined ? undefined : new Xoshiro128StarStar(c.seed),
      });
      const resources = target.resolve().resources;
      assert.deepEqual(
        {
          intake: json(intake),
          hit_points: resources.get("hit_points")?.current,
          temporary_hit_points: resources.get("temporary_hit_points")?.current,
        },
        c.result,
      );
    });
  }
});

describe("srd52 condition vectors", () => {
  for (const c of loadFile("rulesets/srd52/conditions.json").cases) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const subject = unit(c.unit);
        return { results: c.operations.map((/** @type {any} */ op) => operation(subject, op)) };
      }),
    );
  }
});

/**
 * Run one condition operation.
 * @param {Unit} subject
 * @param {any} op
 */
function operation(subject, op) {
  switch (op.op) {
    case "add_condition":
      return subject.addCondition(op.name);
    case "remove_condition":
      return subject.removeCondition(op.name);
    case "active_conditions":
      return subject.activeConditions();
    case "effective_tags":
      return subject.effectiveTags();
    case "variables":
      return Object.fromEntries(subject.variables());
    case "check":
      return subject.check(op.check, { targetNumber: op.target_number ?? null, rng: new Xoshiro128StarStar(op.seed) });
    default:
      throw new Error(`unknown operation ${op.op}`);
  }
}

test("every srd52 vector ran", () => {
  assert.equal(vectorCount, 120);
});

describe("srd52 hooks", () => {
  test("the module example", () => {
    const goblin = ruleset.unit("goblin_warrior", "goblin");
    const guard = ruleset.unit("guard", "guard");
    const advantage = new Modifier({
      id: "adv",
      target: ModifierTarget.tagged("attack_roll"),
      operation: Operation.TAG,
      value: "advantage",
    });
    const result = goblin.act("scimitar", guard, { modifiers: [advantage], rng: new Xoshiro128StarStar(4) });
    assert.deepEqual(result.check.tags, ["advantage", "critical_hit"]);
    assert.deepEqual(
      result.damage?.parts.map((part) => part.expression),
      ["(2d6 + ability.dex_mod)", "2d4"],
    );
  });

  test("install adds the seven hooks after each stage's default", () => {
    const pipelines = new Pipelines();
    srd52.install(pipelines);
    assert.equal(srd52.HOOK_ORDER, 100);
    assert.equal(INSTALLERS.srd52, srd52.install);
    assert.equal(pipelines.check.hooks(Stage.MODIFY).at(-1), srd52.advantage);
    assert.deepEqual(pipelines.check.hooks(Stage.EVALUATE).slice(-3), [
      srd52.naturalResults,
      srd52.automaticFailure,
      srd52.automaticCritical,
    ]);
    assert.equal(pipelines.intake.hooks(IntakeStage.APPLY).at(-1), srd52.undeadFortitude);
    assert.equal(pipelines.damage.hooks(Stage.MODIFY).at(-1), srd52.criticalDamage);
    assert.equal(pipelines.intake.hooks(IntakeStage.ADJUST).at(-1), srd52.damageDefenses);
  });

  test("advantage replaces only a plain 1d20", () => {
    const resolution = /** @type {any} */ ({ tags: new Set(["advantage"]), baseExpression: "2d20kl1 + 1d20 + 1d6" });
    srd52.advantage(resolution);
    assert.equal(resolution.baseExpression, "((2d20kl1 + 2d20kh1) + 1d6)");
    const none = /** @type {any} */ ({ tags: new Set(["disadvantage"]), baseExpression: "1d6 + 2" });
    srd52.advantage(none);
    assert.equal(none.baseExpression, "1d6 + 2");
  });
});
