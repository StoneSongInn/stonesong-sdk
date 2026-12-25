// @ts-check
/** `node --import ./test/bundle/register.js --test ...`: see hooks.js. */
import { register } from "node:module";

register("./hooks.js", import.meta.url);
