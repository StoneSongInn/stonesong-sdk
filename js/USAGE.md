# JavaScript implementation: usage reference

Agent-facing reference for `js/`. Keep this file in sync with the public API.
Human-oriented documentation lives in the wiki (`wiki/`).

## Facts

| Item     | Value                                                             |
|----------|-------------------------------------------------------------------|
| Package  | `stonesong-sdk`, ES modules, entry `src/index.js`; `private` (not published) |
| Runtime  | Modern browsers and Node >= 22; no dependencies, no build step    |
| One file | `tools/build_js.py` joins core (not `html/`) into one classic script defining global `StoneSongSDK` (the root's names); attached to releases as `stonesong-sdk.js` |
| Tests    | `make test-js` (`node --test`, files `test/*.test.js`); runs `make test-bundle` first: the same tests, except html, package and bundle, against the built file (`test/bundle/hooks.js`) |
| Lint     | `make lint-js` (`node --check`); types via `// @ts-check` + JSDoc |

## Layout

```
src/
  index.js           public entry point, re-exports the API, VERSION
  <layer>/           rng, dice, engine, units, rulesets: core, built-ins only
  html/              HTML rendering (subpath ./html, not re-exported from the root):
                     the only place host APIs are allowed
test/
  <layer>.test.js    unit tests and conformance-vector runners
  bundle.test.js     the one-file build itself
  bundle/            hooks that point js/src imports at the built file
```

## Portability rule (enforced by `make check`)

Core modules (everything in `src/` except `src/html/`) use only language
built-ins: no `document`, `window`, `process`, `require`, or `node:` imports.
For the one-file build, imports and exports use only the static forms in
`src/` today (named, default, `* as`, `export {…} from`, `export * as`);
`tools/build_js.py` stops on anything else, on import cycles, on `eval`, and
on text that would end an inline `<script>`.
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

Entry points: `src/index.js` (everything except HTML), one `index.js` per layer,
and `src/html/index.js` (`package.json` `exports`: `.`, `./rng`, `./dice`,
`./engine`, `./units`, `./rulesets`, `./html`).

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
| `expression.scaleDice(factor)`, `.replaceDice(index, term)` | Dice transforms: new `Expression` whose text is the canonical form (re-parsed, so limits apply); `invalid_range` without position |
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
| `Operation` | Frozen object in phase order: `SET, ADD, MULTIPLY, DIVIDE, MINIMUM, MAXIMUM`, then `TAG` (before every phase; ignored by stats and `applyModifiers`) |
| `new Modifier({id, target, operation, value, source, priority, group})` | Validated; `Modifier.fromJSON`, `toJSON()`, `matches(target)`; `target` is a `ModifierTarget` (text also accepted); `.text` is the value as given, `.value` the parsed `Expression` or `null` for `tag` (value is a name, never parsed) |
| `ModifierTarget.named(n)`, `.tagged(t)`, `.parse(text)` | Frozen `{kind, value}` (`TargetKind`); `toString()`/`toJSON()` give `"name"` or `"#tag"`; `equals()` |
| `new Target(name, tags)` | What modifiers match |
| `applyModifiers(target, base, modifiers, variables)` | Dice-free; returns `ModifierOutcome {value, applied, suppressed}` |
| `new Stat(name, {base, formula, tags})`, `new StatBlock(stats)`, `StatBlock.fromJSON` | `resolve(modifiers)` returns a `Map` in name order |
| `new Resource({maximum, current, minimum})`, `Resource.fromJSON` | `change(n)`, `set(n)` return `ResourceChange` |
| `new CheckRequest({name, roll, tags, targetNumber, comparator, modifiers, variables})` | `CheckRequest.fromJSON` takes the spec's snake_case form; fields mutable for hooks |
| `Comparator` | `AT_LEAST` (default), `GREATER_THAN`, `AT_MOST`, `LESS_THAN`, `EQUAL` |
| `CheckResult` | Frozen; `toJSON()` gives the spec form |
| `Stage`, `STAGES`, `Resolution`, `Pipeline`, `resolveCheck(request, rng?)` | `addHook(stage, hook, order = 0)`, `hooks(stage)`, `resolve(request, rng?)`; `resolution.tags` gets effective `tag` modifier values |
| `StagedPipeline(stages, defaults)` | Base of the check, damage, and intake pipelines: `addHook`, `hooks`, protected `runStages(resolution)` |
| `new DamagePart(type, roll, tags)`, `new DamageRequest({name, parts, tags, modifiers, variables})` | `DamageRequest.fromJSON`; parts match as target `damage.<type>` with request and part tags |
| `DamagePipeline`, `DamageResolution`, `PartResolution`, `resolveDamage(request, rng?)` | Same stages as checks; combined expressions built in `modify` (`part.expression`, replaceable), rolled in `roll` |
| `DamageResult`, `DamagePartResult` | Frozen; `toJSON()` gives the spec form; amounts never negative |

Each enum object has a JSDoc type of its values (`OperationName`,
`ComparatorName`, `StageName`, `IntakeStageName`, `ErrorCodeName`,
`SelectorModeName`, `TargetKindName`), so editors flag misspelled strings.

### Units (`src/units/index.js`, also `./units` and `src/index.js`)

```js
const template = UnitTemplate.fromJSON(templateData);
const scout = Unit.fromJSON({ id: "scout" }, template); // default pipelines
scout.changeResource("hit_points", -5);                 // ResourceChange
scout.check("initiative", { targetNumber: 10, rng: new Xoshiro128StarStar(42) });
scout.act("scimitar", goblin, { rng });                 // ActionResult {check, damage, intake, conditions}
goblin.takeDamage([{ type: "fire", amount: 3 }], { tags: ["critical_hit"], rng }); // IntakeResult
goblin.addCondition("poisoned");                        // true; false if present or blocked
```

| Symbol | Description |
|--------|-------------|
| `new UnitTemplate({stats, resources, checks, actions, conditions, damage, partial})`, `UnitTemplate.fromJSON(data, {partial})`, `toJSON()` | Immutable; getters return name-ordered `Map`s, `damage` a `DamageEntry` or `null`; `partial` (ruleset documents): damage names need only be names, and `includes` are not checked (no `unknown_condition`/`circular_dependency`) |
| `new ResourceDefinition(name, maximum, minimum = "0", initial = null)`, `new CheckDefinition(name, roll, {tags, comparator})`, `CheckDefinition.fromJSON(name, data, subject?)` | Template entries; `initial` is used when `current` was never set (clamped) |
| `ActionDefinition.fromJSON(name, data)`, `new ActionDefinition(name, check, {against, save, onSuccess, damage, conditions})`, `new ActionPart(type, roll, tags, when)` | Actions; exactly one of `check` (`CheckDefinition`) and `save` (else `invalid_definition`); `when` is a check-result tag; `conditions` stored sorted and distinct; `onSuccess` is `null` for check actions |
| `new ActionSave(check, dc)`, `OnSuccess` (`NONE`, `HALF`) | A save action's roll: the target's check name and a dice-free `Expression` over the actor's stats |
| `ConditionDefinition.fromJSON(name, data)`, `new ConditionDefinition(name, {modifiers, incoming, tags, includes, blockedBy})` | Conditions: `modifiers`/`incoming` are `Modifier` arrays; name lists stored sorted; `toJSON()` uses `blocked_by` |
| `new DamageEntry(resource, buffers)` | Where damage goes: buffers in order, then `resource` |
| `new Unit(id, {template, name, tags, stats, resources, actions, modifiers, conditions, pipelines})`, `Unit.fromJSON(data, template, pipelines)` | Mutable; every operation resolves first; `actions` getter merges template and own; `conditions` getter: own list (frozen copy) |
| `new ResourceEntry(name, {current, maximum, minimum})` | A unit's own resource data |
| `resolve()`, `variables()` | `UnitResolution` (`stats`, `resources` Maps; `toJSON()`); `Map` of stat values |
| `changeResource(name, n)`, `setResource(name, n)` | Return `ResourceChange` |
| `check(name, {targetNumber, modifiers, variables, rng})` | Through `unit.pipelines.check`; call variables replace stats |
| `act(name, target, {modifiers, variables, rng})` | `ActionResult` (`check`, `damage`, `intake`, `conditions` added; `damage`/`intake` `null` without damage). Check actions: actor's pipeline, actor's effective then target's incoming then call modifiers, tags `vs.<tag>` per target effective tag. Save actions: target's check through target's pipeline, target's effective then call modifiers, `vs.<tag>` per actor effective tag, target number `dc`; `OnSuccess.HALF` floors each instance. One rng for check, damage, and intake |
| `takeDamage(instances, {tags, rng})` | Array of `DamageInstance` or `{type, amount}`; `tags` names (else `invalid_definition`, subject the id); through `unit.pipelines.intake`; `IntakeResult` (`instances`, `total`, `changes` of `ResourceSpend`, `tags`, `checks`) |
| `addCondition(name)`, `removeCondition(name)` | Return whether the list changed; `unknown_condition` for an undefined name (add); blocked when effective tags include a `blockedBy` tag |
| `activeConditions()`, `effectiveTags()` | Sorted arrays: own conditions plus transitive `includes`; own tags plus `condition.<name>` and condition tags |
| `effectiveModifiers()`, `incomingModifiers()` | Own modifiers then active conditions' `modifiers` (used for resolution, checks, damage dealt and taken); active conditions' `incoming` |
| `new Pipelines({check, damage, intake})` | Frozen set of a unit's pipelines; defaults are new pipelines. `IntakePipeline`, `IntakeStage` (`ADJUST`, `APPLY`), `INTAKE_STAGES`, `InstanceResult` |
| `IntakeResolution` | Hook state: `unit`, `resolution`, `instances`, `total`, `changes` (replace an entry after changing a resource), `tags` (hook-added, become the result's), `requestTags` (sorted), `rng`, `checks` (append check results) |
| `addModifier(m)`, `removeModifier(id)`, `toJSON()` | `toJSON` does not resolve; includes the unit's own `actions` and `conditions` |

### Rulesets (`src/rulesets/index.js`, also `./rulesets` and `src/index.js`)

```js
const ruleset = load({ ruleset: "core" });  // no argument: core (the JS core reads no environment)
const unit = ruleset.createUnit({ id: "box" });
const goblin = defaultRegistry().compose("srd52").unit("goblin_warrior", "goblin"); // srd52 hooks installed
// In Node, a caller may pass the environment and file in:
// resolveConfig({ environment: process.env[ENVIRONMENT_VARIABLE], file: textOfConfigFile })
```

| Symbol | Description |
|--------|-------------|
| `new RulesetDefinition(data, install = null)` | Validated document plus optional `install(pipelines)` (receives a `Pipelines`); `units` getter (`Map`, unvalidated) |
| `new Registry()`, `register`, `get`, `has`, `ids`, `compose(base, overlays)`, `load(config)` | Mutable registry |
| `Ruleset` | `components`, `template`, `units` (`Map` in name order), `pipelines()` (new each call), `createUnit(data)`, `unit(name, id)` (`unknown_unit`) |
| `new Config(ruleset, overlays = [])`, `Config.fromJSON`, `resolveConfig({explicit, environment, file})` | Pure precedence function |
| `defaultRegistry()`, `load(config?)`, `INSTALLERS`, `isRulesetId` | Bundled rulesets from `src/rulesets/data/` (generated by `make bundle`) |
| `srd52` | Namespace (`src/rulesets/srd52.js`): `HOOK_ORDER` (100), hooks `advantage` (check `modify`), `naturalResults`, `automaticFailure` (110), `automaticCritical` (120) (check `evaluate`), `criticalDamage` (damage `modify`), `damageDefenses` (intake `adjust`, effective tags), `undeadFortitude` (intake `apply`), `install(pipelines)`; `INSTALLERS.srd52`. See spec/srd52.md |

Results never contain `-0`.

### HTML (`src/html/index.js`, subpath `./html` only; see ADR-0009)

```js
import { renderAction, renderStatBlock, LAYOUTS, toHTML, toDOM, h } from "./src/html/index.js";

toHTML(renderStatBlock(goblin, LAYOUTS.srd52));              // escaped string, any host
container.replaceChildren(toDOM(renderAction(result, { variables: goblin.variables() }))); // browsers
toHTML(h("p", { class: "note" }, userText));                 // text is always escaped
```

| Symbol | Description |
|--------|-------------|
| `h(tag, attributes, ...children)`, `Element` | Frozen element tree. Children: elements, strings, numbers, nested arrays; `null`/`undefined`/`false` skipped. Attribute `true` = bare, `false`/`null` omitted. `TypeError` for forbidden tags (`script`, `style`, `iframe`, `frame`, `object`, `embed`, `base`, `link`, `meta`, `template`), non-lowercase names, `on*`/`style`/`srcdoc` attributes, `javascript:`/`vbscript:`/`data:` in URL attributes, children of void elements |
| `toHTML(node)`, `escapeHTML(text)` | Serialize with every text and attribute value escaped (`& < > " '`) |
| `toDOM(node, doc = document)` | `DocumentFragment` via `createElement`/`setAttribute`/`createTextNode` |
| `signed(n)`, `humanize(name)` | `+3`/`-1`; `goblin_warrior` → `Goblin warrior` |
| `summarizeRoll(expression, variables)` | `{text, constant, average}`: top-level `+`/`-` terms split into dice (kept) and dice-free (evaluated, summed): `1d20 + ability.dex_mod + proficiency_bonus` → `1d20 + 4`; `average` floors, `null` if a dice term has a selector or is nested |
| `renderRoll(result, {label, variables})`, `renderCheck`, `renderDamage(result, {variables})`, `renderIntake`, `renderAction`, `renderTags` | Result renderers; `variables` shows summarized expressions (full one in `title`) |
| `renderStatBlock(unit, layout = defaultLayout(unit))`, `defaultLayout(unit)` | Layout is data: `{subtitle: {exclude, first, labels}, sections}`; section kinds `properties`, `table`, `list`, `tags` (`exclude` prefixes), `actions` (save actions: `saveLabels`, `saveDamageLabel`, `halfLabel`; `conditionsLabel`). See JSDoc in `src/html/statblock.js`. `TypeError` names unknown stats, resources, and kinds |
| `LAYOUTS` | Frozen layouts by ruleset id: `srd52` |

Class names are the styling contract: `web/README.md`.

