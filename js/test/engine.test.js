// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  CheckRequest,
  DamagePart,
  DamagePipeline,
  DamageRequest,
  ErrorCode,
  Expression,
  Modifier,
  ModifierTarget,
  Operation,
  Pipeline,
  Resource,
  SpecError,
  STAGES,
  Stage,
  Stat,
  StatBlock,
  Target,
  TargetKind,
  Xoshiro128StarStar,
  applyModifiers,
  resolveCheck,
  resolveDamage,
} from "../src/index.js";
import * as engine from "../src/engine/index.js";
import { load } from "./vectors.js";

/**
 * Run action; compare its serialized result, or the SpecError it throws,
 * with the vector case.
 * @param {any} c
 * @param {() => any} action
 */
function runCase(c, action) {
  if (c.error) {
    assert.throws(action, (/** @type {any} */ error) => {
      assert.ok(error instanceof SpecError, `expected SpecError, got ${error}`);
      assert.deepEqual(
        { code: error.code, position: error.position, subject: error.subject },
        { code: c.error.code, position: c.error.position ?? null, subject: c.error.subject ?? null },
      );
      return true;
    });
  } else {
    assert.deepEqual(JSON.parse(JSON.stringify(action())), c.result);
  }
}

let vectorCount = 0;


describe("engine modifier vectors", () => {
  for (const c of load("engine/modifiers.json")) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const modifiers = c.modifiers.map((/** @type {any} */ m) => Modifier.fromJSON(m));
        const target = new Target(c.target.name, c.target.tags ?? []);
        return applyModifiers(target, c.base, modifiers, c.variables);
      }),
    );
  }
});

describe("engine stat vectors", () => {
  for (const c of load("engine/stats.json")) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const block = StatBlock.fromJSON(c.stat_block);
        const modifiers = c.modifiers.map((/** @type {any} */ m) => Modifier.fromJSON(m));
        return { stats: Object.fromEntries(block.resolve(modifiers)) };
      }),
    );
  }
});

describe("engine resource vectors", () => {
  for (const c of load("engine/resources.json")) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => {
        const resource = Resource.fromJSON(c.resource);
        const initial = resource.current;
        const changes = c.operations.map((/** @type {Record<string, number>} */ operation) => {
          const [[kind, amount]] = Object.entries(operation);
          return kind === "change" ? resource.change(amount) : resource.set(amount);
        });
        return { initial, changes };
      }),
    );
  }
});

describe("engine check vectors", () => {
  for (const c of load("engine/checks.json")) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => resolveCheck(CheckRequest.fromJSON(c.request), new Xoshiro128StarStar(c.seed))),
    );
  }
});

describe("engine damage vectors", () => {
  for (const c of load("engine/damage.json")) {
    vectorCount++;
    test(c.name, () =>
      runCase(c, () => resolveDamage(DamageRequest.fromJSON(c.request), new Xoshiro128StarStar(c.seed))),
    );
  }
});

test("every engine vector ran", () => {
  assert.equal(vectorCount, 133);
});

describe("pipeline hooks", () => {
  test("hooks run in order around the defaults", () => {
    /** @type {string[]} */
    const calls = [];
    const pipeline = new Pipeline();
    pipeline.addHook(Stage.ROLL, (r) => calls.push(`after:${r.roll !== null}`), 1);
    pipeline.addHook(Stage.ROLL, (r) => calls.push(`before:${r.roll !== null}`), -1);
    pipeline.addHook(Stage.ROLL, () => calls.push("after-second"), 1);
    pipeline.resolve(new CheckRequest({ name: "c", roll: "1d20" }), new Xoshiro128StarStar(0));
    assert.deepEqual(calls, ["before:false", "after:true", "after-second"]);
  });

  test("stages run in order", () => {
    /** @type {string[]} */
    const seen = [];
    const pipeline = new Pipeline();
    for (const stage of [...STAGES].reverse()) {
      pipeline.addHook(stage, () => seen.push(stage));
    }
    pipeline.resolve(new CheckRequest({ name: "c", roll: "1" }), new Xoshiro128StarStar(0));
    assert.deepEqual(seen, ["build", "modify", "roll", "evaluate", "finalize"]);
  });

  test("a build hook can add modifiers", () => {
    const pipeline = new Pipeline();
    pipeline.addHook(Stage.BUILD, (r) => {
      r.request.modifiers.push(new Modifier({ id: "aid", target: "c", operation: "add", value: "2" }));
    });
    const result = pipeline.resolve(new CheckRequest({ name: "c", roll: "10" }), new Xoshiro128StarStar(0));
    assert.equal(result.total, 12);
    assert.deepEqual(result.applied, ["aid"]);
  });

  test("a modify hook can replace the roll", () => {
    const pipeline = new Pipeline();
    pipeline.addHook(
      Stage.MODIFY,
      (r) => {
        r.baseExpression = "2d20kh1";
      },
      1,
    );
    const result = pipeline.resolve(new CheckRequest({ name: "c", roll: "1d20" }), new Xoshiro128StarStar(3));
    assert.equal(result.expression, "(2d20kh1)");
    assert.equal(result.total, 18); // 2d20 with seed 3 rolls 1 and 18
  });

  test("an evaluate hook can tag and change success", () => {
    const pipeline = new Pipeline();
    pipeline.addHook(
      Stage.EVALUATE,
      (r) => {
        if (r.roll?.dice[0].rolls[0].value === 1) {
          r.tags.add("fumble");
          r.success = false;
        }
      },
      1,
    );
    const request = new CheckRequest({ name: "c", roll: "2d20kl1 + 100", targetNumber: 10 });
    const result = pipeline.resolve(request, new Xoshiro128StarStar(3));
    assert.deepEqual([result.tags, result.success, result.total], [["fumble"], false, 101]);
  });

  test("hook errors propagate", () => {
    const pipeline = new Pipeline();
    pipeline.addHook(
      Stage.FINALIZE,
      () => {
        throw new RangeError("hook failed");
      },
      -1,
    );
    assert.throws(() => pipeline.resolve(new CheckRequest({ name: "c", roll: "1" })), RangeError);
  });

  test("pipelines are independent", () => {
    const first = new Pipeline();
    first.addHook(Stage.FINALIZE, () => {});
    assert.equal(first.hooks(Stage.FINALIZE).length, 2);
    assert.equal(new Pipeline().hooks(Stage.FINALIZE).length, 1);
  });

  test("rejects a non-integer order and an unknown stage", () => {
    assert.throws(() => new Pipeline().addHook(Stage.BUILD, () => {}, 1.5), TypeError);
    assert.throws(() => new Pipeline().addHook("nope", () => {}), TypeError);
  });
});

describe("construction", () => {
  test("constructors match fromJSON", () => {
    const typed = new Modifier({ id: "m", target: "#t", operation: "add", value: "2", source: "s", priority: 1, group: "g" });
    assert.deepEqual(Modifier.fromJSON(typed.toJSON()).toJSON(), typed.toJSON());
    const request = new CheckRequest({ name: "c", roll: "1d20", targetNumber: 5, variables: new Map([["x", 1]]) });
    const loaded = CheckRequest.fromJSON({ name: "c", roll: "1d20", target_number: 5, variables: { x: 1 } });
    assert.deepEqual(
      JSON.stringify(resolveCheck(request, new Xoshiro128StarStar(1))),
      JSON.stringify(resolveCheck(loaded, new Xoshiro128StarStar(1))),
    );
  });

  test("modifiers and results are immutable", () => {
    const modifier = new Modifier({ id: "m", target: "x", operation: "add", value: "1" });
    const outcome = applyModifiers(new Target("x"), 1, [modifier]);
    assert.ok(Object.isFrozen(modifier) && Object.isFrozen(outcome) && Object.isFrozen(outcome.applied));
    assert.ok(Object.isFrozen(resolveCheck(new CheckRequest({ name: "c", roll: "1" }))));
  });

  test("stat block rejects duplicate names", () => {
    assert.throws(() => new StatBlock([new Stat("a", { base: 1 }), new Stat("a", { base: 2 })]), {
      code: ErrorCode.INVALID_DEFINITION,
      subject: "a",
    });
  });

  test("stat block round trips", () => {
    const data = { stats: { a: { base: 1 }, b: { formula: "a + 1", tags: ["t"] } } };
    assert.deepEqual(StatBlock.fromJSON(data).toJSON(), data);
  });

  test("stat block resolves in name order", () => {
    const block = new StatBlock([new Stat("b", { formula: "a + 1" }), new Stat("a", { base: 1 })]);
    assert.deepEqual([...block.resolve().keys()], ["a", "b"]);
  });

  test("resource reports its state", () => {
    const hp = new Resource({ maximum: 10, current: 4, minimum: -2 });
    hp.change(-10);
    assert.deepEqual(hp.toJSON(), { current: -2, minimum: -2, maximum: 10 });
  });

  test("failed resource operations change nothing", () => {
    const hp = new Resource({ maximum: 10, current: 5 });
    for (const amount of [1.5, NaN, "1", true, 2 ** 53]) {
      assert.throws(() => hp.change(/** @type {any} */ (amount)), { code: ErrorCode.INVALID_AMOUNT });
    }
    const wide = new Resource({ maximum: Number.MAX_SAFE_INTEGER, current: Number.MAX_SAFE_INTEGER, minimum: 0 });
    assert.throws(() => wide.set(-Number.MAX_SAFE_INTEGER), { code: ErrorCode.OVERFLOW });
    assert.equal(hp.current, 5);
    assert.equal(wide.current, Number.MAX_SAFE_INTEGER);
  });

  test("check request validates variables", () => {
    assert.throws(() => new CheckRequest({ name: "c", roll: "x", variables: { x: 1.5 } }), {
      code: ErrorCode.INVALID_VARIABLE,
      subject: "c",
      position: null,
    });
  });

  test("resolveCheck defaults to SystemRandom", () => {
    const { total } = resolveCheck(new CheckRequest({ name: "c", roll: "1d20" }));
    assert.ok(total >= 1 && total <= 20);
  });

  test("error message names the subject", () => {
    assert.throws(() => new CheckRequest({ name: "c", roll: "1d20 +" }), {
      message: "unexpected end in c at position 6",
    });
    assert.equal(new SpecError(ErrorCode.OVERFLOW).withSubject("m").message, "overflow in m");
    const named = new SpecError(ErrorCode.OVERFLOW, null, undefined, "a");
    assert.equal(named.withSubject("b"), named);
  });

  test("never produces negative zero", () => {
    const zero = new Modifier({ id: "z", target: "x", operation: "multiply", value: "0" });
    assert.ok(Object.is(applyModifiers(new Target("x"), -5, [zero]).value, 0));
    assert.ok(Object.is(applyModifiers(new Target("x"), -0, []).value, 0));
    const change = new Resource({ maximum: 5 }).change(-0);
    assert.ok(Object.is(change.requested, 0) && Object.is(change.applied, 0));
    const result = resolveCheck(new CheckRequest({ name: "c", roll: "-x", variables: { x: 0 }, targetNumber: -0 }));
    assert.ok(Object.is(result.total, 0) && Object.is(result.margin, 0) && Object.is(result.targetNumber, 0));
  });

  test("diceNodes lists dice terms in evaluation order", () => {
    const positions = Expression.parse("max(1d4, 2) + -(3d6) * 1d8").diceNodes().map((d) => d.position);
    assert.deepEqual(positions, [4, 16, 23]);
  });

  test("the engine subpath exports the same API", () => {
    assert.equal(engine.Pipeline, Pipeline);
    assert.deepEqual(STAGES, ["build", "modify", "roll", "evaluate", "finalize"]);
  });
});

describe("modifier targets", () => {
  test("tagged and named targets match and serialize", () => {
    const tagged = new Modifier({ id: "m", target: ModifierTarget.tagged("attack"), operation: Operation.ADD, value: "1" });
    assert.ok(tagged.target.equals(ModifierTarget.parse("#attack")));
    assert.equal(tagged.toJSON().target, "#attack");
    assert.equal(JSON.stringify(ModifierTarget.tagged("attack")), '"#attack"');
    assert.ok(tagged.matches(new Target("hit", ["attack"])));
    assert.ok(!tagged.matches(new Target("attack")));
    const named = new Modifier({ id: "m", target: ModifierTarget.named("attack"), operation: Operation.ADD, value: "1" });
    assert.equal(named.target.kind, TargetKind.NAME);
    assert.equal(String(named.target), "attack");
    assert.ok(named.matches(new Target("attack")));
    const fromText = new Modifier({ id: "m", target: "attack", operation: "add", value: "1" });
    assert.deepEqual(fromText.toJSON(), named.toJSON());
  });

  test("invalid targets are invalid_modifier", () => {
    for (const target of [ModifierTarget.tagged("Bad"), ModifierTarget.named(""), "#", new ModifierTarget("other", "x"), 5]) {
      assert.throws(
        // @ts-ignore deliberately invalid
        () => new Modifier({ id: "m", target, operation: Operation.ADD, value: "1" }),
        (error) => error instanceof SpecError && error.code === ErrorCode.INVALID_MODIFIER && error.subject === "m",
      );
    }
  });

  test("ModifierTarget is immutable", () => {
    assert.ok(Object.isFrozen(ModifierTarget.named("x")));
  });
});
