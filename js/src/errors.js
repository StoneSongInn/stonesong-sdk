// @ts-check
/**
 * Errors defined by the tabletopsdk specification.
 *
 * Every failure the specification describes is thrown as a {@link SpecError}
 * carrying a stable code from {@link ErrorCode} and, where the specification
 * defines one, a zero-based character `position` in the input expression.
 *
 * @module tabletopsdk/errors
 */

/** Error codes from spec/rng.md and spec/expressions.md. */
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
});

/** An error defined by the specification. */
export class SpecError extends Error {
  /**
   * @param {string} code A value of {@link ErrorCode}.
   * @param {number | null} [position] Zero-based character offset, or null.
   * @param {string} [message] Optional human-readable message.
   */
  constructor(code, position = null, message) {
    const where = position === null ? "" : ` at position ${position}`;
    super(message ?? `${code.replaceAll("_", " ")}${where}`);
    this.name = "SpecError";
    /** The specification's error code. */
    this.code = code;
    /** Zero-based character offset in the expression, or null. */
    this.position = position;
  }
}
