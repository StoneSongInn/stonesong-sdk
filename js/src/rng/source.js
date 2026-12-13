// @ts-check
import { ErrorCode, SpecError } from "../errors.js";

/** Largest integer every implementation represents exactly (2^53 - 1). */
export const MAX_SAFE_INTEGER = Number.MAX_SAFE_INTEGER;

const TWO_32 = 2 ** 32;

/**
 * A source of uniformly distributed random integers.
 *
 * Subclasses implement {@link RandomSource#nextUint32}; {@link RandomSource#intBetween}
 * is derived from it exactly as spec/rng.md requires.
 *
 * @abstract
 */
export class RandomSource {
  /**
   * Return the next integer in [0, 2^32 - 1].
   * @returns {number}
   */
  nextUint32() {
    throw new Error(`${this.constructor.name} must implement nextUint32()`);
  }

  /**
   * Return a uniformly distributed integer in [lo, hi] (inclusive).
   *
   * @param {number} lo
   * @param {number} hi
   * @returns {number}
   * @throws {SpecError} `invalid_range` unless lo <= hi, both are safe
   *   integers, and the range spans at most 2^32 values.
   */
  intBetween(lo, hi) {
    // hi - lo may be inexact above 2^53, but then it is far above 2^32 and
    // the range is rejected either way.
    if (!Number.isSafeInteger(lo) || !Number.isSafeInteger(hi) || lo > hi || hi - lo + 1 > TWO_32) {
      throw new SpecError(ErrorCode.INVALID_RANGE);
    }
    const n = hi - lo + 1;
    const limit = TWO_32 - (TWO_32 % n);
    for (;;) {
      const x = this.nextUint32();
      if (x < limit) {
        return lo + (x % n);
      }
    }
  }
}

/** A non-deterministic source backed by `crypto.getRandomValues`. */
export class SystemRandom extends RandomSource {
  #buffer = new Uint32Array(64);
  #index = 64;

  /** @returns {number} */
  nextUint32() {
    if (this.#index === this.#buffer.length) {
      globalThis.crypto.getRandomValues(this.#buffer);
      this.#index = 0;
    }
    return this.#buffer[this.#index++];
  }
}
