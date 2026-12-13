// @ts-check
/**
 * Check requests and results. See "Checks" in spec/engine.md.
 * @module stonesong-sdk/engine/checks
 */
import { ErrorCode, SpecError } from "../errors.js";
import { has, hasUnknownKeys, isName, isObject, isSafeInt, noNegativeZero, parse, tagList } from "./common.js";
import { Modifier, Target } from "./modifiers.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("../dice/result.js").RollResult} RollResult */

const FIELDS = new Set(["name", "tags", "roll", "target_number", "comparator", "modifiers", "variables"]);

/** How a check's total is compared with its target number. */
export const Comparator = Object.freeze({
  AT_LEAST: "at_least",
  GREATER_THAN: "greater_than",
  AT_MOST: "at_most",
  LESS_THAN: "less_than",
  EQUAL: "equal",
});

/** @typedef {typeof Comparator[keyof typeof Comparator]} ComparatorName One of the {@link Comparator} values. */

/** @type {readonly string[]} */
const COMPARATORS = Object.freeze(Object.values(Comparator));

/**
 * Compare total with targetNumber.
 * @param {ComparatorName} comparator A value of {@link Comparator}.
 * @param {number} total
 * @param {number} targetNumber
 * @returns {boolean}
 */
export function compare(comparator, total, targetNumber) {
  switch (comparator) {
    case Comparator.AT_LEAST:
      return total >= targetNumber;
    case Comparator.GREATER_THAN:
      return total > targetNumber;
    case Comparator.AT_MOST:
      return total <= targetNumber;
    case Comparator.LESS_THAN:
      return total < targetNumber;
    default:
      return total === targetNumber;
  }
}

/**
 * A request to roll a check. Validated on creation.
 *
 * The request is mutable so that `build` and `modify` hooks can adjust it;
 * assigning an invalid value to a field is not re-validated. `tags` is stored
 * as a Set, `roll` as an {@link Expression}, and `variables` as a Map.
 *
 * @example
 * const request = new CheckRequest({ name: "attack", roll: "1d20 + 3", targetNumber: 15 });
 */
export class CheckRequest {
  /**
   * @param {object} options
   * @param {string} options.name Name of the check; modifiers may target it.
   * @param {string} options.roll The base roll expression.
   * @param {Iterable<string>} [options.tags] An array or Set of names.
   * @param {number | null} [options.targetNumber] Optional integer to compare against.
   * @param {ComparatorName} [options.comparator] A value of {@link Comparator}.
   * @param {Iterable<Modifier>} [options.modifiers] Candidate modifiers.
   * @param {Map<string, number> | Record<string, number>} [options.variables]
   * @throws {SpecError} `invalid_definition`, `invalid_variable`, or the parse
   *   error of `roll`, with the check's name as subject.
   */
  constructor({
    name,
    roll,
    tags = [],
    targetNumber = null,
    comparator = Comparator.AT_LEAST,
    modifiers = [],
    variables = {},
  }) {
    const subject = isName(name) ? name : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, subject);
    if (subject === null) {
      throw invalid;
    }
    const tagsGiven = tagList(tags);
    if (tagsGiven === null || !tagsGiven.every(isName)) {
      throw invalid;
    }
    if (typeof roll !== "string") {
      throw invalid;
    }
    if (targetNumber !== null && !isSafeInt(targetNumber)) {
      throw invalid;
    }
    if (!COMPARATORS.includes(comparator)) {
      throw invalid;
    }
    /** @type {string} */
    this.name = subject;
    /** @type {Set<string>} */
    this.tags = new Set(/** @type {string[]} */ (tagsGiven));
    /** @type {Expression} */
    this.roll = parse(roll, subject, invalid);
    /** @type {number | null} */
    this.targetNumber = targetNumber === null ? null : noNegativeZero(targetNumber);
    /** @type {ComparatorName} */
    this.comparator = comparator;
    /** @type {Modifier[]} */
    this.modifiers = [...modifiers];
    const entries = variables instanceof Map ? [...variables] : Object.entries(variables ?? {});
    /** @type {Map<string, number>} */
    const values = new Map();
    for (const [key, value] of entries) {
      if (!isSafeInt(value)) {
        throw new SpecError(ErrorCode.INVALID_VARIABLE, null, undefined, subject);
      }
      values.set(key, noNegativeZero(value));
    }
    /** @type {Map<string, number>} */
    this.variables = values;
  }

  /**
   * Create a request from its serialized (snake_case) form, rejecting unknown fields.
   * @param {any} data
   * @returns {CheckRequest}
   * @throws {SpecError} `invalid_definition`, `invalid_modifier`,
   *   `invalid_variable`, or a parse error.
   */
  static fromJSON(data) {
    const name = isObject(data) ? data.name : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, isName(name) ? name : null);
    if (!isObject(data) || !isName(name) || hasUnknownKeys(data, FIELDS) || !has(data, "roll")) {
      throw invalid;
    }
    const variables = has(data, "variables") ? data.variables : {};
    const modifiers = has(data, "modifiers") ? data.modifiers : [];
    if (!isObject(variables) || !Array.isArray(modifiers)) {
      throw invalid;
    }
    // Modifiers are validated before the rest of the request, as in the
    // other implementations.
    const parsed = modifiers.map((m) => Modifier.fromJSON(m));
    return new CheckRequest({
      name,
      roll: data.roll,
      tags: has(data, "tags") ? data.tags : [],
      targetNumber: has(data, "target_number") ? data.target_number : null,
      comparator: has(data, "comparator") ? data.comparator : Comparator.AT_LEAST,
      modifiers: parsed,
      variables,
    });
  }

  /** The check as a modifier target. */
  get target() {
    return new Target(this.name, this.tags);
  }
}

/** The outcome of a check. Immutable. */
export class CheckResult {
  /**
   * @param {object} fields
   * @param {string} fields.name
   * @param {string} fields.expression The combined expression.
   * @param {RollResult} fields.roll
   * @param {number} fields.total
   * @param {number | null} fields.targetNumber
   * @param {ComparatorName} fields.comparator
   * @param {boolean | null} fields.success
   * @param {number | null} fields.margin
   * @param {readonly string[]} fields.applied
   * @param {readonly string[]} fields.suppressed
   * @param {readonly string[]} fields.tags
   */
  constructor({ name, expression, roll, total, targetNumber, comparator, success, margin, applied, suppressed, tags }) {
    this.name = name;
    this.expression = expression;
    this.roll = roll;
    this.total = total;
    this.targetNumber = targetNumber;
    this.comparator = comparator;
    this.success = success;
    this.margin = margin;
    this.applied = Object.freeze([...applied]);
    this.suppressed = Object.freeze([...suppressed]);
    this.tags = Object.freeze([...tags]);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/engine.md. */
  toJSON() {
    return {
      name: this.name,
      expression: this.expression,
      roll: this.roll.toJSON(),
      total: this.total,
      target_number: this.targetNumber,
      comparator: this.comparator,
      success: this.success,
      margin: this.margin,
      applied: [...this.applied],
      suppressed: [...this.suppressed],
      tags: [...this.tags],
    };
  }
}
