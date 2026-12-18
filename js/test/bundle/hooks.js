// @ts-check
/**
 * Module hooks that run the tests against the one-file build instead of
 * js/src: imports of js/src's entry points (the root, each layer's index.js
 * and errors.js) get the build's StoneSongSDK. See register.js.
 */
import { readFileSync } from "node:fs";
import vm from "node:vm";

const BUNDLE = process.env.STONESONG_SDK_BUNDLE;
const ENTRY = /\/js\/src\/(?:(?:rng|dice|engine|units|rulesets)\/index|index|errors)\.js$/;
const SHIM = "stonesong-sdk-bundle:";

/**
 * @param {string} specifier
 * @param {any} context
 * @param {Function} next
 */
export async function resolve(specifier, context, next) {
  const found = await next(specifier, context);
  return ENTRY.test(found.url) ? { url: SHIM + found.url, shortCircuit: true } : found;
}

/**
 * @param {string} url
 * @param {any} context
 * @param {Function} next
 */
export async function load(url, context, next) {
  if (!url.startsWith(SHIM)) return next(url, context);
  if (!BUNDLE) throw new Error("set STONESONG_SDK_BUNDLE to the built file");
  const text = readFileSync(BUNDLE, "utf8");
  // Run here only to learn the names: the tests get a copy run in their own realm.
  const sandbox = vm.createContext({ crypto: globalThis.crypto });
  vm.runInContext(text, sandbox);
  const names = Object.keys(vm.runInContext("StoneSongSDK", sandbox));
  const source = [
    `if (!globalThis.StoneSongSDK) (0, eval)(${JSON.stringify(text)});`,
    "const sdk = globalThis.StoneSongSDK;",
    ...names.map((name) => `export const ${name} = sdk.${name};`),
  ].join("\n");
  return { format: "module", source, shortCircuit: true };
}
