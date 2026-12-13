// @ts-check
/**
 * Damage rolls and the damage pipeline. See "Damage" in spec/engine.md.
 * @module stonesong-sdk/engine/damage
 */
import { ErrorCode, SpecError } from "../errors.js";
import { SystemRandom } from "../rng/source.js";
import { byCode, has, hasUnknownKeys, isName, isObject, isSafeInt, noNegativeZero, parse, tagList } from "./common.js";
import { Modifier, Target } from "./modifiers.js";
import {
  STAGES,
  Stage,
  StagedPipeline,
  applyAfterRoll,
  combinedExpression,
  rollExpression,
  selectForRoll,
} from "./pipeline.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("../dice/result.js").RollResult} RollResult */
/** @typedef {import("../rng/source.js").RandomSource} RandomSource */

const FIELDS = new Set(["name", "tags", "parts", "modifiers", "variables"]);
const PART_FIELDS = new Set(["type", "roll", "tags"]);

/**
 * Return tags as a sorted array of distinct names, or null if they are not
 * an array or Set of names.
 * @param {unknown} tags
 * @returns {string[] | null}
 */
function tagNames(tags) {
  const list = tagList(tags);
  if (list === null || !list.every(isName)) {
    return null;
  }
  return [...new Set(/** @type {string[]} */ (list))].sort(byCode);
}

/**
 * One typed part of a damage roll: a type, a roll, and optional tags.
 * Immutable; validated when a {@link DamageRequest} is created.
 */
export class DamagePart {
  /**
   * @param {string} type A damage type: a name without dots.
   * @param {string} roll Expression text.
   * @param {Iterable<string>} [tags] Stored sorted and distinct.
   */
  constructor(type, roll, tags = []) {
    /** @type {string} */
    this.type = type;
    /** @type {string} */
    this.roll = roll;
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(tags)].sort(byCode));
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { type: this.type, roll: this.roll, tags: [...this.tags] };
  }
}

/**
 * Check one part of a request.
 * @param {unknown} part A {@link DamagePart} or its serialized form.
 * @param {SpecError} invalid
 * @returns {DamagePart}
 */
function checkPart(part, invalid) {
  let tags;
  let type;
  let roll;
  if (part instanceof DamagePart) {
    tags = tagNames(part.tags);
    type = part.type;
    roll = part.roll;
  } else if (isObject(part)) {
    if (hasUnknownKeys(part, PART_FIELDS)) {
      throw invalid;
    }
    tags = tagNames(has(part, "tags") ? part.tags : []);
    type = part.type;
    roll = part.roll;
  } else {
    throw invalid;
  }
  if (!isName(type) || type.includes(".") || typeof roll !== "string" || tags === null) {
    throw invalid;
  }
  return new DamagePart(type, roll, tags);
}

/**
 * A request to roll damage. Validated on creation.
 *
 * Mutable so that `build` hooks can adjust it; assigning an invalid value is
 * not re-validated. `tags` is a Set, `variables` a Map, and `rolls` holds each
 * part's parsed roll.
 *
 * @example
 * const request = new DamageRequest({ name: "scimitar", parts: [new DamagePart("slashing", "1d6 + 2")] });
 * resolveDamage(request, new Xoshiro128StarStar(42)).total; // 7
 */
export class DamageRequest {
  /**
   * @param {object} options
   * @param {string} options.name Name of the damage roll, for display.
   * @param {readonly (DamagePart | Record<string, any>)[]} options.parts At least
   *   one part: a {@link DamagePart} or its serialized form.
   * @param {Iterable<string>} [options.tags] An array or Set of names.
   * @param {Iterable<Modifier>} [options.modifiers] Candidate modifiers.
   * @param {Map<string, number> | Record<string, number>} [options.variables]
   * @throws {SpecError} `invalid_definition`, `invalid_variable`, or the parse
   *   error of a part's roll, with the request's name as subject.
   */
  constructor({ name, parts, tags = [], modifiers = [], variables = {} }) {
    const subject = isName(name) ? name : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, subject);
    if (subject === null) {
      throw invalid;
    }
    const tagSet = tagNames(tags);
    if (tagSet === null) {
      throw invalid;
    }
    if (!Array.isArray(parts) || parts.length === 0) {
      throw invalid;
    }
    const checked = parts.map((part) => checkPart(part, invalid));
    const rolls = checked.map((part) => parse(part.roll, subject, invalid));
    const entries = variables instanceof Map ? [...variables] : Object.entries(variables ?? {});
    /** @type {Map<string, number>} */
    const values = new Map();
    for (const [key, value] of entries) {
      if (!isSafeInt(value)) {
        throw new SpecError(ErrorCode.INVALID_VARIABLE, null, undefined, subject);
      }
      values.set(key, noNegativeZero(value));
    }
    /** @type {string} */
    this.name = subject;
    /** @type {Set<string>} */
    this.tags = new Set(tagSet);
    /** @type {DamagePart[]} */
    this.parts = checked;
    /** @type {Expression[]} */
    this.rolls = rolls;
    /** @type {Modifier[]} */
    this.modifiers = [...modifiers];
    /** @type {Map<string, number>} */
    this.variables = values;
  }

  /**
   * Create a request from its serialized form, rejecting unknown fields.
   * @param {any} data
   * @returns {DamageRequest}
   * @throws {SpecError} `invalid_definition`, `invalid_modifier`,
   *   `invalid_variable`, or a parse error.
   */
  static fromJSON(data) {
    const name = isObject(data) ? data.name : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, isName(name) ? name : null);
    if (!isObject(data) || !isName(name) || hasUnknownKeys(data, FIELDS)) {
      throw invalid;
    }
    const variables = has(data, "variables") ? data.variables : {};
    const modifiers = has(data, "modifiers") ? data.modifiers : [];
    const parts = data.parts;
    if (!isObject(variables) || !Array.isArray(modifiers) || !Array.isArray(parts)) {
      throw invalid;
    }
    // Modifiers are validated before the rest of the request, as in the
    // other implementations.
    const parsed = modifiers.map((m) => Modifier.fromJSON(m));
    return new DamageRequest({
      name,
      parts,
      tags: has(data, "tags") ? data.tags : [],
      modifiers: parsed,
      variables,
    });
  }
}

/**
 * The mutable state of one damage part. `expression` is the combined
 * expression, built in `modify`; hooks there may replace it.
 */
export class PartResolution {
  /** @param {DamagePart} part */
  constructor(part) {
    /** @type {DamagePart} */
    this.part = part;
    /** Effective modifiers, in application order. @type {Modifier[]} */
    this.effective = [];
    /** Suppressed modifiers, in listed order. @type {Modifier[]} */
    this.suppressed = [];
    /** The roll, or the winning `set` modifier's value. @type {string} */
    this.baseExpression = "";
    /** The combined expression. @type {string} */
    this.expression = "";
    /** @type {RollResult | null} */
    this.roll = null;
    /** @type {number} */
    this.amount = 0;
  }
}

/** The outcome of one damage part. Immutable. */
export class DamagePartResult {
  /**
   * @param {object} fields
   * @param {string} fields.type
   * @param {string} fields.expression The combined expression.
   * @param {RollResult} fields.roll
   * @param {number} fields.amount
   * @param {readonly string[]} fields.applied
   * @param {readonly string[]} fields.suppressed
   */
  constructor({ type, expression, roll, amount, applied, suppressed }) {
    this.type = type;
    this.expression = expression;
    this.roll = roll;
    this.amount = amount;
    this.applied = Object.freeze([...applied]);
    this.suppressed = Object.freeze([...suppressed]);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/engine.md. */
  toJSON() {
    return {
      type: this.type,
      expression: this.expression,
      roll: this.roll.toJSON(),
      amount: this.amount,
      applied: [...this.applied],
      suppressed: [...this.suppressed],
    };
  }
}

/** The outcome of a damage roll. Immutable. */
export class DamageResult {
  /**
   * @param {object} fields
   * @param {string} fields.name
   * @param {readonly DamagePartResult[]} fields.parts
   * @param {number} fields.total
   * @param {readonly string[]} fields.tags Sorted.
   */
  constructor({ name, parts, total, tags }) {
    this.name = name;
    this.parts = Object.freeze([...parts]);
    this.total = total;
    this.tags = Object.freeze([...tags]);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/engine.md. */
  toJSON() {
    return { name: this.name, parts: this.parts.map((p) => p.toJSON()), total: this.total, tags: [...this.tags] };
  }
}

/**
 * The mutable state of one damage roll passing through a pipeline. `tags`
 * starts as the request's tags. Hooks that roll dice must use
 * {@link DamageResolution#rng}.
 */
export class DamageResolution {
  /**
   * @param {DamageRequest} request
   * @param {RandomSource} rng
   */
  constructor(request, rng) {
    /** @type {DamageRequest} */
    this.request = request;
    /** @type {RandomSource} */
    this.rng = rng;
    /** One per part, built in `modify`. @type {PartResolution[]} */
    this.parts = [];
    /** @type {Set<string>} */
    this.tags = new Set(request.tags);
    /** @type {number} */
    this.total = 0;
    /** @type {DamageResult | null} */
    this.result = null;
  }
}

/** @typedef {(resolution: DamageResolution) => void} DamageHook */

/** Nothing to do by default. @type {DamageHook} */
function defaultBuild() {}

/** @type {DamageHook} */
function defaultModify(resolution) {
  const request = resolution.request;
  resolution.parts = [];
  for (const part of request.parts) {
    const state = new PartResolution(part);
    const target = new Target(`damage.${part.type}`, [...request.tags, ...part.tags]);
    [state.effective, state.suppressed, state.baseExpression] = selectForRoll(
      target,
      request.modifiers,
      part.roll,
      resolution.tags,
    );
    state.expression = combinedExpression(state.baseExpression, state.effective);
    resolution.parts.push(state);
  }
}

/** @type {DamageHook} */
function defaultRoll(resolution) {
  const request = resolution.request;
  for (const state of resolution.parts) {
    state.roll = rollExpression(state.expression, resolution.rng, request.variables, request.name);
    state.amount = state.roll.total;
  }
}

/** @type {DamageHook} */
function defaultEvaluate(resolution) {
  const request = resolution.request;
  let total = 0;
  for (const state of resolution.parts) {
    state.amount = noNegativeZero(Math.max(0, applyAfterRoll(state.amount, state.effective, request.variables)));
    total += state.amount;
  }
  if (!Number.isSafeInteger(total)) {
    throw new SpecError(ErrorCode.OVERFLOW, null, undefined, request.name);
  }
  resolution.total = total;
}

/** @type {DamageHook} */
function defaultFinalize(resolution) {
  const parts = resolution.parts.map((state) => {
    if (state.roll === null) {
      throw new Error("the roll stage did not roll every part");
    }
    return new DamagePartResult({
      type: state.part.type,
      expression: state.expression,
      roll: state.roll,
      amount: state.amount,
      applied: state.effective.map((m) => m.id),
      suppressed: state.suppressed.map((m) => m.id),
    });
  });
  resolution.result = new DamageResult({
    name: resolution.request.name,
    parts,
    total: resolution.total,
    tags: [...resolution.tags].sort(byCode),
  });
}

/** @type {ReadonlyMap<import("./pipeline.js").StageName, DamageHook>} */
const DEFAULTS = new Map([
  [Stage.BUILD, defaultBuild],
  [Stage.MODIFY, defaultModify],
  [Stage.ROLL, defaultRoll],
  [Stage.EVALUATE, defaultEvaluate],
  [Stage.FINALIZE, defaultFinalize],
]);

/**
 * Resolves damage rolls through the same stages and hook rules as checks.
 *
 * @example
 * const pipeline = new DamagePipeline();
 * pipeline.addHook(Stage.MODIFY, (resolution) => { // a critical hit
 *   for (const part of resolution.parts) part.expression = Expression.parse(part.expression).scaleDice(2).text;
 * }, 100);
 *
 * @extends {StagedPipeline<DamageResolution, import("./pipeline.js").StageName>}
 */
export class DamagePipeline extends StagedPipeline {
  constructor() {
    super(STAGES, DEFAULTS);
  }

  /**
   * Run request through every stage and return the damage result. A hook
   * that throws stops resolution.
   *
   * @param {DamageRequest} request
   * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
   * @returns {DamageResult}
   */
  resolve(request, rng) {
    const resolution = new DamageResolution(request, rng ?? new SystemRandom());
    this.runStages(resolution);
    if (resolution.result === null) {
      throw new Error("the finalize stage did not produce a result");
    }
    return resolution.result;
  }
}

/**
 * Resolve request with the default damage pipeline.
 * @param {DamageRequest} request
 * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
 * @returns {DamageResult}
 */
export function resolveDamage(request, rng) {
  return new DamagePipeline().resolve(request, rng);
}
