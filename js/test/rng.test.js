// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { ErrorCode, RandomSource, SpecError, SystemRandom, Xoshiro128StarStar } from "../src/index.js";
import { load } from "./vectors.js";

/** Wraps a source and counts nextUint32() calls. */
class CountingSource extends RandomSource {
  /** @param {RandomSource} inner */
  constructor(inner) {
    super();
    this.inner = inner;
    this.draws = 0;
  }

  nextUint32() {
    this.draws += 1;
    return this.inner.nextUint32();
  }
}

describe("xoshiro128** vectors", () => {
  for (const c of load("rng/xoshiro128starstar.json")) {
    test(c.name, () => {
      const rng = new Xoshiro128StarStar(c.seed);
      assert.deepEqual(rng.state, c.state);
      assert.deepEqual(
        c.outputs.map(() => rng.nextUint32()),
        c.outputs,
      );
    });
  }
});

describe("intBetween vectors", () => {
  for (const c of load("rng/int-between.json")) {
    test(c.name, () => {
      const rng = new CountingSource(new Xoshiro128StarStar(c.seed));
      if (c.error) {
        assert.throws(() => rng.intBetween(c.lo, c.hi), { name: "SpecError", code: c.error.code });
        return;
      }
      assert.deepEqual(
        c.values.map(() => rng.intBetween(c.lo, c.hi)),
        c.values,
      );
      assert.equal(rng.draws, c.draws);
    });
  }
});

describe("Xoshiro128StarStar seeds", () => {
  test("rejects invalid seeds", () => {
    for (const seed of [-1, 1.5, 2 ** 53, -1n, 2n ** 64n, "1", null, true]) {
      assert.throws(() => new Xoshiro128StarStar(/** @type {any} */ (seed)), {
        name: "SpecError",
        code: ErrorCode.INVALID_SEED,
      });
    }
  });

  test("accepts bigint seeds across the 64-bit range", () => {
    assert.deepEqual(new Xoshiro128StarStar(42n).state, new Xoshiro128StarStar(42).state);
    new Xoshiro128StarStar(2n ** 64n - 1n).nextUint32();
  });
});

describe("SystemRandom", () => {
  test("values stay in range", () => {
    const rng = new SystemRandom();
    const seen = new Set();
    for (let i = 0; i < 500; i++) {
      const value = rng.intBetween(1, 6);
      assert.ok(value >= 1 && value <= 6);
      seen.add(value);
    }
    assert.ok(seen.size > 1);
  });

  test("errors are SpecError instances", () => {
    assert.throws(() => new SystemRandom().intBetween(6, 1), SpecError);
  });
});
