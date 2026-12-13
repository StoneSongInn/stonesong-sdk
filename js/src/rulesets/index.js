// @ts-check
/**
 * Rulesets (layer 4) and overlays (layer 5): documents, composition, the
 * registry, and configuration. See spec/rulesets.md.
 *
 * The core does not read the host environment or files. To honor
 * `STONESONG_SDK_RULESET` and `stonesong-sdk.json` in Node, read them and pass
 * them to {@link resolveConfig}.
 *
 * @example
 * const ruleset = load({ ruleset: "core" });
 * const unit = ruleset.createUnit({ id: "box", stats: { weight: { base: 3 } } });
 * unit.variables(); // Map { "weight" => 3 }
 *
 * @module stonesong-sdk/rulesets
 */
import { has } from "../engine/common.js";
import { INSTALLERS, bundledDocuments } from "./bundled.js";
import { resolveConfig } from "./config.js";
import { Registry } from "./documents.js";

/** @typedef {import("./config.js").Config} Config */
/** @typedef {import("./documents.js").Ruleset} Ruleset */
/** @typedef {import("./documents.js").Installer} Installer */

export { INSTALLERS } from "./bundled.js";
export { CONFIG_FILE, Config, ENVIRONMENT_VARIABLE, isRulesetId, resolveConfig } from "./config.js";
export { Registry, Ruleset, RulesetDefinition } from "./documents.js";
export * as srd52 from "./srd52.js";

/**
 * A new registry holding the bundled rulesets and their hook installers.
 * @returns {Registry}
 */
export function defaultRegistry() {
  const registry = new Registry();
  for (const data of bundledDocuments()) {
    registry.register(data, has(INSTALLERS, data.id) ? INSTALLERS[data.id] : null);
  }
  return registry;
}

/**
 * Compose a ruleset from the default registry. With no configuration, the
 * default (`core`) is used: the core does not read the environment or files.
 * @param {Config | Record<string, any> | null} [config]
 * @returns {Ruleset}
 * @throws {import("../errors.js").SpecError} A configuration or composition error.
 */
export function load(config = null) {
  return defaultRegistry().load(resolveConfig({ explicit: config }));
}
