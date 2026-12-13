// @ts-check
/**
 * Stats and stat blocks. See "Stats" in spec/engine.md.
 * @module stonesong-sdk/engine/stats
 */
import { ErrorCode, SpecError } from "../errors.js";
import {
  byCode,
  evaluateDiceFree,
  has,
  hasUnknownKeys,
  isName,
  isObject,
  isSafeInt,
  noNegativeZero,
  parse,
  requireNoDice,
  tagList,
} from "./common.js";
import { applyDiceFree, isNumeric, ModifierOutcome, select, Target } from "./modifiers.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("./modifiers.js").Modifier} Modifier */

const FIELDS = new Set(["base", "formula", "tags"]);

/**
 * A named integer: either a fixed base or a dice-free formula. Immutable.
 *
 * `tags` is stored as a frozen, sorted array of distinct tags.
 */
export class Stat {
  /**
   * @param {string} name
   * @param {object} definition Exactly one of `base` and `formula`.
   * @param {number | null} [definition.base] A safe integer.
   * @param {string | null} [definition.formula] A dice-free expression over other stats.
   * @param {Iterable<string>} [definition.tags] An array or Set of names.
   * @throws {SpecError} `invalid_definition`, `dice_not_allowed`, or the parse
   *   error of `formula`, with the stat's name as subject.
   */
  constructor(name, { base = null, formula = null, tags = [] } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    const tagsGiven = tagList(tags);
    if (!isName(name) || (base === null) === (formula === null)) {
      throw invalid;
    }
    if (tagsGiven === null || !tagsGiven.every(isName)) {
      throw invalid;
    }
    /** @type {Expression | null} */
    let expression = null;
    if (base !== null) {
      if (!isSafeInt(base)) {
        throw invalid;
      }
    } else {
      expression = parse(formula, name, invalid);
      requireNoDice(expression, name);
    }
    /** @type {string} */
    this.name = name;
    /** @type {number | null} */
    this.base = base === null ? null : noNegativeZero(base);
    /** @type {Expression | null} */
    this.formula = expression;
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(/** @type {string[]} */ (tagsGiven))].sort(byCode));
    Object.freeze(this);
  }

  /** The stat as a modifier target. */
  get target() {
    return new Target(this.name, this.tags);
  }

  /** The serialized form (the value of the stat's entry in a stat block). */
  toJSON() {
    /** @type {Record<string, any>} */
    const data = this.formula === null ? { base: this.base } : { formula: this.formula.text };
    if (this.tags.length > 0) {
      data.tags = [...this.tags];
    }
    return data;
  }
}

/**
 * A set of stats, resolved together with modifiers.
 *
 * @example
 * const block = StatBlock.fromJSON({ stats: {
 *   strength: { base: 15 },
 *   strength_mod: { formula: "(strength - 10) / 2" },
 * } });
 * const belt = new Modifier({ id: "belt", target: "strength", operation: "set", value: "21" });
 * block.resolve([belt]).get("strength_mod").value; // 5
 */
export class StatBlock {
  /** @type {Map<string, Stat>} */
  #stats;

  /**
   * @param {Iterable<Stat>} stats
   * @throws {SpecError} `invalid_definition` for a duplicate name (subject: that name).
   */
  constructor(stats) {
    /** @type {Map<string, Stat>} */
    const byName = new Map();
    for (const stat of stats) {
      if (byName.has(stat.name)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, stat.name);
      }
      byName.set(stat.name, stat);
    }
    this.#stats = new Map([...byName.keys()].sort(byCode).map((name) => [name, /** @type {Stat} */ (byName.get(name))]));
  }

  /**
   * Create a stat block from its serialized form, validating stats in name order.
   * @param {any} data
   * @returns {StatBlock}
   * @throws {SpecError} `invalid_definition`, `dice_not_allowed`, or a parse error.
   */
  static fromJSON(data) {
    if (!isObject(data) || Object.keys(data).length !== 1 || !has(data, "stats") || !isObject(data.stats)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    const stats = [];
    for (const name of Object.keys(data.stats).sort(byCode)) {
      const spec = data.stats[name];
      if (!isObject(spec) || hasUnknownKeys(spec, FIELDS)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
      }
      stats.push(
        new Stat(name, {
          base: has(spec, "base") ? spec.base : null,
          formula: has(spec, "formula") ? spec.formula : null,
          tags: has(spec, "tags") ? spec.tags : [],
        }),
      );
    }
    return new StatBlock(stats);
  }

  /** The serialized form. */
  toJSON() {
    /** @type {Record<string, any>} */
    const stats = {};
    for (const [name, stat] of this.#stats) {
      stats[name] = stat.toJSON();
    }
    return { stats };
  }

  /**
   * The stats, by name, in name order.
   * @returns {Map<string, Stat>}
   */
  get stats() {
    return new Map(this.#stats);
  }

  /**
   * Resolve every stat with the given modifiers, in name order.
   *
   * @param {Iterable<Modifier>} [modifiers]
   * @returns {Map<string, ModifierOutcome>}
   * @throws {SpecError} In the order spec/engine.md defines: dice in
   *   modifiers, cycles, then evaluation errors.
   */
  resolve(modifiers = []) {
    const modifierList = [...modifiers];
    const stats = this.#stats;
    /** @type {Map<string, Modifier[]>} */
    const matching = new Map();
    for (const [name, stat] of stats) {
      const target = stat.target;
      matching.set(
        name,
        modifierList.filter((m) => isNumeric(m.operation) && m.matches(target)),
      );
    }

    for (const name of stats.keys()) {
      for (const modifier of /** @type {Modifier[]} */ (matching.get(name))) {
        requireNoDice(/** @type {Expression} */ (modifier.value), modifier.id);
      }
    }

    /** @type {Map<string, string[]>} */
    const dependencies = new Map();
    for (const [name, stat] of stats) {
      const used = new Set(stat.formula ? stat.formula.variables() : []);
      for (const modifier of /** @type {Modifier[]} */ (matching.get(name))) {
        for (const variable of /** @type {Expression} */ (modifier.value).variables()) {
          used.add(variable);
        }
      }
      dependencies.set(name, [...used].filter((v) => stats.has(v)).sort(byCode));
    }
    const cyclic = [...stats.keys()].find((name) => reaches(name, name, dependencies));
    if (cyclic !== undefined) {
      throw new SpecError(ErrorCode.CIRCULAR_DEPENDENCY, null, undefined, cyclic);
    }

    /** @type {Map<string, ModifierOutcome>} */
    const results = new Map();

    /** @param {string} name */
    const resolveStat = (name) => {
      const done = results.get(name);
      if (done) {
        return done.value;
      }
      const needed = /** @type {string[]} */ (dependencies.get(name));
      for (const dependency of needed) {
        resolveStat(dependency);
      }
      /** @type {Map<string, number>} */
      const variables = new Map(needed.map((d) => [d, /** @type {ModifierOutcome} */ (results.get(d)).value]));
      const stat = /** @type {Stat} */ (stats.get(name));
      const base =
        stat.formula === null ? /** @type {number} */ (stat.base) : evaluateDiceFree(stat.formula, variables, name);
      const [effective, suppressed] = select(/** @type {Modifier[]} */ (matching.get(name)));
      const value = applyDiceFree(base, effective, variables);
      results.set(
        name,
        new ModifierOutcome(
          value,
          effective.map((m) => m.id),
          suppressed.map((m) => m.id),
        ),
      );
      return value;
    };

    for (const name of stats.keys()) {
      resolveStat(name);
    }
    return new Map([...stats.keys()].map((name) => [name, /** @type {ModifierOutcome} */ (results.get(name))]));
  }
}

/**
 * Whether goal can be reached from start by following dependencies.
 * @param {string} start
 * @param {string} goal
 * @param {Map<string, string[]>} dependencies
 */
function reaches(start, goal, dependencies) {
  /** @type {Set<string>} */
  const seen = new Set();
  const pending = [.../** @type {string[]} */ (dependencies.get(start))];
  while (pending.length > 0) {
    const name = /** @type {string} */ (pending.pop());
    if (name === goal) {
      return true;
    }
    if (!seen.has(name)) {
      seen.add(name);
      pending.push(.../** @type {string[]} */ (dependencies.get(name)));
    }
  }
  return false;
}
