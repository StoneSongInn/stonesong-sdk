// @ts-check
/**
 * The check resolution pipeline and the helpers shared with the damage
 * pipeline. See "Resolution pipeline" in spec/engine.md.
 * @module stonesong-sdk/engine/pipeline
 */
import { Expression } from "../dice/expression.js";
import { ErrorCode, SpecError } from "../errors.js";
import { SystemRandom } from "../rng/source.js";
import { CheckResult, compare } from "./checks.js";
import { byCode, evaluateDiceFree, noNegativeZero, requireNoDice } from "./common.js";
import { allowsDiceInChecks, applyOperation, Operation, select } from "./modifiers.js";

/** @typedef {import("./checks.js").CheckRequest} CheckRequest */
/** @typedef {import("./modifiers.js").Modifier} Modifier */
/** @typedef {import("./modifiers.js").Target} Target */
/** @typedef {import("../dice/result.js").RollResult} RollResult */
/** @typedef {import("../rng/source.js").RandomSource} RandomSource */

/** Pipeline stages, in the order they run. */
export const Stage = Object.freeze({
  BUILD: "build",
  MODIFY: "modify",
  ROLL: "roll",
  EVALUATE: "evaluate",
  FINALIZE: "finalize",
});

/** @typedef {typeof Stage[keyof typeof Stage]} StageName One of the {@link Stage} values. */

/** The stages, in the order they run. @type {readonly StageName[]} */
export const STAGES = Object.freeze(Object.values(Stage));

/**
 * The mutable state of one check passing through a pipeline.
 *
 * Each stage owns some fields (see spec/engine.md); hooks should change only
 * what their stage owns. Hooks that roll dice must use {@link Resolution#rng}.
 */
export class Resolution {
  /**
   * @param {CheckRequest} request
   * @param {RandomSource} rng
   */
  constructor(request, rng) {
    /** @type {CheckRequest} */
    this.request = request;
    /** @type {RandomSource} */
    this.rng = rng;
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
    this.total = 0;
    /** @type {boolean | null} */
    this.success = null;
    /** @type {number | null} */
    this.margin = null;
    /** Tags added by effective `tag` modifiers and hooks; sorted into the result. @type {Set<string>} */
    this.tags = new Set();
    /** @type {CheckResult | null} */
    this.result = null;
  }
}

/** @typedef {(resolution: Resolution) => void} Hook */

/** The request was validated when created; nothing to do by default. @type {Hook} */
function defaultBuild() {}

/**
 * The shared `modify` step of checks and damage parts.
 *
 * Reports dice where they are not allowed, applies groups, adds the values of
 * effective `tag` modifiers to tags, and returns the effective and suppressed
 * modifiers and the base expression text.
 *
 * @param {Target} target
 * @param {Iterable<Modifier>} modifiers
 * @param {string} roll The base roll text, used unless a `set` modifier wins.
 * @param {Set<string>} tags Receives the values of effective `tag` modifiers.
 * @returns {[Modifier[], Modifier[], string]}
 */
export function selectForRoll(target, modifiers, roll, tags) {
  const matching = [...modifiers].filter((m) => m.matches(target));
  for (const modifier of matching) {
    if (modifier.value !== null && !allowsDiceInChecks(modifier.operation)) {
      requireNoDice(modifier.value, modifier.id);
    }
  }
  const [effective, suppressed] = select(matching);
  for (const modifier of effective) {
    if (modifier.operation === Operation.TAG) {
      tags.add(modifier.text);
    }
  }
  const chosen = effective.find((m) => m.operation === Operation.SET);
  return [effective, suppressed, chosen ? chosen.text : roll];
}

/**
 * The base expression in parentheses, then ` + (value)` for each `add`.
 * @param {string} base
 * @param {Iterable<Modifier>} effective
 * @returns {string}
 */
export function combinedExpression(base, effective) {
  const adds = [...effective]
    .filter((m) => m.operation === Operation.ADD)
    .map((m) => ` + (${m.text})`)
    .join("");
  return `(${base})${adds}`;
}

/**
 * Evaluate text, attaching subject to errors.
 * @param {string} text
 * @param {RandomSource} rng
 * @param {Map<string, number> | Record<string, number>} variables
 * @param {string} subject
 * @returns {RollResult}
 */
export function rollExpression(text, rng, variables, subject) {
  try {
    return Expression.parse(text).evaluate(rng, variables);
  } catch (error) {
    throw error instanceof SpecError ? error.withSubject(subject) : error;
  }
}

/**
 * Apply the `multiply` through `maximum` phases to a rolled total.
 * @param {number} total
 * @param {Iterable<Modifier>} effective
 * @param {Map<string, number> | Record<string, number>} variables
 * @returns {number}
 */
export function applyAfterRoll(total, effective, variables) {
  for (const modifier of effective) {
    if (modifier.value !== null && !allowsDiceInChecks(modifier.operation)) {
      const amount = evaluateDiceFree(modifier.value, variables, modifier.id);
      total = applyOperation(total, modifier, amount);
    }
  }
  return total;
}

/** @type {Hook} */
function defaultModify(resolution) {
  const request = resolution.request;
  [resolution.effective, resolution.suppressed, resolution.baseExpression] = selectForRoll(
    request.target,
    request.modifiers,
    request.roll.text,
    resolution.tags,
  );
}

/** @type {Hook} */
function defaultRoll(resolution) {
  resolution.expression = combinedExpression(resolution.baseExpression, resolution.effective);
  const request = resolution.request;
  resolution.roll = rollExpression(resolution.expression, resolution.rng, request.variables, request.name);
  resolution.total = resolution.roll.total;
}

/** @type {Hook} */
function defaultEvaluate(resolution) {
  const request = resolution.request;
  const total = applyAfterRoll(resolution.total, resolution.effective, request.variables);
  resolution.total = total;
  if (request.targetNumber === null) {
    resolution.success = null;
    resolution.margin = null;
    return;
  }
  const margin = total - request.targetNumber;
  if (!Number.isSafeInteger(margin)) {
    throw new SpecError(ErrorCode.OVERFLOW, null, undefined, request.name);
  }
  resolution.success = compare(request.comparator, total, request.targetNumber);
  resolution.margin = noNegativeZero(margin);
}

/** @type {Hook} */
function defaultFinalize(resolution) {
  const request = resolution.request;
  if (resolution.roll === null) {
    throw new Error("the roll stage did not produce a roll");
  }
  resolution.result = new CheckResult({
    name: request.name,
    expression: resolution.expression,
    roll: resolution.roll,
    total: resolution.total,
    targetNumber: request.targetNumber,
    comparator: request.comparator,
    success: resolution.success,
    margin: resolution.margin,
    applied: resolution.effective.map((m) => m.id),
    suppressed: resolution.suppressed.map((m) => m.id),
    tags: [...resolution.tags].sort(byCode),
  });
}

/** @type {ReadonlyMap<StageName, Hook>} */
const DEFAULTS = new Map([
  [Stage.BUILD, defaultBuild],
  [Stage.MODIFY, defaultModify],
  [Stage.ROLL, defaultRoll],
  [Stage.EVALUATE, defaultEvaluate],
  [Stage.FINALIZE, defaultFinalize],
]);

/**
 * Ordered hooks per stage, shared by the check, damage, and intake pipelines.
 *
 * A new pipeline holds the default hook (order 0) for each stage that has
 * one. Hooks with a negative order run before it; positive, after it; equal
 * orders run in registration order.
 *
 * @template R The resolution type passed to hooks.
 * @template {string} [S=string] The stage names.
 */
export class StagedPipeline {
  /** @type {readonly S[]} */
  #stages;
  /** @type {Map<string, {order: number, hook: (resolution: R) => void}[]>} */
  #hooks;

  /**
   * @param {Iterable<S>} stages Stage names, in the order they run.
   * @param {Iterable<[S, (resolution: R) => void]>} defaults Default hooks by stage.
   */
  constructor(stages, defaults) {
    this.#stages = Object.freeze([...stages]);
    this.#hooks = new Map(this.#stages.map((stage) => [stage, []]));
    for (const [stage, hook] of defaults) {
      this.addHook(stage, hook);
    }
  }

  /**
   * Register hook to run during stage.
   * @param {S} stage One of this pipeline's stages.
   * @param {(resolution: R) => void} hook
   * @param {number} [order] An integer; lower runs first.
   * @throws {TypeError} For an unknown stage, a non-function hook, or a non-integer order.
   */
  addHook(stage, hook, order = 0) {
    if (!Number.isInteger(order)) {
      throw new TypeError("order must be an integer");
    }
    if (typeof hook !== "function") {
      throw new TypeError("hook must be a function");
    }
    const entries = this.#entries(stage);
    entries.push({ order, hook });
    // Array sort is stable, so equal orders keep registration order.
    entries.sort((a, b) => (a.order < b.order ? -1 : a.order > b.order ? 1 : 0));
  }

  /**
   * The hooks of stage, in the order they run.
   * @param {S} stage
   * @returns {((resolution: R) => void)[]}
   */
  hooks(stage) {
    return this.#entries(stage).map((entry) => entry.hook);
  }

  /**
   * Run every hook of every stage, in order, on resolution. For subclasses.
   * @protected
   * @param {R} resolution
   */
  runStages(resolution) {
    for (const stage of this.#stages) {
      for (const { hook } of [...this.#entries(stage)]) {
        hook(resolution);
      }
    }
  }

  /** @param {string} stage */
  #entries(stage) {
    const entries = this.#hooks.get(stage);
    if (entries === undefined) {
      throw new TypeError(`unknown stage ${JSON.stringify(stage)}`);
    }
    return entries;
  }
}

/**
 * Resolves checks through ordered stages of hooks.
 *
 * Each new pipeline holds the engine's default hook (order 0) for every
 * stage. Hooks with a negative order run before it; positive, after it;
 * equal orders run in registration order.
 *
 * @example
 * const pipeline = new Pipeline();
 * pipeline.addHook(Stage.EVALUATE, (resolution) => {
 *   if (resolution.roll?.dice[0]?.rolls[0].value === 20) resolution.tags.add("critical");
 * }, 1);
 * pipeline.resolve(new CheckRequest({ name: "attack", roll: "1d20" }), new Xoshiro128StarStar(42)).total; // 15
 *
 * @extends {StagedPipeline<Resolution, StageName>}
 */
export class Pipeline extends StagedPipeline {
  constructor() {
    super(STAGES, DEFAULTS);
  }

  /**
   * Run request through every stage and return the check result. A hook that
   * throws stops resolution.
   *
   * @param {CheckRequest} request
   * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
   * @returns {CheckResult}
   */
  resolve(request, rng) {
    const resolution = new Resolution(request, rng ?? new SystemRandom());
    this.runStages(resolution);
    if (resolution.result === null) {
      throw new Error("the finalize stage did not produce a result");
    }
    return resolution.result;
  }
}

/**
 * Resolve request with the default pipeline.
 * @param {CheckRequest} request
 * @param {RandomSource} [rng] Defaults to a new {@link SystemRandom}.
 * @returns {CheckResult}
 */
export function resolveCheck(request, rng) {
  return new Pipeline().resolve(request, rng);
}
