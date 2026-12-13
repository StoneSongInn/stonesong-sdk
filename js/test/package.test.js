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
