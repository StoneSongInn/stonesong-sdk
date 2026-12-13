// @ts-check
/**
 * Roll results. Serialized form: spec/schemas/roll-result.schema.json.
 * @module stonesong-sdk/dice/result
 */

/** Which dice a {@link Selector} keeps or drops. */
export const SelectorMode = Object.freeze({
  KEEP_HIGHEST: "keep_highest",
  KEEP_LOWEST: "keep_lowest",
  DROP_HIGHEST: "drop_highest",
  DROP_LOWEST: "drop_lowest",
});

/** @typedef {typeof SelectorMode[keyof typeof SelectorMode]} SelectorModeName One of the {@link SelectorMode} values. */

/** @type {Readonly<Record<string, string>>} */
const SHORT = Object.freeze({ keep_highest: "kh", keep_lowest: "kl", drop_highest: "dh", drop_lowest: "dl" });

/** Keeps or drops some dice of a term, such as `kh3` in `4d6kh3`. */
export class Selector {
  /**
   * @param {SelectorModeName} mode A value of {@link SelectorMode}.
   * @param {number} count
   */
  constructor(mode, count) {
    this.mode = mode;
    this.count = count;
    Object.freeze(this);
  }

  /** The canonical notation suffix, for example `kh3`. */
  get notation() {
    return `${SHORT[this.mode]}${this.count}`;
  }

  /**
   * For each rolled value, whether it is kept. Ties go to the die rolled
   * earlier, as spec/expressions.md requires.
   *
   * @param {number[]} values
   * @returns {boolean[]}
   */
  kept(values) {
    let mode = this.mode;
    let n = this.count;
    if (mode === SelectorMode.DROP_HIGHEST) {
      mode = SelectorMode.KEEP_LOWEST;
      n = values.length - n;
    } else if (mode === SelectorMode.DROP_LOWEST) {
      mode = SelectorMode.KEEP_HIGHEST;
      n = values.length - n;
    }
    const sign = mode === SelectorMode.KEEP_HIGHEST ? -1 : 1;
    const ranked = values.map((_, i) => i).sort((a, b) => sign * (values[a] - values[b]) || a - b);
    const keep = new Set(ranked.slice(0, n));
    return values.map((_, i) => keep.has(i));
  }

  toJSON() {
    return { mode: this.mode, count: this.count };
  }
}

/** One rolled die. */
export class DieRoll {
  /**
   * @param {number} value
   * @param {boolean} kept
   */
  constructor(value, kept) {
    this.value = value;
    this.kept = kept;
    Object.freeze(this);
  }

  toJSON() {
    return { value: this.value, kept: this.kept };
  }
}

/** The outcome of one dice term, such as `4d6kh3`. */
export class DiceRoll {
  /**
   * @param {{notation: string, position: number, count: number, sides: number,
   *   selector: Selector | null, rolls: DieRoll[], subtotal: number}} fields
   */
  constructor({ notation, position, count, sides, selector, rolls, subtotal }) {
    this.notation = notation;
    this.position = position;
    this.count = count;
    this.sides = sides;
    this.selector = selector;
    this.rolls = Object.freeze([...rolls]);
    this.subtotal = subtotal;
    Object.freeze(this);
  }

  toJSON() {
    return {
      notation: this.notation,
      position: this.position,
      count: this.count,
      sides: this.sides,
      selector: this.selector ? this.selector.toJSON() : null,
      rolls: this.rolls.map((roll) => roll.toJSON()),
      subtotal: this.subtotal,
    };
  }
}

/** The result of evaluating an expression. */
export class RollResult {
  /**
   * @param {string} expression
   * @param {number} total
   * @param {DiceRoll[]} dice
   */
  constructor(expression, total, dice) {
    this.expression = expression;
    this.total = total;
    this.dice = Object.freeze([...dice]);
    Object.freeze(this);
  }

  /** The serialized form defined by the RollResult schema. */
  toJSON() {
    return { expression: this.expression, total: this.total, dice: this.dice.map((term) => term.toJSON()) };
  }
}
