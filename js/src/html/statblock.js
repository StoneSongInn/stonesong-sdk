// @ts-check
/**
 * Stat blocks. What a stat block shows is a **layout**: plain data naming
 * stats, resources, tags, and labels, so the renderer knows no game rules.
 * Rulesets supply layouts (see `layouts.js`); without one, every stat and
 * resource is listed.
 *
 * @module stonesong-sdk/html/statblock
 */
import { h } from "./nodes.js";
import { humanize, signed, summarizeRoll } from "./format.js";

/** @typedef {import("./nodes.js").Element} Element */
/** @typedef {import("../units/unit.js").Unit} Unit */

/**
 * A value to show. Exactly one of `stat` or `resource`.
 * @typedef {object} LayoutItem
 * @property {string} [label] Defaults to the humanized stat or resource name.
 * @property {string} [stat] Shows the resolved stat value.
 * @property {string} [resource] Shows the current amount, and `/ maximum` when lower
 *   (unless the maximum is `Number.MAX_SAFE_INTEGER`, meaning unbounded).
 * @property {"plain" | "signed"} [format] For stats; default `plain`.
 * @property {string} [when] Show only when this stat (or, if no such stat, this
 *   resource's current amount) is nonzero.
 */

/**
 * @typedef {object} PropertiesSection Label-value pairs.
 * @property {"properties"} kind
 * @property {readonly LayoutItem[]} items
 *
 * @typedef {object} TableSection A table: one row per entry, one cell per item.
 * @property {"table"} kind
 * @property {readonly string[]} columns Header cells; the first heads the row labels.
 * @property {readonly {label: string, cells: readonly LayoutItem[]}[]} rows
 *
 * @typedef {object} ListSection A labelled comma-separated list; omitted when empty.
 * @property {"list"} kind
 * @property {string} label
 * @property {readonly LayoutItem[]} items
 *
 * @typedef {object} TagsSection Unit tags starting with `prefix` (shown without it); omitted when empty.
 * @property {"tags"} kind
 * @property {string} label
 * @property {string} prefix
 * @property {readonly string[]} [exclude] Skip tags starting with any of these prefixes.
 *
 * @typedef {object} ActionsSection The unit's actions; omitted when there are none.
 * @property {"actions"} kind
 * @property {string} label
 * @property {string} [bonusDie] When a check roll is this die plus a number, show only the signed number (e.g. `1d20` → `+4`).
 * @property {Readonly<Record<string, string>>} [checkLabels] Check tag → label, first match in check-tag order; default `Check`.
 * @property {string | null} [againstLabel] Before the target stat, default `vs`; the stat is humanized. `null` hides it.
 * @property {readonly string[]} [exclude] Action names not to show.
 * @property {string} [damageLabel] Before damage; default `Damage`.
 * @property {Readonly<Record<string, string>>} [whenLabels] `when` tag → condition text; default `if <tag>`.
 * @property {Readonly<Record<string, string>>} [saveLabels] Save actions: the target's check name → label; default `Save`.
 *   Shown as `<label>: DC <n>`, the DC evaluated with the unit's stats.
 * @property {string} [saveDamageLabel] Before a save action's damage; default `damageLabel`.
 * @property {string} [halfLabel] After the damage of a save action with half damage on a success; default `half on a success`.
 * @property {string} [conditionsLabel] Before the conditions an action adds; default `Conditions`.
 */

/** @typedef {PropertiesSection | TableSection | ListSection | TagsSection | ActionsSection} LayoutSection */

/**
 * @typedef {object} StatBlockLayout
 * @property {{exclude?: readonly string[], first?: readonly string[], labels?: Readonly<Record<string, string>>}} [subtitle]
 *   Tags shown under the name, skipping tags that start with an `exclude`
 *   prefix and putting tags that start with a `first` prefix first (in prefix
 *   order); `labels` maps tags to text (default: humanized).
 * @property {readonly LayoutSection[]} sections
 */

/**
 * The layout used when none is given: every stat, then every resource, then
 * actions.
 * @param {Unit} unit
 * @returns {StatBlockLayout}
 */
export function defaultLayout(unit) {
  const resolved = unit.resolve();
  return {
    subtitle: {},
    sections: [
      { kind: "properties", items: [...resolved.resources.keys()].map((resource) => ({ resource })) },
      { kind: "properties", items: [...resolved.stats.keys()].map((stat) => ({ stat })) },
      { kind: "actions", label: "Actions" },
    ],
  };
}

/**
 * Renders a unit's stat block.
 * @param {Unit} unit
 * @param {StatBlockLayout} [layout] Defaults to {@link defaultLayout}.
 * @returns {Element}
 */
export function renderStatBlock(unit, layout = defaultLayout(unit)) {
  const resolved = unit.resolve();
  const stats = new Map([...resolved.stats].map(([name, outcome]) => [name, outcome.value]));
  const context = { unit, stats, resources: resolved.resources };
  return h(
    "article",
    { class: "tt-statblock", "data-unit": unit.id },
    h(
      "header",
      null,
      h("h3", { class: "tt-name" }, unit.name || humanize(unit.id)),
      layout.subtitle ? renderSubtitle(unit.tags, layout.subtitle) : null,
    ),
    layout.sections.map((section) => renderSection(section, context)),
  );
}

/**
 * @typedef {object} Context
 * @property {Unit} unit
 * @property {ReadonlyMap<string, number>} stats
 * @property {ReadonlyMap<string, import("../units/unit.js").ResourceState>} resources
 */

/**
 * @param {readonly string[]} tags
 * @param {NonNullable<StatBlockLayout["subtitle"]>} subtitle
 * @returns {Element | null}
 */
function renderSubtitle(tags, { exclude = [], first = [], labels = {} }) {
  const rank = (/** @type {string} */ tag) => {
    const i = first.findIndex((prefix) => tag.startsWith(prefix));
    return i === -1 ? first.length : i;
  };
  const shown = tags.filter((tag) => !exclude.some((prefix) => tag.startsWith(prefix))).sort((a, b) => rank(a) - rank(b));
  if (shown.length === 0) return null;
  return h("p", { class: "tt-subtitle" }, shown.map((tag) => labels[tag] ?? humanize(tag)).join(", "));
}

/**
 * @param {LayoutSection} section
 * @param {Context} context
 * @returns {Element | null}
 */
function renderSection(section, context) {
  switch (section.kind) {
    case "properties": {
      const items = section.items.filter((item) => visible(item, context));
      if (items.length === 0) return null;
      return h(
        "dl",
        { class: "tt-properties" },
        items.map((item) => h("div", null, h("dt", null, label(item)), h("dd", null, value(item, context)))),
      );
    }
    case "table":
      return h(
        "table",
        { class: "tt-table" },
        h("thead", null, h("tr", null, section.columns.map((column) => h("th", { scope: "col" }, column)))),
        h(
          "tbody",
          null,
          section.rows.map((row) =>
            h(
              "tr",
              null,
              h("th", { scope: "row" }, row.label),
              row.cells.map((cell) => h("td", null, visible(cell, context) ? value(cell, context) : "")),
            ),
          ),
        ),
      );
    case "list": {
      const items = section.items.filter((item) => visible(item, context));
      if (items.length === 0) return null;
      return h(
        "p",
        { class: "tt-list" },
        h("strong", null, section.label),
        " ",
        items.map((item) => `${label(item)} ${value(item, context)}`).join(", "),
      );
    }
    case "tags": {
      const exclude = section.exclude ?? [];
      const names = context.unit.tags.filter(
        (tag) => tag.startsWith(section.prefix) && !exclude.some((prefix) => tag.startsWith(prefix)),
      );
      if (names.length === 0) return null;
      return h(
        "p",
        { class: "tt-list" },
        h("strong", null, section.label),
        " ",
        names.map((tag) => humanize(tag.slice(section.prefix.length))).join(", "),
      );
    }
    case "actions":
      return renderActions(section, context);
    default:
      throw new TypeError(`unknown layout section ${JSON.stringify(/** @type {{kind: unknown}} */ (section).kind)}`);
  }
}

/**
 * @param {ActionsSection} section
 * @param {Context} context
 * @returns {Element | null}
 */
function renderActions(section, context) {
  const { bonusDie, checkLabels = {}, againstLabel = "vs", damageLabel = "Damage", whenLabels = {}, exclude = [] } = section;
  const { saveLabels = {}, saveDamageLabel = damageLabel, halfLabel = "half on a success", conditionsLabel = "Conditions" } = section;
  const actions = [...context.unit.actions.values()].filter((action) => !exclude.includes(action.name));
  if (actions.length === 0) return null;
  return h(
    "section",
    { class: "tt-actions" },
    h("h4", null, section.label),
    h(
      "dl",
      null,
      actions.map((action) => {
        let roll;
        if (action.check !== null) {
          const check = summarizeRoll(action.check.roll, context.stats);
          const bonus = bonusDie !== undefined && check.text.split(" ")[0] === bonusDie && !/d/.test(check.text.slice(bonusDie.length));
          const checkLabel = action.check.tags.map((tag) => checkLabels[tag]).find((text) => text !== undefined) ?? "Check";
          roll = h(
            "span",
            { class: "tt-action-check" },
            `${checkLabel}: ${bonus ? signed(check.constant) : check.text}`,
            action.against === null || againstLabel === null ? null : ` ${againstLabel} ${humanize(action.against)}`,
          );
        } else {
          const save = /** @type {import("../units/templates.js").ActionSave} */ (action.save);
          const dc = summarizeRoll(save.dc, context.stats).text;
          roll = h("span", { class: "tt-action-save", "data-check": save.check }, `${saveLabels[save.check] ?? "Save"}: DC ${dc}`);
        }
        const half = action.onSuccess === "half" ? ` (${halfLabel})` : null;
        const parts = action.damage.map((part, i) => {
          const summary = summarizeRoll(part.roll, context.stats);
          const amount = summary.average === null || summary.text === String(summary.constant) ? summary.text : `${summary.average} (${summary.text})`;
          return h(
            "span",
            { class: "tt-action-damage", "data-type": part.type },
            i === 0 ? null : " plus ",
            `${amount} ${humanize(part.type)}`,
            part.when === null ? null : ` ${whenLabels[part.when] ?? `if ${humanize(part.when).toLowerCase()}`}`,
          );
        });
        return h(
          "div",
          { class: "tt-action", "data-action": action.name },
          h("dt", null, humanize(action.name)),
          h(
            "dd",
            null,
            roll,
            parts.length === 0
              ? null
              : [". ", h("span", { class: "tt-action-hit" }, `${action.check === null ? saveDamageLabel : damageLabel}: `, parts, half)],
            action.conditions.length === 0
              ? null
              : [". ", h("span", { class: "tt-action-conditions" }, `${conditionsLabel}: ${action.conditions.map(humanize).join(", ")}`)],
          ),
        );
      }),
    ),
  );
}

/**
 * @param {LayoutItem} item
 * @param {Context} context
 */
function visible(item, context) {
  if (item.when === undefined) return true;
  return (context.stats.get(item.when) ?? context.resources.get(item.when)?.current ?? 0) !== 0;
}

/** @param {LayoutItem} item */
function label(item) {
  return item.label ?? humanize(item.stat ?? item.resource ?? "");
}

/**
 * @param {LayoutItem} item
 * @param {Context} context
 * @returns {string}
 */
function value(item, context) {
  if (item.resource !== undefined) {
    const state = context.resources.get(item.resource);
    if (state === undefined) throw new TypeError(`unknown resource ${JSON.stringify(item.resource)}`);
    return state.current < state.maximum && state.maximum < Number.MAX_SAFE_INTEGER ? `${state.current} / ${state.maximum}` : String(state.current);
  }
  if (item.stat === undefined) throw new TypeError("a layout item needs a stat or a resource");
  const n = context.stats.get(item.stat);
  if (n === undefined) throw new TypeError(`unknown stat ${JSON.stringify(item.stat)}`);
  return item.format === "signed" ? signed(n) : String(n);
}
