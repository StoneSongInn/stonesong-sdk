// @ts-check
/**
 * Recursive-descent parser for spec/grammar/expression.ebnf.
 * @module stonesong-sdk/dice/parser
 */
import { ErrorCode, SpecError } from "../errors.js";
import { tokenize } from "./lexer.js";
import { BinaryNode, CallNode, DiceNode, FUNCTIONS, Node, NumberNode, UnaryNode, VariableNode } from "./nodes.js";

export const MAX_LENGTH = 1000;

/**
 * Parse text into an expression tree, applying the checks in spec order.
 * @param {string} text
 * @returns {Node}
 */
export function parse(text) {
  for (let i = 0; i < text.length; i++) {
    if (text.charCodeAt(i) > 0x7f) {
      // Every earlier UTF-16 unit is ASCII, so this is the character offset.
      throw new SpecError(ErrorCode.UNEXPECTED_CHARACTER, i);
    }
  }
  if (text.length > MAX_LENGTH) {
    throw new SpecError(ErrorCode.EXPRESSION_TOO_LONG, MAX_LENGTH);
  }
  const tokens = tokenize(text);
  if (tokens[0].kind === "end") {
    throw new SpecError(ErrorCode.EMPTY_EXPRESSION, 0);
  }
  return new Parser(tokens).parse();
}

class Parser {
  /** @param {import("./lexer.js").Token[]} tokens */
  constructor(tokens) {
    this.tokens = tokens;
    this.index = 0;
  }

  get peek() {
    return this.tokens[this.index];
  }

  next() {
    return this.tokens[this.index++];
  }

  /** @param {string} symbols */
  isOperator(symbols) {
    return this.peek.kind === "operator" && symbols.includes(this.peek.text);
  }

  error() {
    const token = this.peek;
    return token.kind === "end"
      ? new SpecError(ErrorCode.UNEXPECTED_END, token.position)
      : new SpecError(ErrorCode.UNEXPECTED_TOKEN, token.position);
  }

  /** @param {string} kind */
  expect(kind) {
    if (this.peek.kind !== kind) {
      throw this.error();
    }
    this.next();
  }

  parse() {
    const node = this.sum();
    if (this.peek.kind !== "end") {
      throw this.error();
    }
    return node;
  }

  /** @returns {Node} */
  sum() {
    let node = this.product();
    while (this.isOperator("+-")) {
      const op = this.next();
      node = new BinaryNode(op.text, node, this.product(), op.position);
    }
    return node;
  }

  /** @returns {Node} */
  product() {
    let node = this.unary();
    while (this.isOperator("*/")) {
      const op = this.next();
      node = new BinaryNode(op.text, node, this.unary(), op.position);
    }
    return node;
  }

  /** @returns {Node} */
  unary() {
    if (this.isOperator("+-")) {
      const op = this.next();
      return new UnaryNode(op.text, this.unary(), op.position);
    }
    return this.primary();
  }

  /** @returns {Node} */
  primary() {
    const token = this.peek;
    switch (token.kind) {
      case "integer":
        this.next();
        return new NumberNode(/** @type {number} */ (token.value), token.position);
      case "dice": {
        this.next();
        const { count, sides, selector } = /** @type {NonNullable<typeof token.dice>} */ (token.dice);
        return new DiceNode(count, sides, selector, token.position);
      }
      case "identifier":
        this.next();
        if (this.peek.kind === "lparen") {
          return this.call(token);
        }
        if (FUNCTIONS.has(token.text)) {
          throw new SpecError(ErrorCode.RESERVED_NAME, token.position);
        }
        return new VariableNode(token.text, token.position);
      case "lparen": {
        this.next();
        const node = this.sum();
        this.expect("rparen");
        return node;
      }
      default:
        throw this.error();
    }
  }

  /** @param {import("./lexer.js").Token} name */
  call(name) {
    const entry = FUNCTIONS.get(name.text);
    if (!entry) {
      throw new SpecError(ErrorCode.UNKNOWN_FUNCTION, name.position);
    }
    this.next(); // "("
    const args = [this.sum()];
    while (this.peek.kind === "comma") {
      this.next();
      args.push(this.sum());
    }
    this.expect("rparen");
    const [low, high] = entry;
    if (args.length < low || args.length > high) {
      throw new SpecError(ErrorCode.WRONG_ARGUMENT_COUNT, name.position);
    }
    return new CallNode(name.text, args, name.position);
  }
}
