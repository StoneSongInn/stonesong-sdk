# JavaScript implementation: usage reference

Agent-facing reference for `js/`. Keep this file in sync with the public API.
Human-oriented documentation lives in the wiki (`wiki/`).

## Facts

| Item     | Value                                                             |
|----------|-------------------------------------------------------------------|
| Package  | `tabletopsdk`, ES modules, entry `src/index.js`; `private` (not published) |
| Runtime  | Modern browsers and Node >= 22; no dependencies, no build step    |
| Tests    | `make test-js` (`node --test`, files `test/*.test.js`)            |
| Lint     | `make lint-js` (`node --check`); types via `// @ts-check` + JSDoc |

## Layout

```
src/
  index.js           public entry point, re-exports the API, VERSION
  <layer>/           rng, dice, engine, units, rulesets: core, built-ins only
  html/              HTML rendering: the only place host APIs are allowed
test/
  <layer>.test.js    unit tests and conformance-vector runners
```

## Portability rule (enforced by `make check`)

Core modules (everything in `src/` except `src/html/`) use only language
built-ins: no `document`, `window`, `process`, `require`, or `node:` imports.
Randomness comes from `globalThis.crypto.getRandomValues`, which exists in both
browsers and Node. Tests may use `node:` modules.

## Conventions

- Every file starts with `// @ts-check`; public symbols have JSDoc types.
- Classes for concepts; `camelCase` members; names match Python and Go.
- Imports are relative and include the `.js` extension.
- HTML strings must escape every interpolated value; DOM rendering uses
  `textContent`, never `innerHTML` with data.

## Public API

| Symbol    | Description                       |
|-----------|-----------------------------------|
| `VERSION` | Shared version string (`VERSION`) |
