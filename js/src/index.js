// @ts-check
/**
 * Computational tools for tabletop role-playing games.
 *
 * tabletopsdk is built in layers, from a generic seedable dice engine up to
 * configurable game rulesets. This entry point re-exports the public API.
 * Core modules use only JavaScript language built-ins, so they run unchanged
 * in browsers and in Node.
 *
 * @module tabletopsdk
 */

/** The shared tabletopsdk version. Must match the repository VERSION file. */
export const VERSION = "0.1.0";

export { ErrorCode, SpecError } from "./errors.js";
export { MAX_SAFE_INTEGER, RandomSource, SystemRandom, Xoshiro128StarStar } from "./rng/index.js";
export { DiceRoll, DieRoll, Expression, RollResult, Selector, SelectorMode, roll } from "./dice/index.js";
export {
  CheckRequest,
  CheckResult,
  Comparator,
  Modifier,
  ModifierTarget,
  ModifierOutcome,
  Operation,
  Pipeline,
  Resolution,
  Resource,
  ResourceChange,
  STAGES,
  Stage,
  Stat,
  StatBlock,
  Target,
  TargetKind,
  applyModifiers,
  resolveCheck,
} from "./engine/index.js";
export { CheckDefinition, ResourceDefinition, ResourceEntry, ResourceState, Unit, UnitResolution, UnitTemplate } from "./units/index.js";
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
} from "./rulesets/index.js";
