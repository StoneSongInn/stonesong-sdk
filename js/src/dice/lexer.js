// @ts-check
/**
 * Tokenizer for expressions. See "Lexing words" in spec/expressions.md.
 * @module stonesong-sdk/dice/lexer
 */
import { ErrorCode, SpecError } from "../errors.js";
import { Selector, SelectorMode } from "./result.js";

export const MAX_DICE_COUNT = 1000;
export const MAX_DICE_SIDES = 1000000;

const WORD = /[A-Za-z0-9_.%]/;
const WHITESPACE = " \t\r\n";
const PUNCTUATION = /** @type {Readonly<Record<string, string>>} */ ({
  "+": "operator",
  "-": "operator",
  "*": "operator",
  "/": "operator",
  "(": "lparen",
  ")": "rparen",
  ",": "comma",
});
const INTEGER = /^[0-9]+$/;
const DICE = /^([0-9]*)d([0-9]+|%)(?:(kh|kl|dh|dl|k)([0-9]*))?$/i;
const IDENTIFIER = /^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$/;
/** @type {Readonly<Record<string, string>>} */
const SELECTOR_MODES = {
  k: SelectorMode.KEEP_HIGHEST,
  kh: SelectorMode.KEEP_HIGHEST,
  kl: SelectorMode.KEEP_LOWEST,
  dh: SelectorMode.DROP_HIGHEST,
  dl: SelectorMode.DROP_LOWEST,
};

/**
 * @typedef {object} Token
 * @property {string} kind integer, dice, identifier, operator, lparen, rparen, comma, or end
 * @property {string} text
 * @property {number} position
 * @property {number} [value] For integers.
 * @property {{count: number, sides: number, selector: Selector | null}} [dice] For dice.
 */

/**
 * Parse a decimal string, returning null if it exceeds limit. Digit strings
 * longer than 16 characters exceed every limit used here.
 *
 * @param {string} digits
 * @param {number} limit
 */
function bounded(digits, limit) {
  const trimmed = digits.replace(/^0+(?=.)/, "");
  if (trimmed.length > 16) {
    return null;
  }
  const value = Number(trimmed);
  return value <= limit ? value : null;
}

/**
 * Split text (already checked to be ASCII) into tokens ending with "end".
 * @param {string} text
 * @returns {Token[]}
 */
export function tokenize(text) {
  /** @type {Token[]} */
  const tokens = [];
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if (WHITESPACE.includes(ch)) {
      i += 1;
    } else if (Object.hasOwn(PUNCTUATION, ch)) {
      tokens.push({ kind: PUNCTUATION[ch], text: ch, position: i });
      i += 1;
    } else if (WORD.test(ch)) {
      const start = i;
      while (i < text.length && WORD.test(text[i])) {
        i += 1;
      }
      tokens.push(classify(text.slice(start, i), start));
    } else {
      throw new SpecError(ErrorCode.UNEXPECTED_CHARACTER, i);
    }
  }
  tokens.push({ kind: "end", text: "", position: text.length });
  return tokens;
}

/**
 * @param {string} word
 * @param {number} position
 * @returns {Token}
 */
function classify(word, position) {
  if (INTEGER.test(word)) {
    const value = bounded(word, Number.MAX_SAFE_INTEGER);
    if (value === null) {
      throw new SpecError(ErrorCode.NUMBER_OUT_OF_RANGE, position);
    }
    return { kind: "integer", text: word, position, value };
  }
  const match = DICE.exec(word);
  if (match) {
    return { kind: "dice", text: word, position, dice: diceSpec(match, position) };
  }
  if (IDENTIFIER.test(word)) {
    return { kind: "identifier", text: word, position };
  }
  throw new SpecError(ErrorCode.INVALID_TOKEN, position);
}

/**
 * @param {RegExpExecArray} match
 * @param {number} position
 */
function diceSpec(match, position) {
  const [, countText, sidesText, modeText, selectorCountText] = match;
  const count = countText ? bounded(countText, MAX_DICE_COUNT) : 1;
  if (count === null || count < 1) {
    throw new SpecError(ErrorCode.DICE_COUNT_OUT_OF_RANGE, position);
  }
  const sides = sidesText === "%" ? 100 : bounded(sidesText, MAX_DICE_SIDES);
  if (sides === null || sides < 1) {
    throw new SpecError(ErrorCode.DICE_SIDES_OUT_OF_RANGE, position);
  }
  let selector = null;
  if (modeText) {
    const mode = SELECTOR_MODES[modeText.toLowerCase()];
    const keeping = mode === SelectorMode.KEEP_HIGHEST || mode === SelectorMode.KEEP_LOWEST;
    const upper = keeping ? count : count - 1;
    const n = selectorCountText ? bounded(selectorCountText, upper) : 1;
    if (n === null || n < 1 || n > upper) {
      throw new SpecError(ErrorCode.SELECTOR_COUNT_OUT_OF_RANGE, position);
    }
    selector = new Selector(mode, n);
  }
  return { count, sides, selector };
}
