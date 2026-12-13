// @ts-check
/**
 * The public {@link Expression} type and the {@link roll} shortcut.
 * @module stonesong-sdk/dice/expression
 */
import { ErrorCode, SpecError } from "../errors.js";
import { RandomSource, SystemRandom } from "../rng/source.js";
import { BinaryNode, CallNode, DiceNode, UnaryNode } from "./nodes.js";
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
   * Multiply every dice term's count by factor; see "Dice transforms" in
   * spec/expressions.md. Selectors are unchanged.
   *
   * @example
   * Expression.parse("1d6 + 2").scaleDice(2).text; // "(2d6 + 2)"
   *
   * @param {number} factor An integer >= 1.
   * @returns {Expression} A new expression whose text is the canonical form.
   * @throws {SpecError} `invalid_range` (no position) for a bad factor, or a
   *   parse error (such as `dice_count_out_of_range`) in the result.
   */
  scaleDice(factor) {
    if (!Number.isSafeInteger(factor) || factor < 1) {
      throw new SpecError(ErrorCode.INVALID_RANGE);
    }
    return this.#transform((node) => diceText(node, String(BigInt(node.count) * BigInt(factor))));
  }

  /**
   * Replace the dice term at index (evaluation order) with term; see "Dice
   * transforms" in spec/expressions.md.
   *
   * @example
   * Expression.parse("1d20 + 5").replaceDice(0, "2d20kh1").text; // "(2d20kh1 + 5)"
   *
   * @param {number} index Zero-based index into {@link Expression#diceNodes}.
   * @param {string} term A single dice term in dice notation.
   * @returns {Expression} A new expression whose text is the canonical form.
   * @throws {SpecError} `invalid_range` (no position) if there is no dice
   *   term at index or term is not exactly one dice term.
   */
  replaceDice(index, term) {
    const dice = this.diceNodes();
    if (!Number.isSafeInteger(index) || index < 0 || index >= dice.length) {
      throw new SpecError(ErrorCode.INVALID_RANGE);
    }
    let replacement = null;
    if (typeof term === "string") {
      try {
        replacement = parse(term);
      } catch (error) {
        if (!(error instanceof SpecError)) {
          throw error;
        }
      }
    }
    if (!(replacement instanceof DiceNode)) {
      throw new SpecError(ErrorCode.INVALID_RANGE);
    }
    const target = dice[index];
    const text = replacement.canonical();
    return this.#transform((node) => (node === target ? text : node.canonical()));
  }

  /**
   * Parse the canonical form with each dice term's text given by diceText.
   * @param {(node: DiceNode) => string} diceText
   * @returns {Expression}
   */
  #transform(diceText) {
    return Expression.parse(render(this.#root, diceText));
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
 * A dice term's notation with count replaced.
 * @param {DiceNode} node
 * @param {string} count
 */
function diceText(node, count) {
  return `${count}d${node.sides}${node.selector ? node.selector.notation : ""}`;
}

/**
 * The canonical form of node, with each dice term's text given by diceText.
 * @param {import("./nodes.js").Node} node
 * @param {(node: DiceNode) => string} diceText
 * @returns {string}
 */
function render(node, diceText) {
  if (node instanceof DiceNode) {
    return diceText(node);
  }
  if (node instanceof UnaryNode) {
    return `(${node.operator}${render(node.operand, diceText)})`;
  }
  if (node instanceof BinaryNode) {
    return `(${render(node.left, diceText)} ${node.operator} ${render(node.right, diceText)})`;
  }
  if (node instanceof CallNode) {
    return `${node.name}(${node.arguments.map((argument) => render(argument, diceText)).join(", ")})`;
  }
  return node.canonical();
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
