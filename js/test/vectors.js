// @ts-check
/** Helpers for loading the shared conformance vectors in spec/conformance/. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { SpecError } from "../src/errors.js";

/**
 * Return the cases of the vector file at spec/conformance/<relative>.
 * @param {string} relative
 * @returns {any[]}
 */
export function load(relative) {
  const url = new URL(`../../spec/conformance/${relative}`, import.meta.url);
  return JSON.parse(readFileSync(url, "utf8")).cases;
}

/**
 * Return the whole vector file at spec/conformance/<relative>.
 * @param {string} relative
 * @returns {any}
 */
export function loadFile(relative) {
  const url = new URL(`../../spec/conformance/${relative}`, import.meta.url);
  return JSON.parse(readFileSync(url, "utf8"));
}

/**
 * Run action; compare its serialized result, or the SpecError it throws,
 * with the vector case.
 * @param {any} c
 * @param {() => any} action
 */
export function runCase(c, action) {
  if (c.error) {
    assert.throws(action, (/** @type {any} */ error) => {
      assert.ok(error instanceof SpecError, `expected SpecError, got ${error}`);
      assert.deepEqual(
        { code: error.code, position: error.position, subject: error.subject },
        { code: c.error.code, position: c.error.position ?? null, subject: c.error.subject ?? null },
      );
      return true;
    });
  } else {
    assert.deepEqual(JSON.parse(JSON.stringify(action())), c.result);
  }
}
