// @ts-check
/**
 * Expression tree nodes. Each node renders and evaluates itself.
 * @module stonesong-sdk/dice/nodes
 */
import { ErrorCode, SpecError } from "../errors.js";
import { DiceRoll, DieRoll } from "./result.js";

/**
 * @typedef {object} EvaluationContext
 * @property {import("../rng/source.js").RandomSource} rng
 * @property {Map<string, number>} variables
 * @property {DiceRoll[]} dice
 */

/**
 * Return value, or throw `overflow` if it is not a safe integer. Also turns
 * -0 into 0, so results serialize and compare like the other languages.
 *
 * @param {number} value
 * @param {number} position
 */
function checked(value, position) {
  if (!Number.isSafeInteger(value)) {
    throw new SpecError(ErrorCode.OVERFLOW, position);
  }
  return value === 0 ? 0 : value;
}

/** A node of a parsed expression. @abstract */
export class Node {
  /** @param {number} position Zero-based offset in the expression. */
  constructor(position) {
    this.position = position;
  }

  /**
   * Compute this node's value, rolling dice from `context.rng`.
   * @param {EvaluationContext} context
   * @returns {number}
   */
  evaluate(context) {
    throw new Error("abstract");
  }

  /** This node's canonical text form. @returns {string} */
  canonical() {
    throw new Error("abstract");
  }

  /**
   * Add the names of the variables this node refers to.
   * @param {Set<string>} names
   */
  collectVariables(names) {}

  /**
   * This node's operands, in evaluation order.
   * @returns {readonly Node[]}
   */
  children() {
    return [];
  }
}

/** An integer literal. */
export class NumberNode extends Node {
  /**
   * @param {number} value
   * @param {number} position
   */
  constructor(value, position) {
    super(position);
    this.value = value;
    Object.freeze(this);
  }

  evaluate() {
    return this.value;
  }

  canonical() {
    return String(this.value);
  }
}

/** A reference to a caller-supplied variable. */
export class VariableNode extends Node {
  /**
   * @param {string} name
   * @param {number} position
   */
  constructor(name, position) {
    super(position);
    this.name = name;
    Object.freeze(this);
  }

  /** @param {EvaluationContext} context */
  evaluate(context) {
    const value = context.variables.get(this.name);
    if (value === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_VARIABLE, this.position);
    }
    return value;
  }

  canonical() {
    return this.name;
  }

  /** @param {Set<string>} names */
  collectVariables(names) {
    names.add(this.name);
  }
}

/** A dice term such as `4d6kh3`. */
export class DiceNode extends Node {
  /**
   * @param {number} count
   * @param {number} sides
   * @param {import("./result.js").Selector | null} selector
   * @param {number} position
   */
  constructor(count, sides, selector, position) {
    super(position);
    this.count = count;
    this.sides = sides;
    this.selector = selector;
    Object.freeze(this);
  }

  /** @param {EvaluationContext} context */
  evaluate(context) {
    const values = [];
    for (let i = 0; i < this.count; i++) {
      values.push(context.rng.intBetween(1, this.sides));
    }
    const kept = this.selector ? this.selector.kept(values) : values.map(() => true);
    const subtotal = values.reduce((sum, value, i) => (kept[i] ? sum + value : sum), 0);
    context.dice.push(
      new DiceRoll({
        notation: this.canonical(),
        position: this.position,
        count: this.count,
        sides: this.sides,
        selector: this.selector,
        rolls: values.map((value, i) => new DieRoll(value, kept[i])),
        subtotal,
      }),
    );
    return checked(subtotal, this.position);
  }

  canonical() {
    return `${this.count}d${this.sides}${this.selector ? this.selector.notation : ""}`;
  }
}

/** A sign applied to an operand: `-x` or `+x`. */
export class UnaryNode extends Node {
  /**
   * @param {string} operator
   * @param {Node} operand
   * @param {number} position
   */
  constructor(operator, operand, position) {
    super(position);
    this.operator = operator;
    this.operand = operand;
    Object.freeze(this);
  }

  /** @param {EvaluationContext} context */
  evaluate(context) {
    const value = this.operand.evaluate(context);
    return checked(this.operator === "-" ? 0 - value : value, this.position);
  }

  canonical() {
    return `(${this.operator}${this.operand.canonical()})`;
  }

  /** @param {Set<string>} names */
  collectVariables(names) {
    this.operand.collectVariables(names);
  }

  /** @returns {readonly Node[]} */
  children() {
    return [this.operand];
  }
}

/**
 * Integer division rounding toward negative infinity, exact for safe integers.
 * `Math.floor(a / b)` can round wrongly for large values.
 *
 * @param {number} a
 * @param {number} b
 */
export function floorDiv(a, b) {
  const r = a % b;
  let q = (a - r) / b;
  if (r !== 0 && r < 0 !== b < 0) {
    q -= 1;
  }
  return q;
}

/** An arithmetic operation: `+`, `-`, `*`, or `/`. */
export class BinaryNode extends Node {
  /**
   * @param {string} operator
   * @param {Node} left
   * @param {Node} right
   * @param {number} position
   */
  constructor(operator, left, right, position) {
    super(position);
    this.operator = operator;
    this.left = left;
    this.right = right;
    Object.freeze(this);
  }

  /** @param {EvaluationContext} context */
  evaluate(context) {
    const a = this.left.evaluate(context);
    const b = this.right.evaluate(context);
    switch (this.operator) {
      case "+":
        return checked(a + b, this.position);
      case "-":
        return checked(a - b, this.position);
      case "*":
        return checked(a * b, this.position);
      default:
        if (b === 0) {
          throw new SpecError(ErrorCode.DIVISION_BY_ZERO, this.position);
        }
        return checked(floorDiv(a, b), this.position);
    }
  }

  canonical() {
    return `(${this.left.canonical()} ${this.operator} ${this.right.canonical()})`;
  }

  /** @param {Set<string>} names */
  collectVariables(names) {
    this.left.collectVariables(names);
    this.right.collectVariables(names);
  }

  /** @returns {readonly Node[]} */
  children() {
    return [this.left, this.right];
  }
}

/**
 * Built-in functions: name -> [minimum arguments, maximum or Infinity, implementation].
 * @type {ReadonlyMap<string, [number, number, (args: number[]) => number]>}
 */
export const FUNCTIONS = new Map([
  ["min", [1, Infinity, (args) => Math.min(...args)]],
  ["max", [1, Infinity, (args) => Math.max(...args)]],
  ["abs", [1, 1, (args) => Math.abs(args[0])]],
  ["clamp", [3, 3, ([x, lo, hi]) => Math.max(lo, Math.min(x, hi))]],
]);

/** A call to a built-in function. */
export class CallNode extends Node {
  /**
   * @param {string} name
   * @param {Node[]} args
   * @param {number} position
   */
  constructor(name, args, position) {
    super(position);
    this.name = name;
    this.arguments = Object.freeze([...args]);
    Object.freeze(this);
  }

  /** @param {EvaluationContext} context */
  evaluate(context) {
    const values = this.arguments.map((argument) => argument.evaluate(context));
    const entry = /** @type {[number, number, (args: number[]) => number]} */ (FUNCTIONS.get(this.name));
    return checked(entry[2](values), this.position);
  }

  canonical() {
    return `${this.name}(${this.arguments.map((argument) => argument.canonical()).join(", ")})`;
  }

  /** @param {Set<string>} names */
  collectVariables(names) {
    for (const argument of this.arguments) {
      argument.collectVariables(names);
    }
  }

  /** @returns {readonly Node[]} */
  children() {
    return this.arguments;
  }
}
