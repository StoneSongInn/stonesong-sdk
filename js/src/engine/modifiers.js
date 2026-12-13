// @ts-check
/**
 * Modifiers and how they combine. See "Modifiers" in spec/engine.md.
 * @module stonesong-sdk/engine/modifiers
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

/**
 * Modifier operations, listed in the order of their phases. `TAG` marks a
 * check or damage roll instead of changing a number: it comes before every
 * phase and is ignored for stats and values.
 */
export const Operation = Object.freeze({
  SET: "set",
  ADD: "add",
  MULTIPLY: "multiply",
  DIVIDE: "divide",
  MINIMUM: "minimum",
  MAXIMUM: "maximum",
  TAG: "tag",
});

/** @typedef {typeof Operation[keyof typeof Operation]} OperationName One of the {@link Operation} values. */

/** @type {readonly OperationName[]} */
const OPERATIONS = Object.freeze(Object.values(Operation));
/** @type {readonly OperationName[]} */
const PHASES = Object.freeze(OPERATIONS.filter((operation) => operation !== Operation.TAG));
const FIELDS = new Set(["id", "source", "target", "operation", "value", "priority", "group"]);

/**
 * Zero-based phase in which operation applies; `-1` for `tag`.
 * @param {OperationName} operation
 */
export function phase(operation) {
  return PHASES.indexOf(operation);
}

/**
 * Whether operation changes a number (every operation but `tag`).
 * @param {OperationName} operation
 */
export function isNumeric(operation) {
  return operation !== Operation.TAG;
}

/**
 * Whether a check modifier with operation may contain dice.
 * @param {OperationName} operation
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

/** Whether a {@link ModifierTarget} names one stat or check, or a tag. */
export const TargetKind = Object.freeze({
  NAME: "name",
  TAG: "tag",
});

/** @typedef {typeof TargetKind[keyof typeof TargetKind]} TargetKindName One of the {@link TargetKind} values. */

/**
 * What a modifier applies to: a stat or check name, or a tag. Immutable.
 *
 * Serialized as text: `"armor_class"` or `"#attack"`. Validated when a
 * {@link Modifier} is created.
 *
 * @example
 * String(ModifierTarget.tagged("attack")); // "#attack"
 */
export class ModifierTarget {
  /**
   * @param {TargetKindName} kind
   * @param {string} value The name or the tag, without `#`.
   */
  constructor(kind, value) {
    this.kind = kind;
    this.value = value;
    Object.freeze(this);
  }

  /**
   * Target the stat or check called name.
   * @param {string} name
   */
  static named(name) {
    return new ModifierTarget(TargetKind.NAME, name);
  }

  /**
   * Target every stat or check with tag.
   * @param {string} tag
   */
  static tagged(tag) {
    return new ModifierTarget(TargetKind.TAG, tag);
  }

  /**
   * Read the serialized form: a name, or `#` and a tag.
   * @param {string} text
   */
  static parse(text) {
    return text.startsWith("#") ? ModifierTarget.tagged(text.slice(1)) : ModifierTarget.named(text);
  }

  /**
   * Whether target is a stat or check this refers to.
   * @param {Target} target
   * @returns {boolean}
   */
  matches(target) {
    if (this.kind === TargetKind.TAG) {
      return target.tags.includes(this.value);
    }
    return this.kind === TargetKind.NAME && this.value === target.name;
  }

  /**
   * Whether other refers to the same stat, check, or tag.
   * @param {ModifierTarget} other
   */
  equals(other) {
    return other instanceof ModifierTarget && other.kind === this.kind && other.value === this.value;
  }

  /** The serialized form. */
  toString() {
    return this.kind === TargetKind.TAG ? `#${this.value}` : this.value;
  }

  /** The serialized form. */
  toJSON() {
    return this.toString();
  }
}

/**
 * Whether target has a known kind and a valid name or tag.
 * @param {ModifierTarget} target
 */
function isValidTarget(target) {
  return Object.values(TargetKind).includes(target.kind) && isName(target.value);
}

/**
 * A change to a value, and why. Validated on creation; immutable.
 *
 * @example
 * const bless = new Modifier({
 *   id: "bless", target: ModifierTarget.tagged("attack"), operation: Operation.ADD, value: "1d4",
 * });
 */
export class Modifier {
  /**
   * @param {object} options
   * @param {string} options.id Identifies the modifier in results.
   * @param {ModifierTarget | string} options.target A {@link ModifierTarget}, or its
   *   serialized text form (`"armor_class"`, `"#attack"`).
   * @param {OperationName} options.operation A value of {@link Operation}.
   * @param {string} options.value Expression text, evaluated with the target's
   *   variables; for `tag`, a name. `text` keeps it as given; `value` is the
   *   parsed expression, or `null` for `tag`.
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
    const parsed = typeof target === "string" ? ModifierTarget.parse(target) : target;
    if (!(parsed instanceof ModifierTarget) || !isValidTarget(parsed)) {
      throw invalid;
    }
    if (!OPERATIONS.includes(operation)) {
      throw invalid;
    }
    if (typeof source !== "string" || !isSafeInt(priority)) {
      throw invalid;
    }
    if (group !== null && !isName(group)) {
      throw invalid;
    }
    if (operation === Operation.TAG && !isName(value)) {
      throw invalid;
    }
    /** @type {string} */
    this.id = id;
    /** @type {ModifierTarget} */
    this.target = parsed;
    /** @type {OperationName} */
    this.operation = operation;
    /** The parsed value, or `null` for `tag`. @type {Expression | null} */
    this.value = operation === Operation.TAG ? null : parse(value, id, invalid);
    /** The value exactly as given. @type {string} */
    this.text = value;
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
      target: this.target.toString(),
      operation: this.operation,
      value: this.text,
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
    return this.target.matches(target);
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
 * Apply effective numeric modifiers in application order; `set` replaces base.
 * @param {number} base
 * @param {Iterable<Modifier>} effective
 * @param {Variables} variables
 * @returns {number}
 */
export function applyDiceFree(base, effective, variables) {
  let value = base;
  for (const modifier of effective) {
    if (modifier.value === null) {
      throw new Error("tag modifiers are filtered out before applying");
    }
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
  const matching = [...modifiers].filter((m) => isNumeric(m.operation) && m.matches(target));
  for (const modifier of matching) {
    requireNoDice(/** @type {Expression} */ (modifier.value), modifier.id);
  }
  const [effective, suppressed] = select(matching);
  const value = applyDiceFree(noNegativeZero(base), effective, variables ?? {});
  return new ModifierOutcome(
    value,
    effective.map((m) => m.id),
    suppressed.map((m) => m.id),
  );
}
