// @ts-check
/**
 * HTML rendering for stonesong-sdk results and units. Renderers build an
 * immutable element tree; `toHTML` serializes it (escaped, any host) and
 * `toDOM` builds DOM nodes (browsers). This is the only part of the package
 * allowed to use host APIs, and only `toDOM` does.
 *
 * @module stonesong-sdk/html
 */

export { Element, escapeHTML, h, toDOM, toHTML } from "./nodes.js";
export { humanize, signed, summarizeRoll } from "./format.js";
export { renderAction, renderCheck, renderDamage, renderIntake, renderRoll, renderTags } from "./results.js";
export { defaultLayout, renderStatBlock } from "./statblock.js";
export { LAYOUTS } from "./layouts.js";
