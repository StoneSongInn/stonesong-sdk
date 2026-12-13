// @ts-check
import { ErrorCode, SpecError } from "../errors.js";
import { RandomSource } from "./source.js";

const MASK64 = (1n << 64n) - 1n;

/**
 * @param {number} x
 * @param {number} k
 */
function rotl(x, k) {
  return ((x << k) | (x >>> (32 - k))) >>> 0;
}

/**
 * xoshiro128** 1.1, seeded with SplitMix64.
 *
 * The same seed produces the same sequence in every stonesong-sdk language. Not
 * suitable where unpredictability matters; use {@link SystemRandom} for that.
 *
 * @example
 * const rng = new Xoshiro128StarStar(42);
 * rng.intBetween(1, 20); // 15
 */
export class Xoshiro128StarStar extends RandomSource {
  #s = new Uint32Array(4);

  /**
   * @param {number | bigint} seed An integer in [0, 2^64 - 1]. Numbers must be
   *   safe integers; use a bigint for larger seeds.
   * @throws {SpecError} `invalid_seed` if seed is not such an integer.
   */
  constructor(seed) {
    super();
    let x;
    if (typeof seed === "bigint") {
      x = seed;
    } else if (Number.isSafeInteger(seed)) {
      x = BigInt(seed);
    } else {
      throw new SpecError(ErrorCode.INVALID_SEED);
    }
    if (x < 0n || x > MASK64) {
      throw new SpecError(ErrorCode.INVALID_SEED);
    }
    const splitmix64 = () => {
      x = (x + 0x9e3779b97f4a7c15n) & MASK64;
      let z = x;
      z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
      z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
      return z ^ (z >> 31n);
    };
    const a = splitmix64();
    const b = splitmix64();
    this.#s[0] = Number(a & 0xffffffffn);
    this.#s[1] = Number(a >> 32n);
    this.#s[2] = Number(b & 0xffffffffn);
    this.#s[3] = Number(b >> 32n);
  }

  /** The current four 32-bit state words. @returns {number[]} */
  get state() {
    return Array.from(this.#s);
  }

  /** @returns {number} */
  nextUint32() {
    const s = this.#s;
    const result = Math.imul(rotl(Math.imul(s[1], 5) >>> 0, 7), 9) >>> 0;
    const t = (s[1] << 9) >>> 0;
    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = rotl(s[3], 11);
    return result;
  }
}
