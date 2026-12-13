// @ts-check
/**
 * Taking damage, the intake pipeline, and the set of pipelines a unit uses.
 * See "Taking damage" and "Pipelines" in spec/units.md.
 * @module stonesong-sdk/units/intake
 */
import { DamagePipeline, Pipeline, StagedPipeline, Target } from "../engine/index.js";
import { byCode, has, isObject, isSafeInt, requireNoDice } from "../engine/common.js";
import { applyDiceFree, isNumeric, select } from "../engine/modifiers.js";
import { ErrorCode, SpecError } from "../errors.js";
import { SystemRandom } from "../rng/source.js";
import { isDamageType } from "./templates.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("../engine/resources.js").ResourceChange} ResourceChange */
/** @typedef {import("./unit.js").Unit} Unit */
/** @typedef {import("./unit.js").UnitResolution} UnitResolution */
/** @typedef {import("../engine/checks.js").CheckResult} CheckResult */
/** @typedef {import("../rng/source.js").RandomSource} RandomSource */

/** Intake pipeline stages, in the order they run. */
export const IntakeStage = Object.freeze({
  ADJUST: "adjust",
  APPLY: "apply",
});

/** @typedef {typeof IntakeStage[keyof typeof IntakeStage]} IntakeStageName One of the {@link IntakeStage} values. */

/** The intake stages, in the order they run. @type {readonly IntakeStageName[]} */
export const INTAKE_STAGES = Object.freeze(Object.values(IntakeStage));

/** An amount of damage of one type. Immutable. */
export class DamageInstance {
  /**
   * @param {string} type A damage type: a name without dots.
   * @param {number} amount A non-negative safe integer.
   */
  constructor(type, amount) {
    /** @type {string} */
    this.type = type;
    /** @type {number} */
    this.amount = amount;
    Object.freeze(this);
  }

  /**
   * Validate instances: an array of {@link DamageInstance} objects or plain
   * objects with exactly `type` and `amount`.
   * @param {unknown} instances
   * @returns {DamageInstance[]}
   * @throws {SpecError} `invalid_amount` (no subject).
   */
  static parseAll(instances) {
    if (!Array.isArray(instances)) {
      throw new SpecError(ErrorCode.INVALID_AMOUNT);
    }
    return instances.map((item) => {
      let type;
      let amount;
      if (item instanceof DamageInstance) {
        ({ type, amount } = item);
      } else if (isObject(item) && Object.keys(item).length === 2 && has(item, "type") && has(item, "amount")) {
        ({ type, amount } = item);
      } else {
        throw new SpecError(ErrorCode.INVALID_AMOUNT);
      }
      if (!isDamageType(type) || !isSafeInt(amount) || amount < 0) {
        throw new SpecError(ErrorCode.INVALID_AMOUNT);
      }
      return new DamageInstance(type, amount === 0 ? 0 : amount);
    });
  }
}

/** An instance and its amount after adjustment. Mutable during intake. */
export class InstanceResult {
  /**
   * @param {string} type
   * @param {number} amount The amount taken, before adjustment.
   * @param {number} adjusted The amount after adjustment.
   */
  constructor(type, amount, adjusted) {
    /** @type {string} */
    this.type = type;
    /** @type {number} */
    this.amount = amount;
    /** @type {number} */
    this.adjusted = adjusted;
  }

  /** The serialized form. */
  toJSON() {
    return { type: this.type, amount: this.amount, adjusted: this.adjusted };
  }
}

/** The change to one resource while taking damage. Immutable. */
export class ResourceSpend {
  /**
   * @param {string} resource
   * @param {ResourceChange} change
   */
  constructor(resource, change) {
    this.resource = resource;
    this.change = change;
    Object.freeze(this);
  }

  /** The serialized form: `resource` and the change's fields. */
  toJSON() {
    return { resource: this.resource, ...this.change.toJSON() };
  }
}

/** The outcome of taking damage. Immutable. */
export class IntakeResult {
  /**
   * @param {object} fields
   * @param {readonly InstanceResult[]} fields.instances
   * @param {number} fields.total The sum of adjusted amounts.
   * @param {readonly ResourceSpend[]} fields.changes
   * @param {readonly string[]} fields.tags Sorted.
   * @param {readonly CheckResult[]} [fields.checks] Check results hooks made, in order.
   */
  constructor({ instances, total, changes, tags, checks = [] }) {
    this.instances = Object.freeze(instances.map((i) => Object.freeze(new InstanceResult(i.type, i.amount, i.adjusted))));
    this.total = total;
    this.changes = Object.freeze([...changes]);
    this.tags = Object.freeze([...tags]);
    this.checks = Object.freeze([...checks]);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/units.md. */
  toJSON() {
    return {
      instances: this.instances.map((i) => i.toJSON()),
      total: this.total,
      changes: this.changes.map((c) => c.toJSON()),
      tags: [...this.tags],
      checks: this.checks.map((c) => c.toJSON()),
    };
  }
}

/**
 * The mutable state of damage passing through a unit's intake pipeline.
 *
 * `resolution` is the unit's resolution before the damage; `instances` starts
 * with each amount unadjusted. `adjust` hooks change `instances[i].adjusted`;
 * `apply` hooks read `total` and `changes` (a hook that changes a resource
 * replaces its entry). `requestTags` describe the damage; hooks that make
 * checks use `rng` and append the results to `checks`.
 */
export class IntakeResolution {
  /**
   * @param {Unit} unit
   * @param {UnitResolution} resolution
   * @param {InstanceResult[]} instances
   * @param {object} [options]
   * @param {Iterable<string>} [options.requestTags] The damage's tags.
   * @param {RandomSource} [options.rng] For rolls hooks make; default a new SystemRandom.
   */
  constructor(unit, resolution, instances, { requestTags = [], rng } = {}) {
    /** @type {Unit} */
    this.unit = unit;
    /** @type {UnitResolution} */
    this.resolution = resolution;
    /** @type {InstanceResult[]} */
    this.instances = instances;
    /** @type {number} */
    this.total = 0;
    /** @type {ResourceSpend[]} */
    this.changes = [];
    /** Tags added by hooks; sorted into the result. @type {Set<string>} */
    this.tags = new Set();
    /** The damage's tags, sorted and distinct. @type {readonly string[]} */
    this.requestTags = Object.freeze([...new Set(requestTags)].sort(byCode));
    /** @type {RandomSource} */
    this.rng = rng ?? new SystemRandom();
    /** Check results hooks made, in order. @type {CheckResult[]} */
    this.checks = [];
    /** @type {IntakeResult | null} */
    this.result = null;
  }
}

/** @typedef {(resolution: IntakeResolution) => void} IntakeHook */

/** @type {IntakeHook} */
function defaultAdjust(resolution) {
  const unit = resolution.unit;
  /** @type {Map<string, number>} */
  const variables = new Map([...resolution.resolution.stats].map(([name, outcome]) => [name, outcome.value]));
  const modifiers = unit.effectiveModifiers().filter((m) => isNumeric(m.operation));
  for (const instance of resolution.instances) {
    const target = new Target(`damage_taken.${instance.type}`, ["damage_taken"]);
    const matching = modifiers.filter((m) => m.matches(target));
    for (const modifier of matching) {
      requireNoDice(/** @type {Expression} */ (modifier.value), modifier.id);
    }
    const [effective] = select(matching);
    instance.adjusted = Math.max(0, applyDiceFree(instance.adjusted, effective, variables));
  }
}

/** @type {IntakeHook} */
function defaultApply(resolution) {
  const unit = resolution.unit;
  const total = resolution.instances.reduce((sum, instance) => sum + instance.adjusted, 0);
  if (!Number.isSafeInteger(total)) {
    throw new SpecError(ErrorCode.OVERFLOW, null, undefined, unit.id);
  }
  resolution.total = total;
  const entry = unit.template.damage;
  if (entry === null) {
    throw new Error("the damage entry is checked before the pipeline runs");
  }
  let remaining = total;
  for (const name of [...entry.buffers, entry.resource]) {
    if (remaining === 0) {
      break;
    }
    const state = /** @type {import("./unit.js").ResourceState} */ (unit.resolve().resources.get(name));
    const take = name === entry.resource ? remaining : Math.min(remaining, state.current - state.minimum);
    if (take === 0) {
      continue;
    }
    resolution.changes.push(new ResourceSpend(name, unit.changeResource(name, -take)));
    remaining -= take;
  }
}

/**
 * Applies damage to a unit: `adjust` (modifiers on damage taken) then `apply`
 * (spend buffers, then the damage resource). Hooks follow the engine's rules.
 *
 * @example
 * unit.pipelines.intake.addHook(IntakeStage.ADJUST, (resolution) => {
 *   for (const instance of resolution.instances) if (instance.type === "fire") instance.adjusted = 0;
 * }, 100);
 *
 * @extends {StagedPipeline<IntakeResolution, IntakeStageName>}
 */
export class IntakePipeline extends StagedPipeline {
  constructor() {
    super(
      INTAKE_STAGES,
      /** @type {[IntakeStageName, IntakeHook][]} */ ([
        [IntakeStage.ADJUST, defaultAdjust],
        [IntakeStage.APPLY, defaultApply],
      ]),
    );
  }

  /**
   * Run the instances through every stage; the unit must have a damage entry.
   * Use {@link Unit#takeDamage} rather than calling this directly.
   * @param {Unit} unit
   * @param {UnitResolution} resolution The unit's resolution before the damage.
   * @param {Iterable<DamageInstance>} instances
   * @param {object} [options]
   * @param {Iterable<string>} [options.tags] The damage's tags.
   * @param {RandomSource} [options.rng] For rolls hooks make.
   * @returns {IntakeResult}
   */
  resolve(unit, resolution, instances, { tags = [], rng } = {}) {
    const state = new IntakeResolution(
      unit,
      resolution,
      [...instances].map((i) => new InstanceResult(i.type, i.amount, i.amount)),
      { requestTags: tags, rng },
    );
    this.runStages(state);
    state.result = new IntakeResult({
      instances: state.instances,
      total: state.total,
      changes: state.changes,
      tags: [...state.tags].sort(byCode),
      checks: state.checks,
    });
    return state.result;
  }
}

/**
 * The check, damage, and intake pipelines a unit uses. Each new set holds
 * only the default hooks unless pipelines are given. Immutable (the
 * pipelines themselves accept hooks).
 */
export class Pipelines {
  /**
   * @param {object} [options]
   * @param {Pipeline} [options.check] Default a new engine check pipeline.
   * @param {DamagePipeline} [options.damage] Default a new engine damage pipeline.
   * @param {IntakePipeline} [options.intake] Default a new intake pipeline.
   */
  constructor({ check, damage, intake } = {}) {
    /** @type {Pipeline} */
    this.check = check ?? new Pipeline();
    /** @type {DamagePipeline} */
    this.damage = damage ?? new DamagePipeline();
    /** @type {IntakePipeline} */
    this.intake = intake ?? new IntakePipeline();
    Object.freeze(this);
  }
}
