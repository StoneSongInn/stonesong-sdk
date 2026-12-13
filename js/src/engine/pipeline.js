// @ts-check
/**
 * The check resolution pipeline. See "Resolution pipeline" in spec/engine.md.
 * @module tabletopsdk/engine/pipeline
 */
import { Expression } from "../dice/expression.js";
import { ErrorCode, SpecError } from "../errors.js";
import { SystemRandom } from "../rng/source.js";
import { CheckResult, compare } from "./checks.js";
import { byCode, evaluateDiceFree, noNegativeZero, requireNoDice } from "./common.js";
import { allowsDiceInChecks, applyOperation, Operation, select } from "./modifiers.js";

/** @typedef {import("./checks.js").CheckRequest} CheckRequest */
/** @typedef {import("./modifiers.js").Modifier} Modifier */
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

/** The stages, in the order they run. @type {readonly string[]} */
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
    /** Tags added by hooks; sorted into the result. @type {Set<string>} */
    this.tags = new Set();
    /** @type {CheckResult | null} */
    this.result = null;
  }
}

/** @typedef {(resolution: Resolution) => void} Hook */

/** The request was validated when created; nothing to do by default. @type {Hook} */
function defaultBuild() {}

/** @type {Hook} */
function defaultModify(resolution) {
  const request = resolution.request;
  const target = request.target;
  const matching = request.modifiers.filter((m) => m.matches(target));
  for (const modifier of matching) {
    if (!allowsDiceInChecks(modifier.operation)) {
      requireNoDice(modifier.value, modifier.id);
    }
  }
  [resolution.effective, resolution.suppressed] = select(matching);
  const chosen = resolution.effective.find((m) => m.operation === Operation.SET);
  resolution.baseExpression = chosen ? chosen.value.text : request.roll.text;
}

/** @type {Hook} */
function defaultRoll(resolution) {
  const adds = resolution.effective
    .filter((m) => m.operation === Operation.ADD)
    .map((m) => ` + (${m.value.text})`)
    .join("");
  resolution.expression = `(${resolution.baseExpression})${adds}`;
  try {
    resolution.roll = Expression.parse(resolution.expression).evaluate(resolution.rng, resolution.request.variables);
  } catch (error) {
    throw error instanceof SpecError ? error.withSubject(resolution.request.name) : error;
  }
  resolution.total = resolution.roll.total;
}

/** @type {Hook} */
function defaultEvaluate(resolution) {
  const request = resolution.request;
  let total = resolution.total;
  for (const modifier of resolution.effective) {
    if (!allowsDiceInChecks(modifier.operation)) {
      const amount = evaluateDiceFree(modifier.value, request.variables, modifier.id);
      total = applyOperation(total, modifier, amount);
    }
  }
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

/** @type {ReadonlyMap<string, Hook>} */
const DEFAULTS = new Map([
  [Stage.BUILD, defaultBuild],
  [Stage.MODIFY, defaultModify],
  [Stage.ROLL, defaultRoll],
  [Stage.EVALUATE, defaultEvaluate],
  [Stage.FINALIZE, defaultFinalize],
]);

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
 */
export class Pipeline {
  /** @type {Map<string, {order: number, hook: Hook}[]>} */
  #hooks = new Map(STAGES.map((stage) => [stage, []]));

  constructor() {
    for (const [stage, hook] of DEFAULTS) {
      this.addHook(stage, hook);
    }
  }

  /**
   * Register hook to run during stage.
   * @param {StageName} stage A value of {@link Stage}.
   * @param {Hook} hook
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
   * @param {StageName} stage
   * @returns {Hook[]}
   */
  hooks(stage) {
    return this.#entries(stage).map((entry) => entry.hook);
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
    for (const stage of STAGES) {
      for (const { hook } of [...this.#entries(stage)]) {
        hook(resolution);
      }
    }
    if (resolution.result === null) {
      throw new Error("the finalize stage did not produce a result");
    }
    return resolution.result;
  }

  /** @param {StageName} stage */
  #entries(stage) {
    const entries = this.#hooks.get(stage);
    if (entries === undefined) {
      throw new TypeError(`unknown stage ${JSON.stringify(stage)}`);
    }
    return entries;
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
