# Engine: modifiers, stats, resources, checks, and resolution

Status: v0 (draft). Conformance vectors: [`conformance/engine/`](conformance/engine/).

The engine is layer 2: the general machinery of tabletop games, built on
[expressions](expressions.md) and [random numbers](rng.md). Like the layers
below it, it knows nothing about any particular game. Rulesets (layer 4)
supply names, formulas, and rules, and plug behavior into the resolution
pipeline described here. See [ADR-0006](../docs/adr/0006-engine-model.md).

All values are integers within `[-(2^53 - 1), 2^53 - 1]`, as in expressions.
Names (of stats, checks, tags, modifiers) follow the expression `IDENTIFIER`
rule, such as `strength` or `ability.str`, so that they can be used as
variables in formulas.

## Modifiers

A modifier changes a value and records why.

```json
{
  "id": "bless",
  "source": "spell.bless",
  "target": "#attack",
  "operation": "add",
  "value": "1d4",
  "priority": 0,
  "group": null
}
```

| Field       | Type            | Meaning                                                        |
|-------------|-----------------|----------------------------------------------------------------|
| `id`        | name            | Identifies the modifier in results                             |
| `source`    | string          | What produced it, for display ("spell.bless"); optional, default `""` |
| `target`    | string          | A stat or check name (`strength`), or a tag prefixed with `#` (`#attack`) |
| `operation` | enum            | `set`, `add`, `multiply`, `divide`, `minimum`, `maximum`, `tag` |
| `value`     | expression text | Evaluated with the variables of the value being modified; for `tag`, a name |
| `priority`  | integer         | Breaks ties (see below); optional, default `0`                 |
| `group`     | name or `null`  | Modifiers sharing a group do not stack; optional, default `null` |

A modifier is validated when it is created. Each of these is an
`invalid_modifier` error whose subject is the modifier's `id`: an `id`, `group`,
or target name that is not a valid name; an unknown `operation`; a `priority`
outside the safe integer range; a missing field. A `value` that does not parse
keeps its parse error's code and position, with the modifier's `id` as subject.

### Matching

A modifier applies to a stat or check when its `target` equals the stat's or
check's name, or when its `target` is `#tag` and the stat or check carries that
tag. Modifiers whose target matches nothing have no effect.

### Applying modifiers

Given a base value and the modifiers that apply to it:

1. **Groups.** Among modifiers sharing a non-null `group`, only one takes
   effect: the one with the highest `priority`, and among equal priorities the
   one listed first. The others are recorded as *suppressed*.
2. **Phases.** The remaining modifiers are applied in this phase order. Within
   a phase, they are applied in the order listed.

| Phase | Operation  | Effect                                                              |
|-------|------------|---------------------------------------------------------------------|
| 1     | `set`      | Replaces the base value. If several apply, the highest `priority` wins, then the first listed; the others are suppressed. |
| 2     | `add`      | Adds the value (which may be negative)                              |
| 3     | `multiply` | Multiplies by the value                                             |
| 4     | `divide`   | Divides by the value, rounding down; the value must be positive     |
| 5     | `minimum`  | Raises the result to at least the value                             |
| 6     | `maximum`  | Lowers the result to at most the value                              |

Because `minimum` is applied before `maximum`, a conflicting pair resolves to
the maximum.

A result outside the safe integer range at any phase is an `overflow` error with
the modifier's `id` as subject and no position. A `divide` value that is not
positive is an `invalid_modifier` error.

The outcome of applying modifiers records which modifiers were **applied**, in
application order (phase, then listed order), and which were **suppressed**, in
listed order. Modifiers that did not match appear in neither list.

### Tag modifiers

A `tag` modifier marks a check or damage roll instead of changing a number: its
`value` is a name (not an expression), and an effective `tag` modifier adds that
name to the resolution's tags in the `modify` stage, where hooks can read it.
For example, a ruleset represents advantage as a `tag` modifier with value
`advantage` and a hook that acts on it. Tags are a set, so several modifiers
adding the same tag have the same effect as one.

`tag` modifiers take part in matching and in groups like any other. They come
before every phase in application order (in listed order). When resolving
stats or applying modifiers to a value, `tag` modifiers are ignored: they are
not applied, suppressed, or listed. A `tag` value that is not a valid name is
`invalid_modifier`.

### Dice in modifier values

For **checks**, `set` and `add` values may contain dice; they become part of the
check's single roll (see [Checks](#checks)). Every other modifier value must be
free of dice, and so must all modifier values for **stats**. A dice term where
none is allowed is a `dice_not_allowed` error, positioned at the first dice term
of the offending expression.

## Stats

A stat is a named integer, such as a score, a bonus, or a speed. A **stat
block** defines a set of stats:

```json
{
  "stats": {
    "ability.str":     { "base": 15, "tags": ["ability"] },
    "ability.str_mod": { "formula": "(ability.str - 10) / 2", "tags": ["ability_mod"] },
    "armor_class":     { "formula": "10 + ability.dex_mod" }
  }
}
```

Each stat has exactly one of:

- `base`: an integer, or
- `formula`: a dice-free expression whose variables are other stats.

and optional `tags` (names). The **value** of a stat is its base (or the value
of its formula), with the matching modifiers applied.

A stat block is validated when it is created: a stat with an invalid name,
both or neither of `base` and `formula`, a `base` outside the safe range, invalid
tags, or unknown fields is an `invalid_definition` error with the stat's name as
subject. A formula that does not parse keeps its parse error (subject: the
stat); a formula containing dice is `dice_not_allowed` (subject: the stat).
Stats are validated in name order (ascending, by character code).

### Resolution

Resolving a stat block with a list of modifiers produces, for every stat, its
value and the applied and suppressed modifier ids.

- A formula's variables take the resolved values of the stats they name,
  including those stats' modifiers. So a modifier to `ability.str` also changes
  `ability.str_mod`.
- Modifier values may also refer to stats.
- Resolution is deterministic and does not use random numbers.

Resolution proceeds in this order, reporting the first error found:

1. **Dice in modifiers.** For each stat in name order, each matching modifier
   (suppressed or not) in listed order: a value containing dice is
   `dice_not_allowed` (subject: the modifier).
2. **Cycles.** A stat *depends on* the stats named by the variables of its
   formula and of the values of its matching modifiers. If any stats lie on a
   dependency cycle (including a stat depending on itself), the error is
   `circular_dependency` with, as subject, the first such stat in name order.
3. **Evaluation.** Stats are resolved in name order. Resolving a stat first
   resolves the stats it depends on, in name order, then evaluates its base or
   formula, then applies its modifiers. A variable that is not a stat is
   `unknown_variable` (subject: the stat whose formula, or the modifier whose
   value, names it; position: within that expression). Arithmetic errors
   (`division_by_zero`, `overflow`) and non-positive divisors
   (`invalid_modifier`) are reported likewise.

## Resources

A resource is a quantity that is spent and restored, such as hit points or
uses of an ability.

| Field     | Meaning                                    |
|-----------|--------------------------------------------|
| `current` | Present amount; default `maximum`          |
| `minimum` | Lowest allowed amount; default `0`         |
| `maximum` | Highest allowed amount                     |

All three are safe integers, `minimum <= maximum`, and
`maximum - minimum <= 2^53 - 1`; otherwise the definition is
`invalid_definition` (no subject). `current` is clamped into the range when the
resource is created.

| Operation        | Result                                                         |
|------------------|----------------------------------------------------------------|
| `change(amount)` | Adds `amount` (negative to spend), clamped to the range        |
| `set(amount)`    | Sets the amount, clamped to the range                          |

Both return a **resource change**: `{ "before", "after", "requested", "applied" }`.
`requested` is the change asked for (`amount` for `change`, `amount - before`
for `set`), and `applied = after - before`, which is smaller in magnitude than
`requested` when clamping occurs. An `amount` that is not a safe integer is
`invalid_amount`; a `requested` outside the safe range is `overflow`. Neither
changes the resource. Rulesets build richer behavior (temporary amounts,
overflow damage) on top. Here `maximum` is a fixed integer; units derive bounds
from stats (see [units](units.md)).

## Checks

A check rolls an expression, applies modifiers, and optionally compares the
total to a target number.

```json
{
  "name": "attack.melee",
  "tags": ["attack"],
  "roll": "1d20",
  "target_number": 15,
  "comparator": "at_least",
  "modifiers": [ ],
  "variables": { "ability.str_mod": 3 }
}
```

| Field           | Meaning                                                           |
|-----------------|-------------------------------------------------------------------|
| `name`          | Name of the check; modifiers may target it                         |
| `tags`          | Optional tags; modifiers may target them with `#tag`               |
| `roll`          | The base roll expression                                           |
| `target_number` | Optional integer to compare against                                |
| `comparator`    | `at_least` (default), `greater_than`, `at_most`, `less_than`, `equal` |
| `modifiers`     | Candidate modifiers; those matching the check apply               |
| `variables`     | Values for variables in `roll` and modifier values                 |

A check request is validated when it is created. An invalid name, invalid
tags, a `target_number` outside the safe range, an unknown `comparator`, or a
missing `roll` is `invalid_definition` (subject: the check's name, or no subject
if the name itself is invalid). A `roll` that does not parse keeps its parse
error (subject: the check). Variables are validated as in expressions
(`invalid_variable`, subject: the check).

### Computing the total

1. Select the matching modifiers and apply groups, as for stats.
2. The **base expression** is `roll`, or the winning `set` modifier's value.
3. The **combined expression** is the base expression in parentheses, followed
   by ` + (value)` for each `add` modifier in order: for example
   `(1d20) + (ability.str_mod) + (1d4)`.
4. The combined expression is evaluated once, with `variables`, producing one
   roll result. Dice are therefore rolled in a fixed order: base first, then
   each added value. Errors here (including `expression_too_long` for a long
   combined expression) have the check as subject and positions within the
   combined expression.
5. `multiply`, `divide`, `minimum`, and `maximum` modifiers are applied to the
   roll's total, giving the check's **total**.
6. If `target_number` is present, **success** is the comparison of total with
   target number, and **margin** is `total - target_number` (an `overflow`
   error, subject the check, if outside the safe range). Otherwise both are
   `null`.

Dice in the value of a matching `multiply`, `divide`, `minimum`, or `maximum`
modifier (suppressed or not) are reported in the `modify` stage, in listed
order, before anything is rolled.

### Check result

```json
{
  "name": "attack.melee",
  "expression": "(1d20) + (ability.str_mod) + (1d4)",
  "roll": { "...": "a RollResult for the combined expression" },
  "total": 21,
  "target_number": 15,
  "comparator": "at_least",
  "success": true,
  "margin": 6,
  "applied": ["str", "bless"],
  "suppressed": [],
  "tags": []
}
```

`applied` and `suppressed` list modifier ids in application order and in listed
order respectively. `tags` is the sorted list of the resolution's tags: those
added by effective `tag` modifiers and those added by pipeline hooks (for
example, a ruleset might add `critical_hit`). The check request's own `tags`
are not repeated there.

## Damage

A damage roll rolls one or more typed **parts**, applies modifiers to each, and
reports the amount of each part. It is resolved by the damage pipeline (below).

```json
{
  "name": "scimitar",
  "tags": ["critical_hit"],
  "parts": [
    { "type": "slashing", "roll": "1d6 + 2", "tags": ["weapon"] },
    { "type": "fire", "roll": "1d4" }
  ],
  "modifiers": [ ],
  "variables": { }
}
```

| Field       | Meaning                                                               |
|-------------|-----------------------------------------------------------------------|
| `name`      | Name of the damage roll, for display                                   |
| `tags`      | Optional tags, read by hooks (for example `critical_hit`)              |
| `parts`     | At least one part: a damage `type` (name), a `roll` (expression), optional `tags` |
| `modifiers` | Candidate modifiers                                                    |
| `variables` | Values for variables in rolls and modifier values                      |

A damage request is validated when it is created, like a check request
(`invalid_definition`, subject: the damage roll's name; parse errors keep their
code and position with that subject; `invalid_variable`). An empty `parts` list
is `invalid_definition`.

**Matching.** Each part is matched as a target named `damage.<type>` whose tags
are the request's tags and the part's tags. So a modifier targeting
`damage.fire` changes fire parts, and one targeting `#weapon` changes parts
tagged `weapon`. A part's type is a name without dots.

**Computing each part.** For each part, in order, exactly as a check computes
its total (modifier selection, `set` replacing the roll, a combined expression
of the base and each `add` value, then the remaining phases), except that the
combined expression is built in the `modify` stage, the parts are rolled in the
`roll` stage in order with the same random source, and the part's **amount** is
the result raised to at least `0`: damage is never negative.

**Damage result.**

```json
{
  "name": "scimitar",
  "parts": [
    { "type": "slashing", "expression": "(1d6 + 2)", "roll": { "...": "a RollResult" }, "amount": 6, "applied": [], "suppressed": [] }
  ],
  "total": 6,
  "tags": ["critical_hit"]
}
```

`total` is the sum of the amounts (`overflow`, subject the damage roll, if
outside the safe range). `tags` is the sorted set of the request's tags and the
tags added during resolution.

## Resolution pipeline

Checks are resolved by a **pipeline**: a fixed sequence of stages through which
a mutable *resolution* passes. Rulesets and overlays add **hooks** to stages to
change what happens, without changing the engine.

| Stage      | Default behavior (the engine's own hook)                     | Typical ruleset use                        |
|------------|--------------------------------------------------------------|--------------------------------------------|
| `build`    | None (the request was validated when created)                | Add modifiers from conditions or equipment |
| `modify`   | Selects matching modifiers, applies groups and `set`         | Turn advantage into a `set` of `2d20kh1`   |
| `roll`     | Builds and evaluates the combined expression                 | Reroll certain dice                        |
| `evaluate` | Applies the remaining phases; computes success and margin   | Natural results, critical hits             |
| `finalize` | Produces the check result                                    | Add tags, record history                   |

### Hooks

- A hook is a function of the resolution, registered on one stage with an
  integer **order** (default `0`).
- Within a stage, hooks run in ascending order; equal orders run in
  registration order. The engine's default hook for each stage has order `0`
  and is registered first, so a ruleset hook with a negative order runs before
  it and one with a positive order runs after it.
- A hook may read anything in the resolution and change what its stage owns:
  the request (`build`, `modify`), the modifier lists (`modify`), the roll
  result (`roll`), total, success, margin, and tags (`evaluate`, `finalize`).
- A hook that rolls dice must use the resolution's random source, so seeded
  resolutions remain reproducible.

The hook mechanism is behavior, so it is tested by each implementation's own
tests. Conformance vectors cover the default pipeline.

### The damage pipeline

Damage rolls have their own pipeline with the same stages and hook rules. Its
resolution holds the request, the random source, the tags, and one part
resolution per part (effective and suppressed modifiers, base expression,
combined expression, roll, amount).

| Stage      | Default behavior                                                     | Typical ruleset use                  |
|------------|----------------------------------------------------------------------|--------------------------------------|
| `build`    | None                                                                 | Add damage from features             |
| `modify`   | Per part: selects modifiers; builds base and combined expressions; adds tags from `tag` modifiers | Double dice on a critical hit |
| `roll`     | Evaluates each part's combined expression, in part order             | Reroll low damage dice               |
| `evaluate` | Applies the remaining phases; raises amounts to at least `0`         | Minimum damage                       |
| `finalize` | Produces the damage result                                           | Record history                       |

## Errors

These extend the error codes of [expressions](expressions.md). Engine errors
carry a **subject**: the name of the stat or check, or the id of the modifier,
involved; or `null`. Errors raised while parsing or evaluating an expression
keep that expression's code and position and gain the subject. In conformance
vectors, `position` and `subject` are omitted when `null`.

| Code                  | Subject             | When                                               |
|-----------------------|---------------------|----------------------------------------------------|
| `invalid_definition`  | stat or check name  | Malformed stat block, resource, or check request (missing or conflicting fields, bad names, `minimum > maximum`) |
| `invalid_modifier`    | modifier id         | Malformed modifier, or a `divide` value that is not positive |
| `invalid_amount`      | none                | A resource operation's amount is not a safe integer |
| `dice_not_allowed`    | stat name or modifier id | A dice term where only dice-free expressions are allowed |
| `circular_dependency` | stat name           | Stats depend on each other in a cycle              |
| `unknown_variable`    | stat name or modifier id | A formula or modifier value names a missing variable |

## Conformance vectors

| File                          | Cases                                                    |
|-------------------------------|----------------------------------------------------------|
| `engine/modifiers.json`       | target (name, tags), base value, modifiers, variables → value, applied, and suppressed; or error |
| `engine/stats.json`           | stat block + modifiers → every stat's value, applied, and suppressed; or error |
| `engine/resources.json`       | resource + operations → initial amount and resource changes; or error |
| `engine/checks.json`          | check request + seed → check result (default pipeline); or error |
