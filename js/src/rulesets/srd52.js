// @ts-check
/**
 * Hooks of the `srd52` ruleset (fifth edition, SRD 5.2.1). See spec/srd52.md.
 *
 * The ruleset's data is bundled; {@link install} adds its seven hooks, each
 * after its stage's default (orders 100, 110, and 120). It is registered for
 * `srd52` in the default registry.
 *
 * @example
 * const ruleset = defaultRegistry().compose("srd52");
 * const goblin = ruleset.unit("goblin_warrior", "goblin");
 * const guard = ruleset.unit("guard", "guard");
 * const advantage = new Modifier({ id: "adv", target: ModifierTarget.tagged("attack_roll"), operation: Operation.TAG, value: "advantage" });
 * const result = goblin.act("scimitar", guard, { modifiers: [advantage], rng: new Xoshiro128StarStar(4) });
 * result.check.tags;                                // ["advantage", "critical_hit"]
 * result.damage.parts.map((part) => part.expression); // ["(2d6 + ability.dex_mod)", "2d4"]
 *
 * @module stonesong-sdk/rulesets/srd52
 */
import { Expression } from "../dice/index.js";
import { ResourceChange, Stage } from "../engine/index.js";
import { IntakeStage, ResourceSpend } from "../units/index.js";

/** @typedef {import("../engine/pipeline.js").Resolution} Resolution */
/** @typedef {import("../engine/damage.js").DamageResolution} DamageResolution */
/** @typedef {import("../units/intake.js").IntakeResolution} IntakeResolution */
/** @typedef {import("../units/intake.js").Pipelines} Pipelines */

/** Order of the srd52 hooks (after the stage's default); hooks 5 and 6 follow at 110 and 120. */
export const HOOK_ORDER = 100;

/**
 * Check `modify`: Advantage and Disadvantage.
 *
 * Both cancel, however many sources of each; otherwise the first plain `1d20`
 * of the base expression becomes `2d20kh1` or `2d20kl1`.
 * @param {Resolution} resolution
 */
export function advantage(resolution) {
  const tags = resolution.tags;
  if (tags.has("advantage") && tags.has("disadvantage")) {
    tags.delete("advantage");
    tags.delete("disadvantage");
    return;
  }
  const keep = tags.has("advantage") ? "kh1" : tags.has("disadvantage") ? "kl1" : null;
  if (keep === null) {
    return;
  }
  const base = Expression.parse(resolution.baseExpression);
  const index = base.diceNodes().findIndex((node) => node.count === 1 && node.sides === 20 && node.selector === null);
  if (index >= 0) {
    resolution.baseExpression = base.replaceDice(index, `2d20${keep}`).text;
  }
}

/**
 * Check `evaluate`: Rolling 20 or 1, for attack rolls only.
 *
 * The kept die of the first d20 term is the natural roll: 20 adds
 * `critical_hit` and hits; 1 adds `automatic_miss` and misses.
 * @param {Resolution} resolution
 */
export function naturalResults(resolution) {
  if (!resolution.request.tags.has("attack_roll") || resolution.roll === null) {
    return;
  }
  const term = resolution.roll.dice.find((d) => d.sides === 20);
  const natural = term?.rolls.find((r) => r.kept)?.value;
  if (natural === undefined) {
    return;
  }
  const hasTarget = resolution.request.targetNumber !== null;
  if (natural === 20) {
    resolution.tags.add("critical_hit");
    if (hasTarget) {
      resolution.success = true;
    }
  } else if (natural === 1) {
    resolution.tags.add("automatic_miss");
    if (hasTarget) {
      resolution.success = false;
    }
  }
}

/**
 * Damage `modify`: Critical Hits roll every damage die twice.
 * @param {DamageResolution} resolution
 */
export function criticalDamage(resolution) {
  if (resolution.tags.has("critical_hit")) {
    for (const part of resolution.parts) {
      part.expression = Expression.parse(part.expression).scaleDice(2).text;
    }
  }
}

/**
 * Intake `adjust`: Immunity, then Resistance (halve, rounding down), then
 * Vulnerability (double), from the unit's effective tags (`immunity.fire`,
 * `resistance.all`, ...).
 * @param {IntakeResolution} resolution
 */
export function damageDefenses(resolution) {
  const tags = new Set(resolution.unit.effectiveTags());
  for (const instance of resolution.instances) {
    const kind = instance.type;
    if (tags.has(`immunity.${kind}`)) {
      instance.adjusted = 0;
      continue;
    }
    if (tags.has(`resistance.${kind}`) || tags.has("resistance.all")) {
      instance.adjusted = Math.floor(instance.adjusted / 2);
    }
    if (tags.has(`vulnerability.${kind}`) || tags.has("vulnerability.all")) {
      instance.adjusted *= 2;
    }
  }
}

/**
 * Check `evaluate` (order 110): Saving Throws Affected. A check with tag
 * `automatic_failure` and a target number fails.
 * @param {Resolution} resolution
 */
export function automaticFailure(resolution) {
  if (resolution.tags.has("automatic_failure") && resolution.request.targetNumber !== null) {
    resolution.success = false;
  }
}

/**
 * Check `evaluate` (order 120): Automatic Critical Hits. A successful attack
 * roll with tag `critical_on_hit` gains `critical_hit`.
 * @param {Resolution} resolution
 */
export function automaticCritical(resolution) {
  if (resolution.request.tags.has("attack_roll") && resolution.success === true && resolution.tags.has("critical_on_hit")) {
    resolution.tags.add("critical_hit");
  }
}

/**
 * Intake `apply`: Undead Fortitude. A unit with tag `trait.undead_fortitude`
 * whose hit points dropped from above 0 to 0, from damage that is not radiant
 * and not a critical hit, makes its `check.save.con` against 5 plus the
 * damage taken; on a success it drops to 1 hit point instead.
 * @param {IntakeResolution} resolution
 */
export function undeadFortitude(resolution) {
  const unit = resolution.unit;
  if (!unit.effectiveTags().includes("trait.undead_fortitude")) {
    return;
  }
  const index = resolution.changes.findIndex((spend) => spend.resource === "hit_points");
  if (index < 0) {
    return;
  }
  const { before, after, requested } = resolution.changes[index].change;
  if (!(before > 0 && after === 0)) {
    return;
  }
  if (resolution.instances.some((i) => i.type === "radiant" && i.adjusted > 0)) {
    return;
  }
  if (resolution.requestTags.includes("critical_hit")) {
    return;
  }
  const check = unit.check("check.save.con", { targetNumber: 5 + resolution.total, rng: resolution.rng });
  resolution.checks.push(check);
  if (check.success) {
    unit.setResource("hit_points", 1);
    resolution.changes[index] = new ResourceSpend("hit_points", new ResourceChange(before, 1, requested, 1 - before));
    resolution.tags.add("undead_fortitude");
  }
}

/**
 * Add the seven srd52 hooks to pipelines.
 * @param {Pipelines} pipelines
 */
export function install(pipelines) {
  pipelines.check.addHook(Stage.MODIFY, advantage, HOOK_ORDER);
  pipelines.check.addHook(Stage.EVALUATE, naturalResults, HOOK_ORDER);
  pipelines.check.addHook(Stage.EVALUATE, automaticFailure, HOOK_ORDER + 10);
  pipelines.check.addHook(Stage.EVALUATE, automaticCritical, HOOK_ORDER + 20);
  pipelines.damage.addHook(Stage.MODIFY, criticalDamage, HOOK_ORDER);
  pipelines.intake.addHook(IntakeStage.ADJUST, damageDefenses, HOOK_ORDER);
  pipelines.intake.addHook(IntakeStage.APPLY, undeadFortitude, HOOK_ORDER);
}
