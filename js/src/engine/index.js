// @ts-check
/**
 * The engine (layer 2): modifiers, stats, resources, checks, damage, and
 * the resolution pipelines. See spec/engine.md.
 *
 * @example
 * const bless = new Modifier({ id: "bless", target: ModifierTarget.tagged("attack"), operation: Operation.ADD, value: "1d4" });
 * const request = new CheckRequest({
 *   name: "attack", roll: "1d20 + 3", tags: ["attack"], targetNumber: 15, modifiers: [bless],
 * });
 * const result = resolveCheck(request, new Xoshiro128StarStar(42));
 * [result.expression, result.total, result.success]; // ["(1d20 + 3) + (1d4)", 19, true]
 *
 * @module stonesong-sdk/engine
 */
export { CheckRequest, CheckResult, Comparator } from "./checks.js";
export {
  DamagePart,
  DamagePartResult,
  DamagePipeline,
  DamageRequest,
  DamageResolution,
  DamageResult,
  PartResolution,
  resolveDamage,
} from "./damage.js";
export { Modifier, ModifierOutcome, ModifierTarget, Operation, Target, TargetKind, applyModifiers } from "./modifiers.js";
export { Pipeline, Resolution, STAGES, Stage, StagedPipeline, resolveCheck } from "./pipeline.js";
export { Resource, ResourceChange } from "./resources.js";
export { Stat, StatBlock } from "./stats.js";
