// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { ErrorCode, Expression, roll, Xoshiro128StarStar } from "../src/index.js";
import { load } from "./vectors.js";

describe("parse vectors", () => {
  for (const c of load("dice/parse.json")) {
    test(JSON.stringify(c.expression.slice(0, 60)), () => {
      if (c.error) {
        assert.throws(() => Expression.parse(c.expression), {
          name: "SpecError",
          code: c.error.code,
          position: c.error.position,
        });
      } else {
        assert.equal(Expression.parse(c.expression).canonical(), c.canonical);
      }
    });
  }
});

describe("transform vectors", () => {
  for (const c of load("dice/transforms.json")) {
    test(c.name, () => {
      const action = () => {
        const expression = Expression.parse(c.expression);
        return "scale" in c.transform
          ? expression.scaleDice(c.transform.scale).text
          : expression.replaceDice(c.transform.replace[0], c.transform.replace[1]).text;
      };
      if (c.error) {
        assert.throws(action, (/** @type {any} */ error) => {
          assert.equal(error.name, "SpecError");
          assert.deepEqual([error.code, error.position], [c.error.code, c.error.position ?? null]);
          return true;
        });
      } else {
        assert.equal(action(), c.result);
      }
    });
  }
});

describe("evaluate vectors", () => {
  for (const c of load("dice/evaluate.json")) {
    test(`${c.expression} ${JSON.stringify(c.variables ?? {})}`, () => {
      const expression = Expression.parse(c.expression);
      const rng = new Xoshiro128StarStar(c.seed);
      if (c.error) {
        assert.throws(() => expression.evaluate(rng, c.variables), {
          name: "SpecError",
          code: c.error.code,
          position: c.error.position,
        });
      } else {
        // Compare the serialized form, as the other languages do.
        assert.deepEqual(JSON.parse(JSON.stringify(expression.evaluate(rng, c.variables))), c.result);
      }
    });
  }
});

describe("Expression API", () => {
  test("text and toString preserve the input", () => {
    const expression = Expression.parse(" 2d6 + 1 ");
    assert.equal(expression.text, " 2d6 + 1 ");
    assert.equal(String(expression), " 2d6 + 1 ");
  });

  test("variables are sorted and unique", () => {
    assert.deepEqual(Expression.parse("max(level, b) + a + level").variables(), ["a", "b", "level"]);
  });

  test("accepts a Map of variables", () => {
    const result = Expression.parse("x * 2").evaluate(new Xoshiro128StarStar(0), new Map([["x", 21]]));
    assert.equal(result.total, 42);
  });

  test("rejects invalid variable values", () => {
    for (const value of [1.5, 2 ** 53, NaN, "3", true]) {
      assert.throws(() => Expression.parse("x").evaluate(new Xoshiro128StarStar(0), { x: /** @type {any} */ (value) }), {
        code: ErrorCode.INVALID_VARIABLE,
        position: null,
      });
    }
  });

  test("never produces negative zero", () => {
    assert.ok(Object.is(roll("0 * -5").total, 0));
    assert.ok(Object.is(roll("-0").total, 0));
    assert.ok(Object.is(roll("-x", undefined, { x: 0 }).total, 0));
  });

  test("results are immutable", () => {
    const result = roll("2d6", new Xoshiro128StarStar(1));
    assert.ok(Object.isFrozen(result) && Object.isFrozen(result.dice) && Object.isFrozen(result.dice[0]));
  });

  test("roll defaults to SystemRandom", () => {
    const { total } = roll("3d6");
    assert.ok(total >= 3 && total <= 18);
  });

  test("error message includes the position", () => {
    assert.throws(() => Expression.parse("1 +"), { message: "unexpected end at position 3" });
  });

  test("rejects non-string input", () => {
    assert.throws(() => Expression.parse(/** @type {any} */ (5)), TypeError);
  });
});
