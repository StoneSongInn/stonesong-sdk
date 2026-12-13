// @ts-check
/**
 * Hooks of the `srd52` ruleset (fifth edition, SRD 5.2.1). See spec/srd52.md.
 *
 * The ruleset's data is bundled; {@link install} adds its four hooks, each
 * after its stage's default (order 100). It is registered for `srd52` in the
 * default registry.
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
 * @module tabletopsdk/rulesets/srd52
 */
import { Expression } from "../dice/index.js";
import { Stage } from "../engine/index.js";
import { IntakeStage } from "../units/index.js";

/** @typedef {import("../engine/pipeline.js").Resolution} Resolution */
/** @typedef {import("../engine/damage.js").DamageResolution} DamageResolution */
/** @typedef {import("../units/intake.js").IntakeResolution} IntakeResolution */
/** @typedef {import("../units/intake.js").Pipelines} Pipelines */

/** Order of every srd52 hook: after the stage's default. */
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
 * Vulnerability (double), from the unit's tags (`immunity.fire`,
 * `resistance.all`, ...).
 * @param {IntakeResolution} resolution
 */
export function damageDefenses(resolution) {
  const tags = new Set(resolution.unit.tags);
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
 * Add the four srd52 hooks to pipelines.
 * @param {Pipelines} pipelines
 */
export function install(pipelines) {
  pipelines.check.addHook(Stage.MODIFY, advantage, HOOK_ORDER);
  pipelines.check.addHook(Stage.EVALUATE, naturalResults, HOOK_ORDER);
  pipelines.damage.addHook(Stage.MODIFY, criticalDamage, HOOK_ORDER);
  pipelines.intake.addHook(IntakeStage.ADJUST, damageDefenses, HOOK_ORDER);
}
