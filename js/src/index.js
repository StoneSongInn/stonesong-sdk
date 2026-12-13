// @ts-check
/**
 * Computational tools for tabletop role-playing games.
 *
 * stonesong-sdk is built in layers, from a generic seedable dice engine up to
 * configurable game rulesets. This entry point re-exports the public API.
 * Core modules use only JavaScript language built-ins, so they run unchanged
 * in browsers and in Node.
 *
 * @module stonesong-sdk
 */

/** The shared stonesong-sdk version. Must match the repository VERSION file. */
export const VERSION = "0.3.0";

export { ErrorCode, SpecError } from "./errors.js";
export { MAX_SAFE_INTEGER, RandomSource, SystemRandom, Xoshiro128StarStar } from "./rng/index.js";
export { DiceRoll, DieRoll, Expression, RollResult, Selector, SelectorMode, roll } from "./dice/index.js";
export {
  CheckRequest,
  CheckResult,
  Comparator,
  DamagePart,
  DamagePartResult,
  DamagePipeline,
  DamageRequest,
  DamageResolution,
  DamageResult,
  Modifier,
  ModifierTarget,
  ModifierOutcome,
  Operation,
  PartResolution,
  Pipeline,
  Resolution,
  Resource,
  ResourceChange,
  STAGES,
  Stage,
  StagedPipeline,
  Stat,
  StatBlock,
  Target,
  TargetKind,
  applyModifiers,
  resolveCheck,
  resolveDamage,
} from "./engine/index.js";
export {
  ActionDefinition,
  ActionPart,
  ActionResult,
  ActionSave,
  CheckDefinition,
  ConditionDefinition,
  DamageEntry,
  DamageInstance,
  INTAKE_STAGES,
  InstanceResult,
  IntakePipeline,
  IntakeResolution,
  IntakeResult,
  IntakeStage,
  OnSuccess,
  Pipelines,
  ResourceDefinition,
  ResourceEntry,
  ResourceSpend,
  ResourceState,
  Unit,
  UnitResolution,
  UnitTemplate,
} from "./units/index.js";
export {
  CONFIG_FILE,
  Config,
  ENVIRONMENT_VARIABLE,
  INSTALLERS,
  Registry,
  Ruleset,
  RulesetDefinition,
  defaultRegistry,
  isRulesetId,
  load,
  resolveConfig,
  srd52,
} from "./rulesets/index.js";
