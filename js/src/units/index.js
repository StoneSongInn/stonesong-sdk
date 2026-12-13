// @ts-check
/**
 * Units (layer 3): unit templates and units. See spec/units.md.
 *
 * Units know nothing about any particular game and do not depend on
 * rulesets: a ruleset (or the caller) supplies the {@link UnitTemplate}.
 *
 * @example
 * const template = UnitTemplate.fromJSON({
 *   stats: { "ability.dex": { base: 10 }, "ability.dex_mod": { formula: "(ability.dex - 10) / 2" } },
 *   checks: { initiative: { roll: "1d20 + ability.dex_mod" } },
 * });
 * const scout = Unit.fromJSON({ id: "scout", stats: { "ability.dex": { base: 16 } } }, template);
 * scout.check("initiative", { rng: new Xoshiro128StarStar(42) }).total; // 18
 *
 * @module tabletopsdk/units
 */
export { CheckDefinition, ResourceDefinition, UnitTemplate } from "./templates.js";
export { ResourceEntry, ResourceState, Unit, UnitResolution } from "./unit.js";
