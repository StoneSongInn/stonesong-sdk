// @ts-check
/**
 * Validation and evaluation helpers shared by the engine modules.
 * @module stonesong-sdk/engine/common
 */
import { Expression } from "../dice/expression.js";
import { ErrorCode, SpecError } from "../errors.js";
import { RandomSource } from "../rng/source.js";

const NAME = /^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$/;

/**
 * Whether value is a valid name (the expression IDENTIFIER rule).
 * @param {unknown} value
 * @returns {value is string}
 */
export function isName(value) {
  return typeof value === "string" && NAME.test(value);
}

/**
 * Whether value is an integer within [-(2^53 - 1), 2^53 - 1]. Booleans and
 * other non-numbers are not.
 * @param {unknown} value
 * @returns {value is number}
 */
export function isSafeInt(value) {
  return Number.isSafeInteger(value);
}

/**
 * Whether value is a plain object (not null, not an array): a JSON object.
 * @param {unknown} value
 * @returns {value is Record<string, any>}
 */
export function isObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value) && !(value instanceof Map);
}

/**
 * Whether object has own property key.
 * @param {object} object
 * @param {string} key
 */
export function has(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key);
}

/**
 * Whether object has an own key outside allowed.
 * @param {object} object
 * @param {ReadonlySet<string>} allowed
 */
export function hasUnknownKeys(object, allowed) {
  return Object.keys(object).some((key) => !allowed.has(key));
}

/**
 * Compare strings by UTF-16 code unit, for sorting names.
 * @param {string} a
 * @param {string} b
 */
export function byCode(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

/**
 * Turn -0 into 0.
 * @param {number} value
 */
export function noNegativeZero(value) {
  return value === 0 ? 0 : value;
}

/**
 * Return a list of tags as an array, or null if tags is not an array or Set.
 * @param {unknown} tags
 * @returns {unknown[] | null}
 */
export function tagList(tags) {
  return Array.isArray(tags) || tags instanceof Set ? [...tags] : null;
}

/**
 * Parse expression text, attaching subject to parse errors.
 * @param {unknown} text
 * @param {string | null} subject
 * @param {SpecError} invalid Thrown if text is not a string.
 * @returns {Expression}
 */
export function parse(text, subject, invalid) {
  if (typeof text !== "string") {
    throw invalid;
  }
  try {
    return Expression.parse(text);
  } catch (error) {
    throw error instanceof SpecError ? error.withSubject(subject) : error;
  }
}

/**
 * Throw `dice_not_allowed` at the first dice term, if any.
 * @param {Expression} expression
 * @param {string} subject
 */
export function requireNoDice(expression, subject) {
  const dice = expression.diceNodes();
  if (dice.length > 0) {
    throw new SpecError(ErrorCode.DICE_NOT_ALLOWED, dice[0].position, undefined, subject);
  }
}

/** A random source for expressions already known to contain no dice. */
class NoDice extends RandomSource {
  /** @returns {number} */
  nextUint32() {
    throw new Error("dice-free expression rolled a die");
  }
}

const NO_DICE = new NoDice();

/**
 * Evaluate a dice-free expression, attaching subject to errors.
 * @param {Expression} expression
 * @param {Map<string, number> | Record<string, number>} variables
 * @param {string} subject
 * @returns {number}
 */
export function evaluateDiceFree(expression, variables, subject) {
  try {
    return expression.evaluate(NO_DICE, variables).total;
  } catch (error) {
    throw error instanceof SpecError ? error.withSubject(subject) : error;
  }
}
