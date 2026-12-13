// @ts-check
/**
 * Ruleset documents, compositions, and registries. See spec/rulesets.md.
 * @module stonesong-sdk/rulesets/documents
 */
import { byCode, has, hasUnknownKeys, isName, isObject } from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";
import { Pipelines, Unit, UnitTemplate } from "../units/index.js";
import { Config, isRulesetId } from "./config.js";

/** @typedef {(pipelines: Pipelines) => void} Installer Adds a ruleset's hooks to a unit's pipelines. */

const TEMPLATE_FIELDS = Object.freeze(["stats", "resources", "checks", "actions", "conditions", "damage"]);
const MAP_FIELDS = Object.freeze(["stats", "resources", "checks", "actions", "conditions"]);
const FIELDS = new Set(["id", "name", "version", "license", "extends", "units", ...TEMPLATE_FIELDS]);

/**
 * Copy a map of ready-made unit data into a name-ordered Map.
 * @param {Record<string, Record<string, any>> | Map<string, Record<string, any>>} units
 * @returns {Map<string, Record<string, any>>}
 */
function sortedUnits(units) {
  const entries = units instanceof Map ? [...units] : Object.entries(units);
  return new Map(entries.sort(([a], [b]) => byCode(a, b)).map(([key, value]) => [key, { ...value }]));
}

/**
 * A validated ruleset document plus its optional hook installer. Immutable.
 */
export class RulesetDefinition {
  /** @type {string} */
  #id;
  /** @type {string} */
  #name;
  /** @type {string} */
  #version;
  /** @type {string} */
  #license;
  /** @type {string | null} */
  #extends;
  /** @type {UnitTemplate} */
  #template;
  /** @type {Installer | null} */
  #install;
  /** @type {Map<string, Record<string, any>>} */
  #units;

  /**
   * @param {any} data The ruleset document (a JSON object).
   * @param {Installer | null} [install] Adds the ruleset's hooks to a unit's pipelines.
   * @throws {SpecError} `invalid_definition` (subject: the ruleset's id), or a
   *   template error with its own subject.
   * @throws {TypeError} If install is given and is not a function.
   */
  constructor(data, install = null) {
    const rawId = isObject(data) ? data.id : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof rawId === "string" ? rawId : null);
    if (!isObject(data) || hasUnknownKeys(data, FIELDS) || !isRulesetId(rawId)) {
      throw invalid;
    }
    if (!["name", "version", "license"].every((field) => has(data, field) && typeof data[field] === "string")) {
      throw invalid;
    }
    const parent = has(data, "extends") ? data.extends : null;
    if (parent !== null && !isRulesetId(parent)) {
      throw invalid;
    }
    const units = has(data, "units") ? data.units : {};
    if (
      !isObject(units) ||
      !Object.entries(units).every(([key, value]) => isName(key) && isObject(value) && !has(value, "id"))
    ) {
      throw invalid;
    }
    if (install !== null && install !== undefined && typeof install !== "function") {
      throw new TypeError("install must be a function");
    }
    /** @type {Record<string, any>} */
    const template = {};
    for (const field of TEMPLATE_FIELDS) {
      if (has(data, field)) {
        template[field] = data[field];
      }
    }
    this.#template = UnitTemplate.fromJSON(template, { partial: true });
    this.#units = sortedUnits(units);
    this.#id = rawId;
    this.#name = data.name;
    this.#version = data.version;
    this.#license = data.license;
    this.#extends = parent;
    this.#install = install ?? null;
    Object.freeze(this);
  }

  /** The ruleset's id. */
  get id() {
    return this.#id;
  }

  /** Display name. */
  get name() {
    return this.#name;
  }

  /** The ruleset's own version, for display. */
  get version() {
    return this.#version;
  }

  /** SPDX identifier of the content's license. */
  get license() {
    return this.#license;
  }

  /** The id of the ruleset this one builds on, or null. */
  get extends() {
    return this.#extends;
  }

  /** The ruleset's own unit template entries. */
  get template() {
    return this.#template;
  }

  /** The hook installer, or null. */
  get install() {
    return this.#install;
  }

  /**
   * Ready-made unit data by name, in name order (not yet validated); a copy.
   * @returns {Map<string, Record<string, any>>}
   */
  get units() {
    return sortedUnits(this.#units);
  }

  /** The document, with the template in normalized form. */
  toJSON() {
    return {
      id: this.#id,
      name: this.#name,
      version: this.#version,
      license: this.#license,
      extends: this.#extends,
      ...this.#template.toJSON(),
      units: Object.fromEntries(this.#units),
    };
  }
}

/**
 * A composition of rulesets in use: merged template, pipelines, and
 * ready-made units.
 *
 * @example
 * const ruleset = defaultRegistry().compose("core");
 * ruleset.components; // ["core"]
 */
export class Ruleset {
  /** @type {readonly string[]} */
  #components;
  /** @type {UnitTemplate} */
  #template;
  /** @type {Installer[]} */
  #installers;
  /** @type {Map<string, Record<string, any>>} */
  #units;

  /**
   * @param {Iterable<RulesetDefinition>} components In composition order.
   * @throws {SpecError} If the merged template is invalid.
   */
  constructor(components) {
    const definitions = [...components];
    /** @type {Record<string, any>} */
    const merged = { stats: {}, resources: {}, checks: {}, actions: {}, conditions: {}, damage: null };
    /** @type {Map<string, Record<string, any>>} */
    const units = new Map();
    for (const definition of definitions) {
      /** @type {Record<string, any>} */
      const data = definition.template.toJSON();
      for (const field of MAP_FIELDS) {
        Object.assign(merged[field], data[field]);
      }
      merged.damage = data.damage ?? merged.damage;
      for (const [key, value] of definition.units) {
        units.set(key, value);
      }
    }
    this.#components = Object.freeze(definitions.map((d) => d.id));
    this.#template = UnitTemplate.fromJSON(merged);
    this.#installers = definitions.flatMap((d) => (d.install === null ? [] : [d.install]));
    this.#units = sortedUnits(units);
    Object.freeze(this);
  }

  /**
   * The component ruleset ids, in composition order.
   * @returns {readonly string[]}
   */
  get components() {
    return this.#components;
  }

  /** The merged unit template. */
  get template() {
    return this.#template;
  }

  /**
   * Ready-made unit data by name, in name order; a copy.
   * @returns {Map<string, Record<string, any>>}
   */
  get units() {
    return sortedUnits(this.#units);
  }

  /**
   * New pipelines with every component's hooks, in composition order.
   * @returns {Pipelines}
   */
  pipelines() {
    const pipelines = new Pipelines();
    for (const install of this.#installers) {
      install(pipelines);
    }
    return pipelines;
  }

  /**
   * Create a unit from serialized data with this ruleset's template and new pipelines.
   * @param {any} data
   * @returns {Unit}
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  createUnit(data) {
    return Unit.fromJSON(data, this.#template, this.pipelines());
  }

  /**
   * Create a unit with the given id from the ready-made unit called name.
   * @param {string} name
   * @param {string} id
   * @returns {Unit}
   * @throws {SpecError} `unknown_unit` (subject: name), or a unit validation error.
   */
  unit(name, id) {
    const data = this.#units.get(name);
    if (data === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_UNIT, null, undefined, name);
    }
    return this.createUnit({ ...data, id });
  }
}

/**
 * Ruleset definitions by id. Mutable; see `defaultRegistry` for the bundled
 * rulesets.
 */
export class Registry {
  /** @type {Map<string, RulesetDefinition>} */
  #definitions = new Map();

  /**
   * Validate and add a ruleset.
   * @param {any} data A ruleset document or a {@link RulesetDefinition}.
   * @param {Installer | null} [install] Ignored when data is a definition.
   * @returns {RulesetDefinition}
   * @throws {SpecError} A document error, or `invalid_definition` if the id
   *   is already registered.
   */
  register(data, install = null) {
    const definition = data instanceof RulesetDefinition ? data : new RulesetDefinition(data, install);
    if (this.#definitions.has(definition.id)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, definition.id);
    }
    this.#definitions.set(definition.id, definition);
    return definition;
  }

  /**
   * The definition registered under id, or null.
   * @param {string} id
   * @returns {RulesetDefinition | null}
   */
  get(id) {
    return this.#definitions.get(id) ?? null;
  }

  /**
   * Registered ids, in registration order.
   * @returns {string[]}
   */
  ids() {
    return [...this.#definitions.keys()];
  }

  /**
   * Whether id is registered.
   * @param {string} id
   * @returns {boolean}
   */
  has(id) {
    return this.#definitions.has(id);
  }

  /**
   * Compose base with overlays.
   * @param {string} base
   * @param {Iterable<string>} [overlays]
   * @returns {Ruleset}
   * @throws {SpecError} `unknown_ruleset` or `circular_dependency`, or a
   *   merged template error.
   */
  compose(base, overlays = []) {
    /** @type {string[]} */
    const order = [];
    for (const start of [base, ...overlays]) {
      for (const id of this.#chain(start)) {
        if (!order.includes(id)) {
          order.push(id);
        }
      }
    }
    return new Ruleset(order.map((id) => /** @type {RulesetDefinition} */ (this.#definitions.get(id))));
  }

  /**
   * Compose the ruleset a configuration selects.
   * @param {Config | Record<string, any>} config
   * @returns {Ruleset}
   * @throws {SpecError} A configuration or composition error.
   */
  load(config) {
    const resolved = config instanceof Config ? config : Config.fromJSON(config);
    return this.compose(resolved.ruleset, resolved.overlays);
  }

  /**
   * The ancestors of start through `extends`, root first, then start.
   * @param {string} start
   * @returns {string[]}
   */
  #chain(start) {
    /** @type {string[]} */
    const seen = [];
    /** @type {string | null} */
    let current = start;
    while (current !== null) {
      const definition = this.#definitions.get(current);
      if (definition === undefined) {
        throw new SpecError(ErrorCode.UNKNOWN_RULESET, null, undefined, current);
      }
      if (seen.includes(current)) {
        throw new SpecError(ErrorCode.CIRCULAR_DEPENDENCY, null, undefined, current);
      }
      seen.push(current);
      current = definition.extends;
    }
    return seen.reverse();
  }
}
