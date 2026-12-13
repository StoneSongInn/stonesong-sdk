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

```js
import { Expression, roll, Xoshiro128StarStar } from "./src/index.js";

roll("2d6 + 3").total;                                   // SystemRandom by default
const attack = Expression.parse("1d20 + bonus");         // parse once
attack.evaluate(new Xoshiro128StarStar(42), { bonus: 5 }); // RollResult, total 20
```

Entry points: `src/index.js` (everything), `src/rng/index.js`, `src/dice/index.js`
(also `package.json` `exports`: `.`, `./rng`, `./dice`).

| Symbol | Description |
|--------|-------------|
| `VERSION` | Shared version string (`VERSION`) |
| `SpecError` | `Error` subclass; `.code`, `.position` (number or `null`) |
| `ErrorCode` | Frozen object of every spec error code |
| `RandomSource` | Base class: override `nextUint32()`; `intBetween(lo, hi)` is provided |
| `Xoshiro128StarStar(seed)` | Deterministic source; seed is a safe integer or a `bigint` below 2^64; `.state` |
| `SystemRandom()` | `crypto.getRandomValues`-backed source |
| `Expression.parse(text)` | Parse; throws `SpecError` |
| `expression.evaluate(rng?, variables?)` | Returns `RollResult`; variables as an object or `Map` |
| `expression.canonical()`, `.variables()`, `.text`, `.root` | Canonical form, sorted variable names, input, tree |
| `roll(text, rng?, variables?)` | Parse and evaluate |
| `RollResult`, `DiceRoll`, `DieRoll`, `Selector`, `SelectorMode` | Frozen; `JSON.stringify` gives the schema form |

| `expression.diceNodes()`, `node.children()` | Dice terms in evaluation order; tree walking |
| `SpecError#subject`, `withSubject(s)` | Stat, check, or modifier involved in an engine error (4th constructor argument) |

### Engine (`src/engine/index.js`, also re-exported from `src/index.js` and `./engine`)

```js
import { CheckRequest, Modifier, ModifierTarget, Operation, Pipeline, Stage, resolveCheck, Xoshiro128StarStar } from "./src/index.js";

const bless = new Modifier({ id: "bless", target: ModifierTarget.tagged("attack"), operation: Operation.ADD, value: "1d4" });
const request = new CheckRequest({ name: "attack", roll: "1d20 + 3", tags: ["attack"], targetNumber: 15, modifiers: [bless] });
resolveCheck(request, new Xoshiro128StarStar(42)); // CheckResult, total 19, success true

const pipeline = new Pipeline();                    // defaults registered at order 0
pipeline.addHook(Stage.EVALUATE, (resolution) => {}, 1);
```

| Symbol | Description |
|--------|-------------|
| `Operation` | Frozen object in phase order: `SET, ADD, MULTIPLY, DIVIDE, MINIMUM, MAXIMUM` |
| `new Modifier({id, target, operation, value, source, priority, group})` | Validated; `Modifier.fromJSON`, `toJSON()`, `matches(target)`; `target` is a `ModifierTarget` (text also accepted) |
| `ModifierTarget.named(n)`, `.tagged(t)`, `.parse(text)` | Frozen `{kind, value}` (`TargetKind`); `toString()`/`toJSON()` give `"name"` or `"#tag"`; `equals()` |
| `new Target(name, tags)` | What modifiers match |
| `applyModifiers(target, base, modifiers, variables)` | Dice-free; returns `ModifierOutcome {value, applied, suppressed}` |
| `new Stat(name, {base, formula, tags})`, `new StatBlock(stats)`, `StatBlock.fromJSON` | `resolve(modifiers)` returns a `Map` in name order |
| `new Resource({maximum, current, minimum})`, `Resource.fromJSON` | `change(n)`, `set(n)` return `ResourceChange` |
| `new CheckRequest({name, roll, tags, targetNumber, comparator, modifiers, variables})` | `CheckRequest.fromJSON` takes the spec's snake_case form; fields mutable for hooks |
| `Comparator` | `AT_LEAST` (default), `GREATER_THAN`, `AT_MOST`, `LESS_THAN`, `EQUAL` |
| `CheckResult` | Frozen; `toJSON()` gives the spec form |
| `Stage`, `STAGES`, `Resolution`, `Pipeline`, `resolveCheck(request, rng?)` | `addHook(stage, hook, order = 0)`, `hooks(stage)`, `resolve(request, rng?)` |

Each enum object has a JSDoc type of its values (`OperationName`,
`ComparatorName`, `StageName`, `ErrorCodeName`, `SelectorModeName`,
`TargetKindName`), so editors flag misspelled strings.

### Units (`src/units/index.js`, also `./units` and `src/index.js`)

```js
const template = UnitTemplate.fromJSON(templateData);
const scout = Unit.fromJSON({ id: "scout" }, template); // default pipeline
scout.changeResource("hit_points", -5);                 // ResourceChange
scout.check("initiative", { targetNumber: 10, rng: new Xoshiro128StarStar(42) });
```

| Symbol | Description |
|--------|-------------|
| `new UnitTemplate({stats, resources, checks})`, `UnitTemplate.fromJSON`, `toJSON()` | Immutable; getters return name-ordered `Map`s |
| `new ResourceDefinition(name, maximum, minimum = "0")`, `new CheckDefinition(name, roll, {tags, comparator})` | Template entries |
| `new Unit(id, {template, name, tags, stats, resources, modifiers, pipeline})`, `Unit.fromJSON(data, template, pipeline)` | Mutable; every operation resolves first |
| `new ResourceEntry(name, {current, maximum, minimum})` | A unit's own resource data |
| `resolve()`, `variables()` | `UnitResolution` (`stats`, `resources` Maps; `toJSON()`); `Map` of stat values |
| `changeResource(name, n)`, `setResource(name, n)` | Return `ResourceChange` |
| `check(name, {targetNumber, modifiers, variables, rng})` | Through `unit.pipeline`; call variables replace stats |
| `addModifier(m)`, `removeModifier(id)`, `toJSON()` | `toJSON` does not resolve |

### Rulesets (`src/rulesets/index.js`, also `./rulesets` and `src/index.js`)

```js
const ruleset = load({ ruleset: "core" });  // no argument: core (the JS core reads no environment)
const unit = ruleset.createUnit({ id: "box" });
// In Node, a caller may pass the environment and file in:
// resolveConfig({ environment: process.env[ENVIRONMENT_VARIABLE], file: textOfConfigFile })
```

| Symbol | Description |
|--------|-------------|
| `new RulesetDefinition(data, install = null)` | Validated document plus optional `install(pipeline)` |
| `new Registry()`, `register`, `get`, `has`, `ids`, `compose(base, overlays)`, `load(config)` | Mutable registry |
| `Ruleset` | `components`, `template`, `pipeline()` (new each call), `createUnit(data)` |
| `new Config(ruleset, overlays = [])`, `Config.fromJSON`, `resolveConfig({explicit, environment, file})` | Pure precedence function |
| `defaultRegistry()`, `load(config?)`, `INSTALLERS`, `isRulesetId` | Bundled rulesets from `src/rulesets/data/` (generated by `make bundle`) |

Results never contain `-0`.
