# Engine: modifiers, stats, resources, checks, and resolution

Status: v0 (draft, design review). Conformance vectors: `conformance/engine/`
(to be added with the implementation).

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
| `operation` | enum            | `set`, `add`, `multiply`, `divide`, `minimum`, `maximum`       |
| `value`     | expression text | Evaluated with the variables of the value being modified       |
| `priority`  | integer         | Breaks ties (see below); optional, default `0`                 |
| `group`     | name or `null`  | Modifiers sharing a group do not stack; optional, default `null` |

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

### Dice in modifier values

For **checks**, `set` and `add` values may contain dice; they become part of the
check's single roll (see [Checks](#checks)). Every other modifier value must be
free of dice, and so must all modifier values for **stats**. A dice term where
none is allowed is a `dice_not_allowed` error.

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

### Resolution

- A formula's variables take the resolved values of the stats they name,
  including those stats' modifiers. So a modifier to `ability.str` also changes
  `ability.str_mod`.
- Modifier values may also refer to stats.
- Stats are resolved in dependency order. A cycle is a `circular_dependency`
  error naming one stat on the cycle (the first, in name order).
- A formula or modifier value naming a stat that does not exist is an
  `unknown_variable` error.

Resolution is deterministic and does not use random numbers.

## Resources

A resource is a quantity that is spent and restored, such as hit points or
uses of an ability.

| Field     | Meaning                                    |
|-----------|--------------------------------------------|
| `current` | Present amount                             |
| `minimum` | Lowest allowed amount; default `0`         |
| `maximum` | Highest allowed amount                     |

`minimum <= maximum` is required; `current` is clamped into the range when the
resource is created.

| Operation        | Result                                                         |
|------------------|----------------------------------------------------------------|
| `change(amount)` | Adds `amount` (negative to spend), clamped to the range        |
| `set(amount)`    | Sets the amount, clamped to the range                          |

Both return a **resource change**: `{ "before", "after", "requested", "applied" }`,
where `applied = after - before` may be smaller in magnitude than `requested`
when clamping occurs. Rulesets build richer behavior (temporary amounts,
overflow damage) on top. In v0 `maximum` is a fixed integer; deriving it from a
stat arrives with units (layer 3).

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

### Computing the total

1. Select the matching modifiers and apply groups, as for stats.
2. The **base expression** is `roll`, or the winning `set` modifier's value.
3. The **combined expression** is the base expression in parentheses, followed
   by ` + (value)` for each `add` modifier in order: for example
   `(1d20) + (ability.str_mod) + (1d4)`.
4. The combined expression is evaluated once, with `variables`, producing one
   roll result. Dice are therefore rolled in a fixed order: base first, then
   each added value.
5. `multiply`, `divide`, `minimum`, and `maximum` modifiers are applied to the
   roll's total, giving the check's **total**.
6. If `target_number` is present, **success** is the comparison of total with
   target number, and **margin** is `total - target_number`. Otherwise both are
   `null`.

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
order respectively. `tags` is a sorted list of names added by pipeline hooks
(for example, a ruleset might add `critical`); the default pipeline adds none.

## Resolution pipeline

Checks are resolved by a **pipeline**: a fixed sequence of stages through which
a mutable *resolution* passes. Rulesets and overlays add **hooks** to stages to
change what happens, without changing the engine.

| Stage      | Default behavior (the engine's own hook)                     | Typical ruleset use                        |
|------------|--------------------------------------------------------------|--------------------------------------------|
| `build`    | Validates the request                                        | Add modifiers from conditions or equipment |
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

## Errors

These extend the error codes of [expressions](expressions.md). Engine errors
carry a **subject**: the name of the stat or the id of the modifier involved,
or `null`. Errors raised while evaluating an expression keep that expression's
code and position and gain the subject.

| Code                  | Subject             | When                                               |
|-----------------------|---------------------|----------------------------------------------------|
| `invalid_definition`  | stat or check name  | Malformed stat block, resource, or check request (missing or conflicting fields, bad names, `minimum > maximum`) |
| `invalid_modifier`    | modifier id         | Malformed modifier, or a `divide` value that is not positive |
| `dice_not_allowed`    | stat name or modifier id | A dice term where only dice-free expressions are allowed |
| `circular_dependency` | stat name           | Stats depend on each other in a cycle              |
| `unknown_variable`    | stat name or modifier id | A formula or modifier value names a missing variable |

## Planned conformance vectors

| File                          | Cases                                                    |
|-------------------------------|----------------------------------------------------------|
| `engine/modifiers.json`       | base value + modifiers → value, applied and suppressed ids |
| `engine/stats.json`           | stat block + modifiers → all resolved values; or error   |
| `engine/resources.json`       | resource + operations → resource changes                 |
| `engine/checks.json`          | check request + seed → check result; or error            |
