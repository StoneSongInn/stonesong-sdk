// @ts-check
/**
 * Stat block layouts for the bundled rulesets, keyed by ruleset id. A layout
 * is data (see `statblock.js`); layouts for other rulesets can be passed to
 * `renderStatBlock` directly.
 *
 * @module stonesong-sdk/html/layouts
 */

/** @typedef {import("./statblock.js").StatBlockLayout} StatBlockLayout */

const ABILITIES = Object.freeze([
  ["str", "Str"],
  ["dex", "Dex"],
  ["con", "Con"],
  ["int", "Int"],
  ["wis", "Wis"],
  ["cha", "Cha"],
]);

const ABILITY_NAMES = Object.freeze([
  ["str", "Strength"],
  ["dex", "Dexterity"],
  ["con", "Constitution"],
  ["int", "Intelligence"],
  ["wis", "Wisdom"],
  ["cha", "Charisma"],
]);

const SKILLS = Object.freeze([
  "acrobatics", "animal_handling", "arcana", "athletics", "deception", "history",
  "insight", "intimidation", "investigation", "medicine", "nature", "perception",
  "performance", "persuasion", "religion", "sleight_of_hand", "stealth", "survival",
]);

const SIZES = Object.freeze(["tiny", "small", "medium", "large", "huge", "gargantuan"]);

/** Fifth edition (SRD 5.2.1) stat blocks, for units of the `srd52` ruleset. */
export const srd52 = deepFreeze(/** @type {StatBlockLayout} */ ({
  subtitle: {
    exclude: ["immunity.", "resistance.", "vulnerability.", "trait."],
    first: ["size."],
    labels: Object.fromEntries(SIZES.map((size) => [`size.${size}`, size.charAt(0).toUpperCase() + size.slice(1)])),
  },
  sections: [
    {
      kind: "properties",
      items: [
        { label: "AC", stat: "armor_class" },
        { label: "Initiative", stat: "initiative", format: "signed" },
        { label: "HP", resource: "hit_points" },
        { label: "Temp HP", resource: "temporary_hit_points", when: "temporary_hit_points" },
      ],
    },
    {
      kind: "table",
      columns: ["", "Score", "Mod", "Save"],
      rows: ABILITIES.map(([ability, label]) => ({
        label,
        cells: [
          { stat: `ability.${ability}` },
          { stat: `ability.${ability}_mod`, format: "signed" },
          { stat: `save.${ability}`, format: "signed" },
        ],
      })),
    },
    {
      kind: "list",
      label: "Skills",
      items: SKILLS.map((skill) => ({
        label: skill.charAt(0).toUpperCase() + skill.slice(1).replace(/_/g, " "),
        stat: `skill.${skill}`,
        format: "signed",
        when: `proficiency.skill.${skill}`,
      })),
    },
    { kind: "tags", label: "Vulnerabilities", prefix: "vulnerability." },
    { kind: "tags", label: "Resistances", prefix: "resistance." },
    { kind: "tags", label: "Immunities", prefix: "immunity.", exclude: ["immunity.condition."] },
    { kind: "tags", label: "Condition Immunities", prefix: "immunity.condition." },
    {
      kind: "properties",
      items: [
        { label: "XP", stat: "xp", when: "xp" },
        { label: "PB", stat: "proficiency_bonus", format: "signed" },
      ],
    },
    {
      kind: "actions",
      label: "Actions",
      bonusDie: "1d20",
      checkLabels: { melee: "Melee Attack Roll", ranged: "Ranged Attack Roll" },
      againstLabel: null,
      exclude: ["unarmed_strike"],
      damageLabel: "Hit",
      whenLabels: { advantage: "if the attack roll has Advantage" },
      saveLabels: Object.fromEntries(ABILITY_NAMES.map(([ability, name]) => [`check.save.${ability}`, `${name} Saving Throw`])),
      saveDamageLabel: "Failure",
      halfLabel: "half damage on a success",
    },
  ],
}));

/** Layouts by ruleset id. */
export const LAYOUTS = Object.freeze({ srd52 });

/**
 * @template T
 * @param {T} value
 * @returns {T}
 */
function deepFreeze(value) {
  if (value && typeof value === "object") {
    for (const child of Object.values(value)) deepFreeze(child);
    Object.freeze(value);
  }
  return value;
}
