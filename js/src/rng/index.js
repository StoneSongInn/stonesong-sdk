// @ts-check
/**
 * Random number generation (layer 0). See spec/rng.md.
 *
 * @module stonesong-sdk/rng
 */
export { MAX_SAFE_INTEGER, RandomSource, SystemRandom } from "./source.js";
export { Xoshiro128StarStar } from "./xoshiro.js";
