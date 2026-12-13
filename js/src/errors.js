// @ts-check
/**
 * Errors defined by the stonesong-sdk specification.
 *
 * Every failure the specification describes is thrown as a {@link SpecError}
 * carrying a stable code from {@link ErrorCode} and, where the specification
 * defines one, a zero-based character `position` in the input expression.
 * Engine, unit, and ruleset errors also carry a `subject`: the stat, check,
 * modifier, resource, or ruleset involved.
 *
 * @module stonesong-sdk/errors
 */

/** Error codes from spec/rng.md, spec/expressions.md, spec/engine.md, spec/units.md, and spec/rulesets.md. */
export const ErrorCode = Object.freeze({
  // Random number generation
  INVALID_SEED: "invalid_seed",
  INVALID_RANGE: "invalid_range",

  // Expression parsing
  UNEXPECTED_CHARACTER: "unexpected_character",
  EXPRESSION_TOO_LONG: "expression_too_long",
  EMPTY_EXPRESSION: "empty_expression",
  INVALID_TOKEN: "invalid_token",
  NUMBER_OUT_OF_RANGE: "number_out_of_range",
  DICE_COUNT_OUT_OF_RANGE: "dice_count_out_of_range",
  DICE_SIDES_OUT_OF_RANGE: "dice_sides_out_of_range",
  SELECTOR_COUNT_OUT_OF_RANGE: "selector_count_out_of_range",
  UNKNOWN_FUNCTION: "unknown_function",
  WRONG_ARGUMENT_COUNT: "wrong_argument_count",
  RESERVED_NAME: "reserved_name",
  UNEXPECTED_TOKEN: "unexpected_token",
  UNEXPECTED_END: "unexpected_end",

  // Expression evaluation
  UNKNOWN_VARIABLE: "unknown_variable",
  INVALID_VARIABLE: "invalid_variable",
  DIVISION_BY_ZERO: "division_by_zero",
  OVERFLOW: "overflow",

  // Engine
  INVALID_DEFINITION: "invalid_definition",
  INVALID_MODIFIER: "invalid_modifier",
  INVALID_AMOUNT: "invalid_amount",
  DICE_NOT_ALLOWED: "dice_not_allowed",
  CIRCULAR_DEPENDENCY: "circular_dependency",

  // Units
  UNKNOWN_RESOURCE: "unknown_resource",
  UNKNOWN_CHECK: "unknown_check",
  UNKNOWN_ACTION: "unknown_action",
  UNKNOWN_CONDITION: "unknown_condition",

  // Rulesets
  UNKNOWN_RULESET: "unknown_ruleset",
  UNKNOWN_UNIT: "unknown_unit",
});

/** @typedef {typeof ErrorCode[keyof typeof ErrorCode]} ErrorCodeName One of the {@link ErrorCode} values. */

/** An error defined by the specification. */
export class SpecError extends Error {
  /**
   * @param {ErrorCodeName} code A value of {@link ErrorCode}.
   * @param {number | null} [position] Zero-based character offset, or null.
   * @param {string} [message] Optional human-readable message.
   * @param {string | null} [subject] The stat, check, or modifier involved, or null.
   */
  constructor(code, position = null, message = undefined, subject = null) {
    const within = subject === null ? "" : ` in ${subject}`;
    const where = position === null ? "" : ` at position ${position}`;
    super(message ?? `${code.replaceAll("_", " ")}${within}${where}`);
    this.name = "SpecError";
    /** The specification's error code. */
    this.code = code;
    /** Zero-based character offset in the expression, or null. */
    this.position = position;
    /** The stat, check, or modifier involved (engine errors), or null. */
    this.subject = subject;
  }

  /**
   * Return this error with `subject` set, unless it already has one.
   * @param {string | null} subject
   * @returns {SpecError}
   */
  withSubject(subject) {
    if (this.subject !== null || subject === null) {
      return this;
    }
    return new SpecError(this.code, this.position, undefined, subject);
  }
}
