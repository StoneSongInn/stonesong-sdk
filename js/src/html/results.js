// @ts-check
/**
 * Renderers for results: rolls, checks, damage, damage taken, and actions.
 * Each returns an {@link Element} tree; serialize it with `toHTML` or build
 * DOM nodes with `toDOM`. Class names (all `tt-` prefixed) are the styling
 * contract listed in web/README.md.
 *
 * @module stonesong-sdk/html/results
 */
import { h } from "./nodes.js";
import { humanize, summarizeRoll } from "./format.js";

/** @typedef {import("./nodes.js").Element} Element */
/**
 * @typedef {object} RenderOptions
 * @property {string} [label] Caption; defaults to the humanized check name (checks) or none (rolls).
 * @property {ReadonlyMap<string, number> | Readonly<Record<string, number>>} [variables]
 *   When given, expressions are shown summarized with these values
 *   (`summarizeRoll`, e.g. `1d20 + 4`), with the full expression as `title`.
 */

const COMPARATOR_SYMBOLS = Object.freeze({
  at_least: "≥",
  greater_than: ">",
  at_most: "≤",
  less_than: "<",
  equal: "=",
});

/**
 * A roll: the expression, every die (dropped dice marked), and the total.
 * Dice show `tt-max` / `tt-min` on their highest and lowest faces.
 * @param {import("../dice/result.js").RollResult} result
 * @param {RenderOptions} [options]
 * @returns {Element}
 */
export function renderRoll(result, { label, variables } = {}) {
  return h(
    "div",
    { class: "tt-roll" },
    label === undefined ? null : h("span", { class: "tt-label" }, label),
    variables === undefined
      ? h("code", { class: "tt-expression" }, result.expression)
      : h("code", { class: "tt-expression", title: result.expression }, summarizeRoll(result.expression, variables).text),
    renderDice(result.dice),
    h("output", { class: "tt-total" }, result.total),
  );
}

/**
 * @param {readonly import("../dice/result.js").DiceRoll[]} dice
 * @returns {Element | null}
 */
function renderDice(dice) {
  if (dice.length === 0) return null;
  return h(
    "span",
    { class: "tt-dice" },
    dice.map((term) =>
      h(
        "span",
        { class: "tt-term", title: term.notation, "data-notation": term.notation },
        term.rolls.map((die) => {
          const classes = ["tt-die", `tt-d${term.sides}`];
          if (!die.kept) classes.push("tt-dropped");
          if (die.value === term.sides) classes.push("tt-max");
          if (die.value === 1) classes.push("tt-min");
          return h("span", { class: classes.join(" ") }, die.value);
        }),
      ),
    ),
  );
}

/**
 * Result tags as a list (`tt-tags`), or `null` when there are none.
 * @param {readonly string[]} tags
 * @returns {Element | null}
 */
export function renderTags(tags) {
  if (tags.length === 0) return null;
  return h(
    "ul",
    { class: "tt-tags" },
    tags.map((tag) => h("li", { class: "tt-tag", "data-tag": tag }, humanize(tag))),
  );
}

/**
 * A check: its roll, the target number, the outcome (`tt-success` or
 * `tt-failure` on the root when known), and tags.
 * @param {import("../engine/checks.js").CheckResult} result
 * @param {RenderOptions} [options]
 * @returns {Element}
 */
export function renderCheck(result, { label, variables } = {}) {
  const outcome = result.success === null ? null : result.success ? "success" : "failure";
  return h(
    "div",
    { class: outcome ? `tt-check tt-${outcome}` : "tt-check", "data-name": result.name },
    renderRoll(result.roll, { label: label ?? humanize(result.name), variables }),
    result.targetNumber === null
      ? null
      : h("span", { class: "tt-target" }, `${COMPARATOR_SYMBOLS[result.comparator]} ${result.targetNumber}`),
    outcome ? h("span", { class: "tt-outcome" }, outcome === "success" ? "Success" : "Failure") : null,
    renderTags(result.tags),
  );
}

/**
 * Damage: one row per part (roll, amount, type) and the total.
 * @param {import("../engine/damage.js").DamageResult} result
 * @param {Pick<RenderOptions, "variables">} [options]
 * @returns {Element}
 */
export function renderDamage(result, { variables } = {}) {
  return h(
    "div",
    { class: "tt-damage", "data-name": result.name },
    h(
      "ul",
      { class: "tt-parts" },
      result.parts.map((part) =>
        h(
          "li",
          { class: "tt-part", "data-type": part.type },
          renderRoll(part.roll, { variables }),
          h("span", { class: "tt-amount" }, part.amount),
          " ",
          h("span", { class: "tt-damage-type" }, part.type),
        ),
      ),
    ),
    h("output", { class: "tt-total" }, result.total),
    renderTags(result.tags),
  );
}

/**
 * Damage taken: each instance (requested and adjusted amounts) and each
 * resource change (before → after).
 * @param {import("../units/intake.js").IntakeResult} result
 * @returns {Element}
 */
export function renderIntake(result) {
  return h(
    "div",
    { class: "tt-intake" },
    h(
      "ul",
      { class: "tt-instances" },
      result.instances.map((instance) =>
        h(
          "li",
          { class: instance.adjusted === instance.amount ? "tt-instance" : "tt-instance tt-adjusted", "data-type": instance.type },
          h("span", { class: "tt-amount" }, instance.adjusted),
          instance.adjusted === instance.amount ? null : h("s", { class: "tt-requested" }, instance.amount),
          " ",
          h("span", { class: "tt-damage-type" }, instance.type),
        ),
      ),
    ),
    h(
      "ul",
      { class: "tt-changes" },
      result.changes.map((spend) =>
        h(
          "li",
          { class: "tt-change", "data-resource": spend.resource },
          h("span", { class: "tt-label" }, humanize(spend.resource)),
          " ",
          h("span", { class: "tt-before" }, spend.change.before),
          " → ",
          h("span", { class: "tt-after" }, spend.change.after),
        ),
      ),
    ),
    h("output", { class: "tt-total" }, result.total),
  );
}

/**
 * An action: its check, then damage and damage taken when dealt.
 * @param {import("../units/unit.js").ActionResult} result
 * @param {RenderOptions} [options] `variables` should be the acting unit's (`unit.variables()`).
 * @returns {Element}
 */
export function renderAction(result, { label, variables } = {}) {
  return h(
    "div",
    { class: "tt-action-result" },
    renderCheck(result.check, { label, variables }),
    result.damage ? renderDamage(result.damage, { variables }) : null,
    result.intake ? renderIntake(result.intake) : null,
  );
}
