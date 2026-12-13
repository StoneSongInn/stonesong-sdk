// @ts-check
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { VERSION } from "../src/index.js";

test("VERSION matches the repository VERSION file", async () => {
  const url = new URL("../../VERSION", import.meta.url);
  const expected = (await readFile(url, "utf8")).trim();
  assert.equal(VERSION, expected);
});

test("every subpath export resolves to a module", async () => {
  const url = new URL("../package.json", import.meta.url);
  const { exports } = JSON.parse(await readFile(url, "utf8"));
  assert.ok("./units" in exports && "./rulesets" in exports);
  for (const target of Object.values(exports)) {
    const module = await import(new URL(`../${target}`, import.meta.url).href);
    assert.ok(Object.keys(module).length > 0, target);
  }
});

test("the root entry re-exports every subpath's API", async () => {
  const root = await import("../src/index.js");
  for (const name of ["rng", "dice", "engine", "units", "rulesets"]) {
    const module = await import(`../src/${name}/index.js`);
    for (const [key, value] of Object.entries(module)) {
      assert.equal(/** @type {Record<string, unknown>} */ (root)[key], value, `${name}: ${key}`);
    }
  }
});
