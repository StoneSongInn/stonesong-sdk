// @ts-check
/**
 * Units: game entities with stats, resources, modifiers, and checks. See
 * spec/units.md.
 * @module tabletopsdk/units/unit
 */
import { Expression } from "../dice/expression.js";
import { CheckRequest, Modifier, Pipeline, Resource, StatBlock } from "../engine/index.js";
import {
  byCode,
  evaluateDiceFree,
  has,
  hasUnknownKeys,
  isName,
  isObject,
  isSafeInt,
  noNegativeZero,
} from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";
import { MAX_SAFE_INTEGER } from "../rng/source.js";
import { UnitTemplate, bound, toObject, validTags } from "./templates.js";

/** @typedef {import("../engine/checks.js").CheckResult} CheckResult */
/** @typedef {import("../engine/modifiers.js").ModifierOutcome} ModifierOutcome */
/** @typedef {import("../engine/resources.js").ResourceChange} ResourceChange */
/** @typedef {import("../engine/stats.js").Stat} Stat */
/** @typedef {import("../rng/source.js").RandomSource} RandomSource */

const UNIT_FIELDS = new Set(["id", "name", "tags", "stats", "resources", "modifiers"]);
const ENTRY_FIELDS = new Set(["current", "maximum", "minimum"]);

/**
 * A unit's own data for one resource: its amount and any bounds that replace
 * the template's. Immutable.
 */
export class ResourceEntry {
  /**
   * @param {string} name
   * @param {object} [options]
   * @param {number | null} [options.current] A safe integer, or null if not set.
   * @param {string | null} [options.maximum] Dice-free expression text, or null.
   * @param {string | null} [options.minimum] Dice-free expression text, or null.
   * @throws {SpecError} `invalid_definition`, a parse error, or
   *   `dice_not_allowed`, with the resource's name as subject.
   */
  constructor(name, { current = null, maximum = null, minimum = null } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || (current !== null && !isSafeInt(current))) {
      throw invalid;
    }
    if (![maximum, minimum].every((text) => text === null || typeof text === "string")) {
      throw invalid;
    }
    /** @type {string} */
    this.name = name;
    /** @type {number | null} */
    this.current = current === null ? null : noNegativeZero(current);
    /** @type {Expression | null} */
    this.maximum = maximum === null ? null : bound(maximum, name);
    /** @type {Expression | null} */
    this.minimum = minimum === null ? null : bound(minimum, name);
    Object.freeze(this);
  }
}

/** A resource's resolved amount and bounds. Immutable. */
export class ResourceState {
  /**
   * @param {number} current
   * @param {number} minimum
   * @param {number} maximum
   */
  constructor(current, minimum, maximum) {
    this.current = current;
    this.minimum = minimum;
    this.maximum = maximum;
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { current: this.current, minimum: this.minimum, maximum: this.maximum };
  }
}

/** A unit's resolved stats and resources, each in name order. Immutable. */
export class UnitResolution {
  /**
   * @param {Map<string, ModifierOutcome>} stats
   * @param {Map<string, ResourceState>} resources
   */
  constructor(stats, resources) {
    /** @type {Map<string, ModifierOutcome>} */
    this.stats = new Map(stats);
    /** @type {Map<string, ResourceState>} */
    this.resources = new Map(resources);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/units.md. */
  toJSON() {
    return { stats: toObject(this.stats), resources: toObject(this.resources) };
  }
}

/**
 * A game entity made from a template and its own data. Mutable.
 *
 * Every operation resolves the unit first, so it sees current stats and
 * resource bounds.
 *
 * @example
 * const template = UnitTemplate.fromJSON({
 *   stats: { level: { base: 2 } },
 *   resources: { hit_points: { maximum: "8 + level * 5" } },
 * });
 * const scout = Unit.fromJSON({ id: "scout" }, template);
 * scout.changeResource("hit_points", -5).after; // 13
 */
export class Unit {
  /** @type {string} */
  #id;
  /** @type {string} */
  #name;
  /** @type {readonly string[]} */
  #tags;
  /** @type {UnitTemplate} */
  #template;
  /** @type {StatBlock} */
  #block;
  /** @type {Map<string, Stat>} */
  #stats;
  /** @type {Map<string, ResourceEntry>} */
  #entries;
  /** @type {Modifier[]} */
  #modifiers;
  /** @type {Pipeline} */
  #pipeline;
  /** @type {Map<string, number | null>} */
  #current;

  /**
   * @param {string} id Identifies the unit.
   * @param {object} [options]
   * @param {UnitTemplate} [options.template] Shared definitions; default an empty template.
   * @param {string} [options.name] Display name.
   * @param {Iterable<string>} [options.tags] Descriptive labels; they do not affect modifier matching.
   * @param {Iterable<Stat>} [options.stats] Stats added to, or replacing by name, the template's.
   * @param {Iterable<ResourceEntry>} [options.resources] The unit's resource entries.
   * @param {Iterable<Modifier>} [options.modifiers] Apply to the unit's stats and checks.
   * @param {Pipeline} [options.pipeline] Resolves the unit's checks; default a new engine pipeline.
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  constructor(id, { template, name = "", tags = [], stats = [], resources = [], modifiers = [], pipeline } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof id === "string" ? id : null);
    if (!isName(id) || typeof name !== "string" || !validTags(tags)) {
      throw invalid;
    }
    this.#template = template ?? new UnitTemplate();
    const own = new StatBlock(stats).stats;
    this.#block = new StatBlock(new Map([...this.#template.stats, ...own]).values());
    const definitions = this.#template.resources;
    /** @type {Map<string, ResourceEntry>} */
    const entries = new Map();
    for (const entry of [...resources].sort((a, b) => byCode(a.name, b.name))) {
      if (entries.has(entry.name) || (!definitions.has(entry.name) && entry.maximum === null)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, entry.name);
      }
      entries.set(entry.name, entry);
    }
    this.#id = id;
    this.#name = name;
    this.#tags = Object.freeze([...new Set(tags)].sort(byCode));
    this.#stats = own;
    this.#entries = entries;
    this.#modifiers = [...modifiers];
    this.#pipeline = pipeline ?? new Pipeline();
    const names = [...new Set([...definitions.keys(), ...entries.keys()])].sort(byCode);
    this.#current = new Map(names.map((n) => [n, entries.get(n)?.current ?? null]));
  }

  /**
   * Create a unit from its serialized form, validating in the order
   * spec/units.md defines.
   * @param {any} data
   * @param {UnitTemplate | null} [template] Default an empty template.
   * @param {Pipeline | null} [pipeline] Default a new engine pipeline.
   * @returns {Unit}
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  static fromJSON(data, template = null, pipeline = null) {
    const shared = template ?? new UnitTemplate();
    const rawId = isObject(data) ? data.id : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof rawId === "string" ? rawId : null);
    if (!isObject(data) || hasUnknownKeys(data, UNIT_FIELDS) || !isName(rawId)) {
      throw invalid;
    }
    /** @param {string} key @param {any} fallback */
    const get = (key, fallback) => (has(data, key) ? data[key] : fallback);
    const name = get("name", "");
    const tags = get("tags", []);
    const stats = get("stats", {});
    const resources = get("resources", {});
    const modifiers = get("modifiers", []);
    if (typeof name !== "string" || !Array.isArray(tags) || !validTags(tags) || !isObject(stats)) {
      throw invalid;
    }
    if (!isObject(resources) || !Array.isArray(modifiers)) {
      throw invalid;
    }
    const own = StatBlock.fromJSON({ stats }).stats.values();
    const definitions = shared.resources;
    const entries = [];
    for (const res of Object.keys(resources).sort(byCode)) {
      const spec = resources[res];
      const invalidEntry = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, res);
      if (!isName(res) || !isObject(spec) || hasUnknownKeys(spec, ENTRY_FIELDS)) {
        throw invalidEntry;
      }
      if (has(spec, "current") && !isSafeInt(spec.current)) {
        throw invalidEntry;
      }
      if (!definitions.has(res) && !has(spec, "maximum")) {
        throw invalidEntry;
      }
      entries.push(
        new ResourceEntry(res, {
          current: has(spec, "current") ? spec.current : null,
          maximum: has(spec, "maximum") ? spec.maximum : null,
          minimum: has(spec, "minimum") ? spec.minimum : null,
        }),
      );
    }
    const parsedModifiers = modifiers.map((m) => Modifier.fromJSON(m));
    return new Unit(rawId, {
      template: shared,
      name,
      tags,
      stats: own,
      resources: entries,
      modifiers: parsedModifiers,
      pipeline: pipeline ?? undefined,
    });
  }

  // -- Properties -----------------------------------------------------------

  /** Identifies the unit. */
  get id() {
    return this.#id;
  }

  /** Display name. */
  get name() {
    return this.#name;
  }

  /**
   * Descriptive labels, sorted and distinct.
   * @returns {readonly string[]}
   */
  get tags() {
    return this.#tags;
  }

  /** Shared definitions. */
  get template() {
    return this.#template;
  }

  /** The pipeline that resolves this unit's checks; hooks may be added. */
  get pipeline() {
    return this.#pipeline;
  }

  /**
   * The unit's modifiers, in order (a frozen copy).
   * @returns {readonly Modifier[]}
   */
  get modifiers() {
    return Object.freeze([...this.#modifiers]);
  }

  // -- Operations -----------------------------------------------------------

  /**
   * Resolve stats, then resource bounds, then clamp resource amounts.
   * @returns {UnitResolution}
   * @throws {SpecError} As spec/units.md defines for resolution; the unit is unchanged.
   */
  resolve() {
    const outcomes = this.#block.resolve(this.#modifiers);
    /** @type {Map<string, number>} */
    const values = new Map([...outcomes].map(([name, outcome]) => [name, outcome.value]));
    /** @type {Map<string, [number, number]>} */
    const bounds = new Map();
    for (const res of this.#current.keys()) {
      const [minimumExpr, maximumExpr] = this.#bounds(res);
      const minimum = noNegativeZero(evaluateDiceFree(minimumExpr, values, res));
      const maximum = noNegativeZero(evaluateDiceFree(maximumExpr, values, res));
      if (minimum > maximum || maximum - minimum > MAX_SAFE_INTEGER) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, res);
      }
      bounds.set(res, [minimum, maximum]);
    }
    /** @type {Map<string, ResourceState>} */
    const states = new Map();
    for (const [res, [minimum, maximum]] of bounds) {
      const before = this.#current.get(res) ?? null;
      const current = noNegativeZero(before === null ? maximum : Math.max(minimum, Math.min(before, maximum)));
      this.#current.set(res, current);
      states.set(res, new ResourceState(current, minimum, maximum));
    }
    return new UnitResolution(outcomes, states);
  }

  /**
   * The resolved stat values, by name.
   * @returns {Map<string, number>}
   */
  variables() {
    return new Map([...this.resolve().stats].map(([name, outcome]) => [name, outcome.value]));
  }

  /**
   * Add amount (negative to spend) to a resource, clamped to its bounds.
   * @param {string} name
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `unknown_resource`, a resolution error, `invalid_amount`, or `overflow`.
   */
  changeResource(name, amount) {
    const resource = this.#resource(name);
    return this.#record(name, resource.change(amount));
  }

  /**
   * Set a resource's amount, clamped to its bounds.
   * @param {string} name
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `unknown_resource`, a resolution error, `invalid_amount`, or `overflow`.
   */
  setResource(name, amount) {
    const resource = this.#resource(name);
    return this.#record(name, resource.set(amount));
  }

  /**
   * Make the template's check called name, through this unit's pipeline.
   *
   * The unit's stats are the check's variables; `variables` replace stats of
   * the same name. The unit's modifiers come before `modifiers`.
   *
   * @param {string} name
   * @param {object} [options]
   * @param {number | null} [options.targetNumber]
   * @param {Iterable<Modifier>} [options.modifiers]
   * @param {Map<string, number> | Record<string, number> | null} [options.variables]
   * @param {RandomSource} [options.rng] Defaults to a new SystemRandom.
   * @returns {CheckResult}
   * @throws {SpecError} `unknown_check`, a resolution error, or a check error.
   */
  check(name, { targetNumber = null, modifiers = [], variables, rng } = {}) {
    const definition = this.#template.checks.get(name);
    if (definition === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_CHECK, null, undefined, name);
    }
    const allModifiers = [...this.#modifiers, ...modifiers];
    const merged = this.variables();
    const extra = variables instanceof Map ? [...variables] : Object.entries(variables ?? {});
    for (const [key, value] of extra) {
      merged.set(key, value);
    }
    const request = new CheckRequest({
      name,
      roll: definition.roll.text,
      tags: definition.tags,
      targetNumber,
      comparator: definition.comparator,
      modifiers: allModifiers,
      variables: merged,
    });
    return this.#pipeline.resolve(request, rng);
  }

  /**
   * Add a modifier after the existing ones.
   * @param {Modifier} modifier
   * @throws {TypeError} If modifier is not a {@link Modifier}.
   */
  addModifier(modifier) {
    if (!(modifier instanceof Modifier)) {
      throw new TypeError("modifier must be a Modifier");
    }
    this.#modifiers.push(modifier);
  }

  /**
   * Remove the first modifier with id; return whether one was removed.
   * @param {string} id
   * @returns {boolean}
   */
  removeModifier(id) {
    const index = this.#modifiers.findIndex((m) => m.id === id);
    if (index < 0) {
      return false;
    }
    this.#modifiers.splice(index, 1);
    return true;
  }

  /** The unit's own data, as spec/units.md defines; does not resolve. */
  toJSON() {
    /** @type {Record<string, any>} */
    const resources = {};
    for (const [res, current] of this.#current) {
      const entry = this.#entries.get(res);
      /** @type {Record<string, any>} */
      const data = {};
      if (entry !== undefined) {
        if (entry.maximum !== null) {
          data.maximum = entry.maximum.text;
        }
        if (entry.minimum !== null) {
          data.minimum = entry.minimum.text;
        }
      }
      if (current !== null) {
        data.current = current;
      }
      if (entry !== undefined || current !== null) {
        resources[res] = data;
      }
    }
    return {
      id: this.#id,
      name: this.#name,
      tags: [...this.#tags],
      stats: toObject(this.#stats),
      resources,
      modifiers: this.#modifiers.map((m) => m.toJSON()),
    };
  }

  // -- Internals ------------------------------------------------------------

  /**
   * The bound expressions of a resource: the entry's where given, else the
   * template definition's.
   * @param {string} res
   * @returns {[Expression, Expression]}
   */
  #bounds(res) {
    const definition = this.#template.resources.get(res);
    const entry = this.#entries.get(res);
    const minimum = entry?.minimum ?? definition?.minimum ?? Expression.parse("0");
    // Validated on creation: an entry without a definition has a maximum.
    const maximum = /** @type {Expression} */ (entry?.maximum ?? definition?.maximum);
    return [minimum, maximum];
  }

  /**
   * Check the name, resolve, and return an engine resource with the
   * resource's resolved state.
   * @param {string} name
   * @returns {Resource}
   */
  #resource(name) {
    if (!this.#current.has(name)) {
      throw new SpecError(ErrorCode.UNKNOWN_RESOURCE, null, undefined, name);
    }
    const state = /** @type {ResourceState} */ (this.resolve().resources.get(name));
    return new Resource({ maximum: state.maximum, current: state.current, minimum: state.minimum });
  }

  /**
   * Write a resource change back to the unit.
   * @param {string} name
   * @param {ResourceChange} change
   * @returns {ResourceChange}
   */
  #record(name, change) {
    this.#current.set(name, change.after);
    return change;
  }
}
