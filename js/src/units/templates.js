// @ts-check
/**
 * Unit templates: definitions shared by units. See spec/units.md.
 * @module tabletopsdk/units/templates
 */
import { Comparator, Stat, StatBlock } from "../engine/index.js";
import { byCode, has, hasUnknownKeys, isName, isObject, parse, requireNoDice, tagList } from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("../engine/checks.js").ComparatorName} ComparatorName */

const TEMPLATE_FIELDS = new Set(["stats", "resources", "checks"]);
const RESOURCE_FIELDS = new Set(["maximum", "minimum"]);
const CHECK_FIELDS = new Set(["roll", "tags", "comparator"]);

/** @type {readonly string[]} */
const COMPARATORS = Object.freeze(Object.values(Comparator));

/**
 * Parse a dice-free resource bound.
 * @param {unknown} text
 * @param {string} subject
 * @returns {Expression}
 */
export function bound(text, subject) {
  const expression = parse(text, subject, new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, subject));
  requireNoDice(expression, subject);
  return expression;
}

/**
 * Whether tags is an array or Set of names.
 * @param {unknown} tags
 */
export function validTags(tags) {
  const list = tagList(tags);
  return list !== null && list.every(isName);
}

/**
 * A resource every unit of a template has, with bounds that are dice-free
 * formulas over the unit's stats. Immutable.
 */
export class ResourceDefinition {
  /**
   * @param {string} name
   * @param {string} maximum Dice-free expression text.
   * @param {string} [minimum] Dice-free expression text; default `"0"`.
   * @throws {SpecError} `invalid_definition`, a parse error, or
   *   `dice_not_allowed`, with the resource's name as subject.
   */
  constructor(name, maximum, minimum = "0") {
    if (!isName(name) || typeof maximum !== "string" || typeof minimum !== "string") {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    }
    /** @type {string} */
    this.name = name;
    /** @type {Expression} */
    this.maximum = bound(maximum, name);
    /** @type {Expression} */
    this.minimum = bound(minimum, name);
    Object.freeze(this);
  }

  /** The serialized form (the value of the resource's entry in a template). */
  toJSON() {
    return { maximum: this.maximum.text, minimum: this.minimum.text };
  }
}

/**
 * A named check: its roll, tags, and comparator. Immutable.
 *
 * `tags` is stored as a frozen, sorted array of distinct tags.
 */
export class CheckDefinition {
  /**
   * @param {string} name
   * @param {string} roll Expression text; may contain dice.
   * @param {object} [options]
   * @param {Iterable<string>} [options.tags] An array or Set of names.
   * @param {ComparatorName} [options.comparator] A value of {@link Comparator}.
   * @throws {SpecError} `invalid_definition` or the parse error of `roll`,
   *   with the check's name as subject.
   */
  constructor(name, roll, { tags = [], comparator = Comparator.AT_LEAST } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || typeof roll !== "string" || !validTags(tags) || !COMPARATORS.includes(comparator)) {
      throw invalid;
    }
    /** @type {string} */
    this.name = name;
    /** @type {Expression} */
    this.roll = parse(roll, name, invalid);
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(tags)].sort(byCode));
    /** @type {ComparatorName} */
    this.comparator = comparator;
    Object.freeze(this);
  }

  /** The serialized form (the value of the check's entry in a template). */
  toJSON() {
    return { roll: this.roll.text, tags: [...this.tags], comparator: this.comparator };
  }
}

/**
 * Default stats, resource definitions, and check definitions shared by units.
 *
 * Immutable. Formulas may name stats that only units define; whether every
 * variable exists is checked when a unit is resolved.
 *
 * @example
 * const template = UnitTemplate.fromJSON({
 *   stats: { level: { base: 1 } },
 *   resources: { hit_points: { maximum: "8 + level * 5" } },
 *   checks: { initiative: { roll: "1d20" } },
 * });
 * [...template.resources.keys()]; // ["hit_points"]
 */
export class UnitTemplate {
  /** @type {Map<string, Stat>} */
  #stats;
  /** @type {Map<string, ResourceDefinition>} */
  #resources;
  /** @type {Map<string, CheckDefinition>} */
  #checks;

  /**
   * @param {object} [options]
   * @param {Iterable<Stat>} [options.stats]
   * @param {Iterable<ResourceDefinition>} [options.resources]
   * @param {Iterable<CheckDefinition>} [options.checks]
   * @throws {SpecError} `invalid_definition` for a duplicate name (subject: that name).
   */
  constructor({ stats = [], resources = [], checks = [] } = {}) {
    this.#stats = byName(stats);
    this.#resources = byName(resources);
    this.#checks = byName(checks);
    Object.freeze(this);
  }

  /**
   * Create a template from its serialized form, validating in the order
   * spec/units.md defines.
   * @param {any} data
   * @returns {UnitTemplate}
   * @throws {SpecError} As spec/units.md defines for template validation.
   */
  static fromJSON(data) {
    if (!isObject(data) || hasUnknownKeys(data, TEMPLATE_FIELDS)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    const [stats, resources, checks] = ["stats", "resources", "checks"].map((field) =>
      has(data, field) ? data[field] : {},
    );
    if (![stats, resources, checks].every(isObject)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    const block = StatBlock.fromJSON({ stats });

    const resourceList = [];
    for (const name of Object.keys(resources).sort(byCode)) {
      const spec = resources[name];
      if (!isName(name) || !isObject(spec) || hasUnknownKeys(spec, RESOURCE_FIELDS) || !has(spec, "maximum")) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
      }
      resourceList.push(new ResourceDefinition(name, spec.maximum, has(spec, "minimum") ? spec.minimum : "0"));
    }

    const checkList = [];
    for (const name of Object.keys(checks).sort(byCode)) {
      const spec = checks[name];
      if (!isName(name) || !isObject(spec) || hasUnknownKeys(spec, CHECK_FIELDS)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
      }
      const tags = has(spec, "tags") ? spec.tags : [];
      if (!Array.isArray(tags)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
      }
      checkList.push(
        new CheckDefinition(name, has(spec, "roll") ? spec.roll : null, {
          tags,
          comparator: has(spec, "comparator") ? spec.comparator : Comparator.AT_LEAST,
        }),
      );
    }
    return new UnitTemplate({ stats: block.stats.values(), resources: resourceList, checks: checkList });
  }

  /** The normalized form defined in spec/units.md. */
  toJSON() {
    return {
      stats: toObject(this.#stats),
      resources: toObject(this.#resources),
      checks: toObject(this.#checks),
    };
  }

  /**
   * Default stats, by name, in name order.
   * @returns {Map<string, Stat>}
   */
  get stats() {
    return new Map(this.#stats);
  }

  /**
   * Resource definitions, by name, in name order.
   * @returns {Map<string, ResourceDefinition>}
   */
  get resources() {
    return new Map(this.#resources);
  }

  /**
   * Check definitions, by name, in name order.
   * @returns {Map<string, CheckDefinition>}
   */
  get checks() {
    return new Map(this.#checks);
  }
}

/**
 * Index items by name, in name order, rejecting duplicates.
 * @template {{name: string}} T
 * @param {Iterable<T>} items
 * @returns {Map<string, T>}
 */
function byName(items) {
  /** @type {Map<string, T>} */
  const out = new Map();
  for (const item of items) {
    if (out.has(item.name)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, item.name);
    }
    out.set(item.name, item);
  }
  return new Map([...out.keys()].sort(byCode).map((name) => [name, /** @type {T} */ (out.get(name))]));
}

/**
 * Serialize a map of named items as a plain object, in map order.
 * @param {Map<string, {toJSON(): any}>} map
 * @returns {Record<string, any>}
 */
export function toObject(map) {
  /** @type {Record<string, any>} */
  const out = {};
  for (const [name, item] of map) {
    out[name] = item.toJSON();
  }
  return out;
}
