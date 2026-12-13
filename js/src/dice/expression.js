// @ts-check
/**
 * The public {@link Expression} type and the {@link roll} shortcut.
 * @module tabletopsdk/dice/expression
 */
import { ErrorCode, SpecError } from "../errors.js";
import { RandomSource, SystemRandom } from "../rng/source.js";
import { DiceNode } from "./nodes.js";
import { parse } from "./parser.js";
import { RollResult } from "./result.js";

/** @typedef {Record<string, number> | Map<string, number>} Variables */

/**
 * A parsed dice expression or formula. See spec/expressions.md.
 *
 * @example
 * const attack = Expression.parse("1d20 + bonus");
 * attack.evaluate(new Xoshiro128StarStar(42), { bonus: 5 }).total; // 20
 */
export class Expression {
  #text;
  #root;

  /**
   * Use {@link Expression.parse} to create an expression.
   * @param {string} text
   * @param {import("./nodes.js").Node} root
   */
  constructor(text, root) {
    this.#text = text;
    this.#root = root;
  }

  /**
   * Parse text.
   * @param {string} text
   * @returns {Expression}
   * @throws {SpecError} A parse error from spec/expressions.md.
   */
  static parse(text) {
    if (typeof text !== "string") {
      throw new TypeError("expression must be a string");
    }
    return new Expression(text, parse(text));
  }

  /** The expression exactly as given. */
  get text() {
    return this.#text;
  }

  /** The root node of the expression tree. */
  get root() {
    return this.#root;
  }

  /** The canonical form, for example `((-2d6) + (3 * 4))`. */
  canonical() {
    return this.#root.canonical();
  }

  /**
   * The names of the variables the expression uses, sorted.
   * @returns {string[]}
   */
  variables() {
    /** @type {Set<string>} */
    const names = new Set();
    this.#root.collectVariables(names);
    return [...names].sort();
  }

  /**
   * The expression's dice terms, depth-first in evaluation order.
   * @returns {DiceNode[]}
   */
  diceNodes() {
    /** @type {DiceNode[]} */
    const found = [];
    /** @param {import("./nodes.js").Node} node */
    const walk = (node) => {
      if (node instanceof DiceNode) {
        found.push(node);
      }
      for (const child of node.children()) {
        walk(child);
      }
    };
    walk(this.#root);
    return found;
  }

  /**
   * Roll the dice and compute the total.
   *
   * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
   * @param {Variables} [variables] Values for the expression's variables.
   * @returns {RollResult}
   * @throws {SpecError} An evaluation error from spec/expressions.md, or
   *   `invalid_variable` if a value is not a safe integer.
   */
  evaluate(rng, variables) {
    const entries = variables instanceof Map ? [...variables] : Object.entries(variables ?? {});
    /** @type {Map<string, number>} */
    const values = new Map();
    for (const [name, value] of entries) {
      if (!Number.isSafeInteger(value)) {
        throw new SpecError(ErrorCode.INVALID_VARIABLE);
      }
      values.set(name, value === 0 ? 0 : value);
    }
    const context = { rng: rng ?? new SystemRandom(), variables: values, dice: [] };
    const total = this.#root.evaluate(context);
    return new RollResult(this.#text, total, context.dice);
  }

  toString() {
    return this.#text;
  }
}

/**
 * Parse and evaluate text in one step.
 *
 * @param {string} text
 * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
 * @param {Variables} [variables]
 * @returns {RollResult}
 */
export function roll(text, rng, variables) {
  return Expression.parse(text).evaluate(rng, variables);
}
