// @ts-check
/** Helpers for loading the shared conformance vectors in spec/conformance/. */
import { readFileSync } from "node:fs";

/**
 * Return the cases of the vector file at spec/conformance/<relative>.
 * @param {string} relative
 * @returns {any[]}
 */
export function load(relative) {
  const url = new URL(`../../spec/conformance/${relative}`, import.meta.url);
  return JSON.parse(readFileSync(url, "utf8")).cases;
}
