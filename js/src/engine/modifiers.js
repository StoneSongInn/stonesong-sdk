// @ts-check
/**
 * Modifiers and how they combine. See "Modifiers" in spec/engine.md.
 * @module tabletopsdk/engine/modifiers
 */
import { floorDiv } from "../dice/nodes.js";
import { ErrorCode, SpecError } from "../errors.js";
import {
  evaluateDiceFree,
  has,
  hasUnknownKeys,
  isName,
  isObject,
  isSafeInt,
  noNegativeZero,
  parse,
  requireNoDice,
} from "./common.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {Map<string, number> | Record<string, number>} Variables */

/** Modifier operations, listed in the order of their phases. */
export const Operation = Object.freeze({
  SET: "set",
  ADD: "add",
  MULTIPLY: "multiply",
  DIVIDE: "divide",
  MINIMUM: "minimum",
  MAXIMUM: "maximum",
});

/** @type {readonly string[]} */
const PHASES = Object.freeze(Object.values(Operation));
const FIELDS = new Set(["id", "source", "target", "operation", "value", "priority", "group"]);

/**
 * Zero-based phase in which operation applies.
 * @param {string} operation
 */
export function phase(operation) {
  return PHASES.indexOf(operation);
}

/**
 * Whether a check modifier with operation may contain dice.
 * @param {string} operation
 */
export function allowsDiceInChecks(operation) {
  return operation === Operation.SET || operation === Operation.ADD;
}

/**
 * What a modifier can apply to: a stat or check, by name and tags.
 *
 * `tags` is stored as a frozen array of distinct tags, in the order given.
 */
export class Target {
  /**
   * @param {string} name
   * @param {Iterable<string>} [tags]
   */
  constructor(name, tags = []) {
    this.name = name;
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(tags)]);
    Object.freeze(this);
  }
}

/**
 * A change to a value, and why. Validated on creation; immutable.
 *
 * @example
 * const bless = new Modifier({ id: "bless", target: "#attack", operation: "add", value: "1d4" });
 */
export class Modifier {
  /**
   * @param {object} options
   * @param {string} options.id Identifies the modifier in results.
   * @param {string} options.target A stat or check name, or `#tag`.
   * @param {string} options.operation A value of {@link Operation}.
   * @param {string} options.value Expression text, evaluated with the target's variables.
   * @param {string} [options.source] What produced the modifier, for display.
   * @param {number} [options.priority] Breaks ties in groups and among `set` modifiers.
   * @param {string | null} [options.group] Modifiers sharing a group do not stack.
   * @throws {SpecError} `invalid_modifier`, or the parse error of `value`.
   */
  constructor({ id, target, operation, value, source = "", priority = 0, group = null }) {
    const invalid = new SpecError(ErrorCode.INVALID_MODIFIER, null, undefined, typeof id === "string" ? id : null);
    if (!isName(id)) {
      throw invalid;
    }
    if (typeof target !== "string" || !isName(target.startsWith("#") ? target.slice(1) : target)) {
      throw invalid;
    }
    if (!PHASES.includes(operation)) {
      throw invalid;
    }
    if (typeof source !== "string" || !isSafeInt(priority)) {
      throw invalid;
    }
    if (group !== null && !isName(group)) {
      throw invalid;
    }
    /** @type {string} */
    this.id = id;
    /** @type {string} */
    this.target = target;
    /** @type {string} */
    this.operation = operation;
    /** @type {Expression} */
    this.value = parse(value, id, invalid);
    /** @type {string} */
    this.source = source;
    /** @type {number} */
    this.priority = noNegativeZero(priority);
    /** @type {string | null} */
    this.group = group;
    Object.freeze(this);
  }

  /**
   * Create a modifier from its serialized form, rejecting unknown fields.
   * @param {any} data
   * @returns {Modifier}
   * @throws {SpecError} `invalid_modifier`, or the parse error of `value`.
   */
  static fromJSON(data) {
    const rawId = isObject(data) ? data.id : null;
    const invalid = new SpecError(ErrorCode.INVALID_MODIFIER, null, undefined, typeof rawId === "string" ? rawId : null);
    if (!isObject(data) || hasUnknownKeys(data, FIELDS)) {
      throw invalid;
    }
    if (["id", "target", "operation", "value"].some((key) => !has(data, key))) {
      throw invalid;
    }
    return new Modifier({
      id: data.id,
      target: data.target,
      operation: data.operation,
      value: data.value,
      source: has(data, "source") ? data.source : "",
      priority: has(data, "priority") ? data.priority : 0,
      group: has(data, "group") ? data.group : null,
    });
  }

  /** The serialized form. */
  toJSON() {
    return {
      id: this.id,
      source: this.source,
      target: this.target,
      operation: this.operation,
      value: this.value.text,
      priority: this.priority,
      group: this.group,
    };
  }

  /**
   * Whether this modifier applies to target.
   * @param {Target} target
   * @returns {boolean}
   */
  matches(target) {
    if (this.target.startsWith("#")) {
      return target.tags.includes(this.target.slice(1));
    }
    return this.target === target.name;
  }
}

/** A value after modifiers, with the ids applied and suppressed. Immutable. */
export class ModifierOutcome {
  /**
   * @param {number} value
   * @param {readonly string[]} applied Modifier ids, in application order.
   * @param {readonly string[]} suppressed Modifier ids, in listed order.
   */
  constructor(value, applied, suppressed) {
    this.value = value;
    this.applied = Object.freeze([...applied]);
    this.suppressed = Object.freeze([...suppressed]);
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { value: this.value, applied: [...this.applied], suppressed: [...this.suppressed] };
  }
}

/**
 * Apply groups and `set` selection to matching modifiers.
 *
 * @param {readonly Modifier[]} modifiers
 * @returns {[Modifier[], Modifier[]]} The effective modifiers in application
 *   order and the suppressed ones in listed order.
 */
export function select(modifiers) {
  /** @type {Set<number>} */
  const suppressed = new Set();

  /** @param {number[]} indexes */
  const winner = (indexes) =>
    indexes.reduce((best, i) => (modifiers[i].priority > modifiers[best].priority ? i : best));

  /** @type {Map<string, number[]>} */
  const groups = new Map();
  modifiers.forEach((modifier, i) => {
    if (modifier.group !== null) {
      const members = groups.get(modifier.group) ?? [];
      members.push(i);
      groups.set(modifier.group, members);
    }
  });
  for (const members of groups.values()) {
    const keep = winner(members);
    for (const i of members) {
      if (i !== keep) {
        suppressed.add(i);
      }
    }
  }
  const sets = modifiers.flatMap((m, i) => (m.operation === Operation.SET && !suppressed.has(i) ? [i] : []));
  if (sets.length > 0) {
    const keep = winner(sets);
    for (const i of sets) {
      if (i !== keep) {
        suppressed.add(i);
      }
    }
  }
  const effective = modifiers
    .map((_, i) => i)
    .filter((i) => !suppressed.has(i))
    .sort((a, b) => phase(modifiers[a].operation) - phase(modifiers[b].operation) || a - b);
  const dropped = [...suppressed].sort((a, b) => a - b);
  return [effective.map((i) => modifiers[i]), dropped.map((i) => modifiers[i])];
}

/**
 * Apply one non-`set` modifier whose value evaluated to amount.
 * @param {number} value
 * @param {Modifier} modifier
 * @param {number} amount
 * @returns {number}
 */
export function applyOperation(value, modifier, amount) {
  let result;
  switch (modifier.operation) {
    case Operation.ADD:
      result = value + amount;
      break;
    case Operation.MULTIPLY:
      result = value * amount;
      break;
    case Operation.DIVIDE:
      if (amount <= 0) {
        throw new SpecError(ErrorCode.INVALID_MODIFIER, null, undefined, modifier.id);
      }
      result = floorDiv(value, amount);
      break;
    case Operation.MINIMUM:
      result = Math.max(value, amount);
      break;
    case Operation.MAXIMUM:
      result = Math.min(value, amount);
      break;
    default:
      throw new Error(`unexpected operation ${modifier.operation}`);
  }
  if (!Number.isSafeInteger(result)) {
    throw new SpecError(ErrorCode.OVERFLOW, null, undefined, modifier.id);
  }
  return noNegativeZero(result);
}

/**
 * Apply effective modifiers in application order; `set` replaces base.
 * @param {number} base
 * @param {Iterable<Modifier>} effective
 * @param {Variables} variables
 * @returns {number}
 */
export function applyDiceFree(base, effective, variables) {
  let value = base;
  for (const modifier of effective) {
    const amount = evaluateDiceFree(modifier.value, variables, modifier.id);
    value = modifier.operation === Operation.SET ? amount : applyOperation(value, modifier, amount);
  }
  return value;
}

/**
 * Apply the modifiers matching target to base, without dice.
 *
 * @example
 * const ring = new Modifier({ id: "ring", target: "armor_class", operation: "add", value: "1" });
 * applyModifiers(new Target("armor_class"), 15, [ring]).value; // 16
 *
 * @param {Target} target
 * @param {number} base
 * @param {Iterable<Modifier>} modifiers
 * @param {Variables} [variables]
 * @returns {ModifierOutcome}
 * @throws {SpecError} `dice_not_allowed` for a matching modifier with dice,
 *   or an error from evaluating or applying a modifier.
 */
export function applyModifiers(target, base, modifiers, variables) {
  const matching = [...modifiers].filter((m) => m.matches(target));
  for (const modifier of matching) {
    requireNoDice(modifier.value, modifier.id);
  }
  const [effective, suppressed] = select(matching);
  const value = applyDiceFree(noNegativeZero(base), effective, variables ?? {});
  return new ModifierOutcome(
    value,
    effective.map((m) => m.id),
    suppressed.map((m) => m.id),
  );
}
