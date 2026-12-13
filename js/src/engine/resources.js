// @ts-check
/**
 * Resources: quantities that are spent and restored. See spec/engine.md.
 * @module stonesong-sdk/engine/resources
 */
import { ErrorCode, SpecError } from "../errors.js";
import { MAX_SAFE_INTEGER } from "../rng/source.js";
import { has, hasUnknownKeys, isObject, isSafeInt, noNegativeZero } from "./common.js";

const FIELDS = new Set(["current", "minimum", "maximum"]);

/** The outcome of changing a resource. Immutable. */
export class ResourceChange {
  /**
   * @param {number} before
   * @param {number} after
   * @param {number} requested
   * @param {number} applied
   */
  constructor(before, after, requested, applied) {
    this.before = before;
    this.after = after;
    this.requested = requested;
    this.applied = applied;
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { before: this.before, after: this.after, requested: this.requested, applied: this.applied };
  }
}

/**
 * A clamped quantity, such as hit points.
 *
 * @example
 * const hp = new Resource({ maximum: 12 });
 * hp.change(-20).applied; // -12
 */
export class Resource {
  #current;
  #minimum;
  #maximum;

  /**
   * @param {object} options
   * @param {number} options.maximum Highest allowed amount.
   * @param {number | null} [options.current] Present amount; default (or null) `maximum`.
   * @param {number} [options.minimum] Lowest allowed amount; default `0`.
   * @throws {SpecError} `invalid_definition` for an invalid range.
   */
  constructor({ maximum, current = null, minimum = 0 }) {
    const start = current ?? maximum;
    if (!isSafeInt(maximum) || !isSafeInt(start) || !isSafeInt(minimum)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    if (minimum > maximum || maximum - minimum > MAX_SAFE_INTEGER) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    this.#minimum = noNegativeZero(minimum);
    this.#maximum = noNegativeZero(maximum);
    this.#current = noNegativeZero(Math.max(minimum, Math.min(start, maximum)));
  }

  /**
   * Create a resource from its serialized form, rejecting unknown fields.
   * @param {any} data
   * @returns {Resource}
   * @throws {SpecError} `invalid_definition`.
   */
  static fromJSON(data) {
    if (!isObject(data) || hasUnknownKeys(data, FIELDS) || !has(data, "maximum")) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    return new Resource({
      maximum: data.maximum,
      current: has(data, "current") ? data.current : null,
      minimum: has(data, "minimum") ? data.minimum : 0,
    });
  }

  /** The serialized form. */
  toJSON() {
    return { current: this.#current, minimum: this.#minimum, maximum: this.#maximum };
  }

  /** Present amount. */
  get current() {
    return this.#current;
  }

  /** Lowest allowed amount. */
  get minimum() {
    return this.#minimum;
  }

  /** Highest allowed amount. */
  get maximum() {
    return this.#maximum;
  }

  /**
   * Add amount (negative to spend), clamped to the range.
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `invalid_amount` or `overflow`; the resource is unchanged.
   */
  change(amount) {
    if (!isSafeInt(amount)) {
      throw new SpecError(ErrorCode.INVALID_AMOUNT);
    }
    return this.#apply(amount);
  }

  /**
   * Set the amount, clamped to the range.
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `invalid_amount` or `overflow`; the resource is unchanged.
   */
  set(amount) {
    if (!isSafeInt(amount)) {
      throw new SpecError(ErrorCode.INVALID_AMOUNT);
    }
    return this.#apply(amount - this.#current);
  }

  /** @param {number} requested */
  #apply(requested) {
    // An out-of-range difference of safe integers rounds to at least 2^53,
    // so this check is exact.
    if (!Number.isSafeInteger(requested)) {
      throw new SpecError(ErrorCode.OVERFLOW);
    }
    const before = this.#current;
    const after = noNegativeZero(Math.max(this.#minimum, Math.min(before + requested, this.#maximum)));
    this.#current = after;
    return new ResourceChange(before, after, noNegativeZero(requested), noNegativeZero(after - before));
  }

  toString() {
    return `Resource(current=${this.#current}, minimum=${this.#minimum}, maximum=${this.#maximum})`;
  }
}
