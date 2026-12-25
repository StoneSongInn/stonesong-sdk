// @ts-check
// The one-file build (tools/build_js.py). `make test-bundle` also runs the
// other test files against it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

import * as source from "../src/index.js";

const tool = fileURLToPath(new URL("../../tools/build_js.py", import.meta.url));
const dir = mkdtempSync(join(tmpdir(), "stonesong-sdk-"));
/** @param {string} name */
const build = (name) => {
  execFileSync("python3", [tool, join(dir, name)], { stdio: "pipe" });
  return readFileSync(join(dir, name), "utf8");
};
const text = build("a.js");

/** A fresh page-like realm, without eval, with the build run in it. */
function page() {
  const realm = vm.createContext({ crypto: globalThis.crypto }, { codeGeneration: { strings: false, wasm: false } });
  vm.runInContext(text, realm);
  return realm;
}

test("the build adds only StoneSongSDK, with the names of js/src/index.js", () => {
  const before = vm.runInContext("Object.getOwnPropertyNames(globalThis)", vm.createContext({ crypto: globalThis.crypto }));
  const realm = page();
  const after = vm.runInContext("Object.getOwnPropertyNames(globalThis)", realm);
  assert.deepEqual([...after.filter((/** @type {string} */ n) => !before.includes(n))], ["StoneSongSDK"]);
  assert.deepEqual(Object.keys(vm.runInContext("StoneSongSDK", realm)).sort(), Object.keys(source).sort());
});

test("the build is a classic script that needs no eval", () => {
  assert.doesNotMatch(text, /^\s*(import|export)\b(?!\()/m);
  assert.doesNotMatch(text, /\beval\s*\(|\bnew\s+Function\b/);
  assert.doesNotMatch(text, /<\/script|<!--|<script/i);
  const total = vm.runInContext("StoneSongSDK.roll('2d6 + 3', new StoneSongSDK.Xoshiro128StarStar(42)).total", page());
  assert.equal(total, source.roll("2d6 + 3", new source.Xoshiro128StarStar(42)).total);
});

test("the build says its version, and carries the attribution of its rulesets", () => {
  assert.ok(text.startsWith(`/*! stonesong-sdk ${source.VERSION}:`));
  assert.match(text, /System Reference Document 5\.2\.1/);
});

test("two builds are the same", () => {
  assert.equal(build("b.js"), text);
});
