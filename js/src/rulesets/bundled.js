// @ts-check
/**
 * The rulesets bundled with the package (generated into `data/` from
 * `rulesets/` by tools/bundle_rulesets.py) and their hook installers.
 * @module stonesong-sdk/rulesets/bundled
 */
import { byCode } from "../engine/common.js";
import { BUNDLED } from "./data/index.js";
import * as srd52 from "./srd52.js";

/** @typedef {import("./documents.js").Installer} Installer */

/**
 * Hook installers of bundled rulesets, by id. `core` has none.
 * @type {Readonly<Record<string, Installer>>}
 */
export const INSTALLERS = Object.freeze({ srd52: srd52.install });

/**
 * The bundled ruleset documents, in id order.
 * @returns {any[]}
 */
export function bundledDocuments() {
  /** @type {Record<string, any>} */
  const bundled = BUNDLED;
  return Object.keys(bundled)
    .sort(byCode)
    .map((id) => bundled[id]);
}
