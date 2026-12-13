// @ts-check
/**
 * Text formatting shared by the renderers.
 *
 * @module stonesong-sdk/html/format
 */
import { Expression } from "../dice/expression.js";
import { BinaryNode, DiceNode, UnaryNode } from "../dice/nodes.js";

/**
 * A number with its sign: `+3`, `-1`, `+0`.
 * @param {number} n
 * @returns {string}
 */
export function signed(n) {
  return n < 0 ? `-${-n}` : `+${n}`;
}

/**
 * A name as words with an initial capital: `goblin_warrior` → `Goblin warrior`,
 * `size.small` → `Size small`.
 * @param {string} name
 * @returns {string}
 */
export function humanize(name) {
  const words = name.replace(/[._]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * @typedef {object} RollSummary
 * @property {string} text Dice terms with variables folded into one number, e.g. `1d20 + 4`.
 * @property {number} constant The folded dice-free part.
 * @property {number | null} average Average total rounded down, or `null` when a
 *   dice term has a selector or is not a plain added or subtracted term.
 */

/**
 * Summarizes an expression for display: the added and subtracted terms of the
 * top level are split into dice terms (kept as written) and dice-free terms
 * (evaluated with `variables` and summed).
 * @param {Expression | string} expression
 * @param {ReadonlyMap<string, number> | Readonly<Record<string, number>>} [variables]
 * @returns {RollSummary}
 */
export function summarizeRoll(expression, variables = {}) {
  const parsed = typeof expression === "string" ? Expression.parse(expression) : expression;
  /** @type {{sign: number, node: import("../dice/nodes.js").Node}[]} */
  const terms = [];
  collect(parsed.root, 1, terms);
  let constant = 0;
  /** @type {string[]} */
  const dice = [];
  let average = 0;
  let plain = true;
  for (const { sign, node } of terms) {
    if (containsDice(node)) {
      const text = node instanceof DiceNode ? node.canonical() : Expression.parse(node.canonical()).canonical();
      dice.push(dice.length === 0 ? (sign < 0 ? `-${text}` : text) : `${sign < 0 ? "-" : "+"} ${text}`);
      if (node instanceof DiceNode && node.selector === null) average += (sign * node.count * (node.sides + 1)) / 2;
      else plain = false;
    } else {
      constant += sign * Expression.parse(node.canonical()).evaluate(undefined, variables).total;
    }
  }
  let text = dice.join(" ");
  if (dice.length === 0) text = String(constant);
  else if (constant !== 0) text += ` ${constant < 0 ? "-" : "+"} ${Math.abs(constant)}`;
  return { text, constant, average: plain ? Math.floor(average + constant) : null };
}

/**
 * @param {import("../dice/nodes.js").Node} node
 * @param {number} sign
 * @param {{sign: number, node: import("../dice/nodes.js").Node}[]} out
 */
function collect(node, sign, out) {
  if (node instanceof BinaryNode && (node.operator === "+" || node.operator === "-")) {
    collect(node.left, sign, out);
    collect(node.right, node.operator === "-" ? -sign : sign, out);
  } else if (node instanceof UnaryNode) {
    collect(node.operand, node.operator === "-" ? -sign : sign, out);
  } else {
    out.push({ sign, node });
  }
}

/**
 * @param {import("../dice/nodes.js").Node} node
 * @returns {boolean}
 */
function containsDice(node) {
  return node instanceof DiceNode || node.children().some(containsDice);
}
