// @ts-check
/**
 * Ruleset documents, compositions, and registries. See spec/rulesets.md.
 * @module tabletopsdk/rulesets/documents
 */
import { Pipeline } from "../engine/index.js";
import { has, hasUnknownKeys, isObject } from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";
import { Unit, UnitTemplate } from "../units/index.js";
import { Config, isRulesetId } from "./config.js";

/** @typedef {(pipeline: Pipeline) => void} Installer Adds a ruleset's hooks to a pipeline. */

const TEMPLATE_FIELDS = Object.freeze(["stats", "resources", "checks"]);
const FIELDS = new Set(["id", "name", "version", "license", "extends", ...TEMPLATE_FIELDS]);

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

  /**
   * @param {any} data The ruleset document (a JSON object).
   * @param {Installer | null} [install] Adds the ruleset's hooks to a pipeline.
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
    this.#template = UnitTemplate.fromJSON(template);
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

  /** The document, with the template in normalized form. */
  toJSON() {
    return {
      id: this.#id,
      name: this.#name,
      version: this.#version,
      license: this.#license,
      extends: this.#extends,
      ...this.#template.toJSON(),
    };
  }
}

/**
 * A composition of rulesets in use: merged template and pipeline.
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

  /**
   * @param {Iterable<RulesetDefinition>} components In composition order.
   * @throws {SpecError} If the merged template is invalid.
   */
  constructor(components) {
    const definitions = [...components];
    /** @type {Record<string, Record<string, any>>} */
    const merged = { stats: {}, resources: {}, checks: {} };
    for (const definition of definitions) {
      for (const [field, entries] of Object.entries(definition.template.toJSON())) {
        Object.assign(merged[field], entries);
      }
    }
    this.#components = Object.freeze(definitions.map((d) => d.id));
    this.#template = UnitTemplate.fromJSON(merged);
    this.#installers = definitions.flatMap((d) => (d.install === null ? [] : [d.install]));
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
   * A new pipeline with every component's hooks, in composition order.
   * @returns {Pipeline}
   */
  pipeline() {
    const pipeline = new Pipeline();
    for (const install of this.#installers) {
      install(pipeline);
    }
    return pipeline;
  }

  /**
   * Create a unit from serialized data with this ruleset's template and a new pipeline.
   * @param {any} data
   * @returns {Unit}
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  createUnit(data) {
    return Unit.fromJSON(data, this.#template, this.pipeline());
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
