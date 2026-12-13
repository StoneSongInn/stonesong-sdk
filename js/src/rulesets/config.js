// @ts-check
/**
 * Ruleset configuration. See "Configuration" in spec/rulesets.md.
 *
 * The core does not read the host environment or files: callers pass the
 * value of {@link ENVIRONMENT_VARIABLE} and the text of {@link CONFIG_FILE}
 * to {@link resolveConfig}.
 *
 * @module stonesong-sdk/rulesets/config
 */
import { has, hasUnknownKeys, isObject } from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";

/** The environment variable that names the ruleset, when set and non-empty. */
export const ENVIRONMENT_VARIABLE = "STONESONG_SDK_RULESET";

/** The configuration file name, read from the current directory. */
export const CONFIG_FILE = "stonesong-sdk.json";

const ID = /^[a-z][a-z0-9_]*$/;
const FIELDS = new Set(["ruleset", "overlays"]);

/**
 * Whether value is a valid ruleset id.
 * @param {unknown} value
 * @returns {value is string}
 */
export function isRulesetId(value) {
  return typeof value === "string" && ID.test(value);
}

function invalid() {
  return new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, "config");
}

/** Selects a composition: a base ruleset and overlays. Immutable. */
export class Config {
  /**
   * @param {string} ruleset A ruleset id.
   * @param {readonly string[]} [overlays] An array of ruleset ids.
   * @throws {SpecError} `invalid_definition` (subject: `config`).
   */
  constructor(ruleset, overlays = []) {
    if (!isRulesetId(ruleset) || !Array.isArray(overlays) || !overlays.every(isRulesetId)) {
      throw invalid();
    }
    /** @type {string} */
    this.ruleset = ruleset;
    /** @type {readonly string[]} */
    this.overlays = Object.freeze([...overlays]);
    Object.freeze(this);
  }

  /**
   * Create a configuration from its serialized form.
   * @param {any} data
   * @returns {Config}
   * @throws {SpecError} `invalid_definition` (subject: `config`).
   */
  static fromJSON(data) {
    if (!isObject(data) || hasUnknownKeys(data, FIELDS) || !has(data, "ruleset")) {
      throw invalid();
    }
    const overlays = has(data, "overlays") ? data.overlays : [];
    if (!Array.isArray(overlays)) {
      throw invalid();
    }
    return new Config(data.ruleset, overlays);
  }

  /** The serialized form. */
  toJSON() {
    return { ruleset: this.ruleset, overlays: [...this.overlays] };
  }
}

const DEFAULT = new Config("core");

/**
 * The effective configuration from the first source present. Sources after
 * it are not read.
 *
 * @param {object} [sources]
 * @param {Config | Record<string, any> | null} [sources.explicit] A configuration passed explicitly.
 * @param {string | null} [sources.environment] The value of `STONESONG_SDK_RULESET`; empty means unset.
 * @param {string | null} [sources.file] The text of `stonesong-sdk.json`.
 * @returns {Config}
 * @throws {SpecError} `invalid_definition` (subject: `config`).
 */
export function resolveConfig({ explicit = null, environment = null, file = null } = {}) {
  if (explicit !== null && explicit !== undefined) {
    return explicit instanceof Config ? explicit : Config.fromJSON(explicit);
  }
  if (environment) {
    return new Config(environment);
  }
  if (file !== null && file !== undefined) {
    if (typeof file !== "string") {
      throw new TypeError("file must be a string");
    }
    let data;
    try {
      data = JSON.parse(file);
    } catch {
      throw invalid();
    }
    return Config.fromJSON(data);
  }
  return DEFAULT;
}
