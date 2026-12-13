# Units: templates, units, and their resolution

Status: v0 (draft). Conformance vectors: [`conformance/units/`](conformance/units/).

**Pending implementation (M7, [ADR-0010](../docs/adr/0010-saves-and-conditions.md), proposed):** save actions, action `conditions`, conditions, effective tags and modifiers, incoming modifiers, and `take_damage` tags, random source, and `checks`. These parts have no vectors or implementations yet.

Units are layer 3: the game entities (creatures, characters, monsters,
vehicles) that own stats, resources, and modifiers and make checks. Like the
layers below, units know nothing about any particular game, and they do not
depend on rulesets: a unit is built from a **unit template**, which a ruleset
(layer 4, see [rulesets](rulesets.md)) or the caller supplies. See
[ADR-0007](../docs/adr/0007-units-and-rulesets.md).

Values, names, and errors follow the [engine](engine.md).

## Unit templates

A unit template holds the definitions shared by every unit made from it:
default stats, resource definitions, and check definitions.

```json
{
  "stats": {
    "ability.dex":     { "base": 10, "tags": ["ability"] },
    "ability.dex_mod": { "formula": "(ability.dex - 10) / 2" },
    "level":           { "base": 1 }
  },
  "resources": {
    "hit_points": { "maximum": "8 + level * 5" }
  },
  "checks": {
    "initiative": { "roll": "1d20 + ability.dex_mod", "tags": ["dexterity"] }
  }
}
```

All fields (`stats`, `resources`, `checks`, `actions`, `conditions`, `damage`) are optional;
the maps default to `{}` and `damage` to `null`. Unknown fields are
`invalid_definition` (no subject).

| Entry                | Fields                                                          |
|----------------------|-----------------------------------------------------------------|
| stat                 | As in an engine stat block: exactly one of `base` and `formula`; optional `tags` |
| resource definition  | `maximum`: dice-free expression text; `minimum`: dice-free expression text, default `"0"`; `initial`: dice-free expression text, the starting amount (template only), default the maximum |
| check definition     | `roll`: expression text; `tags`: names, default `[]`; `comparator`: default `"at_least"` |
| action definition    | See [Actions](#actions)                                         |
| condition definition | See [Conditions](#conditions)                                   |

`damage` names where damage goes (see [Taking damage](#taking-damage)):
`{"resource": name, "buffers": [names]}` (`buffers` default `[]`), every name a
resource of the template (`invalid_definition`, subject `damage`, otherwise).
Normalized forms:
- a resource definition includes `initial` only when given;
- an action has either `check` (normalized) and `against` only when given, or
  `save` (both fields) and `on_success`; then `damage` (each part with `type`,
  `roll`, sorted `tags`, and `when` only when given); and `conditions` only
  when non-empty;
- a condition definition has all five fields: modifiers each with all seven
  fields, and `tags`, `includes`, and `blocked_by` sorted;
- `damage` has both fields.

A template is validated when it is created, in this order, reporting the first
error: stats, as an engine stat block; then resource definitions in name order;
then check definitions in name order; then action definitions in name order; then
condition definitions in name order, then their `includes` (see
[Conditions](#conditions)); then `damage`. For a resource or check definition, an
invalid name, a missing required field, a value of the wrong type, invalid tags,
an unknown comparator, or an unknown field is `invalid_definition` with the
entry's name as subject. Expression text that does not parse keeps its parse
error (subject: the entry); dice in a resource bound are `dice_not_allowed`
(subject: the resource). Checks may contain dice.

Within one entry, the structural checks (`invalid_definition`) come before
parsing; `maximum` is parsed and checked for dice before `minimum`, then
`initial`. Validation is
structural: whether a formula's variables exist is known only when a unit is
resolved.

Tags everywhere in this document are sets: duplicates are ignored, and tags are
serialized in ascending order.

**Normalized form.** A template serializes with all three maps present and in
name order; a stat as `{"base": n}` or `{"formula": text}`, plus `tags` only
when non-empty; a resource definition with both `maximum` and `minimum`; a
check definition with `roll`, `tags`, and `comparator`. Expression text is kept
as given.

## Units

A unit is a mutable game entity created from a template and its own data:

```json
{
  "id": "scout",
  "name": "Scout",
  "tags": ["humanoid"],
  "stats": { "ability.dex": { "base": 16 } },
  "resources": { "hit_points": { "current": 9 } },
  "modifiers": [
    { "id": "boots", "target": "ability.dex", "operation": "add", "value": "2" }
  ]
}
```

| Field       | Type                  | Meaning                                                       |
|-------------|-----------------------|---------------------------------------------------------------|
| `id`        | name                  | Identifies the unit                                           |
| `name`      | string                | Display name; optional, default `""`                          |
| `tags`      | names                 | Descriptive labels ("humanoid"); optional, default `[]`       |
| `stats`     | stat entries          | Added to, or replacing by name, the template's stats; optional |
| `resources` | resource entries      | See below; optional                                           |
| `actions`   | action definitions    | Added to the template's, replacing by name; optional, default `{}` |
| `conditions` | names                | Active conditions, each defined by the template (see [Conditions](#conditions)); optional, default `[]` |
| `modifiers` | modifiers             | Apply to the unit's stats and checks; optional, default `[]`  |

Unit tags are descriptive: modifiers match stats and checks by *their* tags, not
the unit's. A unit's **effective tags** add those of its conditions (see
[Conditions](#conditions)); hooks and `vs.<tag>` check tags use the effective
tags.

A **resource entry** has optional `current` (a safe integer), `maximum`, and
`minimum` (dice-free expression text). Its bounds are the entry's `maximum` and
`minimum` where given, otherwise the template definition's. A resource entry
with no template definition must give `maximum` (its `minimum` defaults to
`"0"`). Every template resource exists on every unit, whether or not the unit
has an entry for it.

A unit is validated when it is created, in this order, reporting the first
error: the unit's own fields (`invalid_definition`, subject: the unit's `id` if
it is a string, otherwise none, for a bad `id`, `name`, or `tags`, or an unknown
field); its stats, merged with the template's, as an engine stat block; its
resource entries in name order (`invalid_definition`, subject: the resource, for
unknown fields, a bad `current`, or a missing `maximum`; parse and dice errors
as in templates); then its actions, as in templates; then its modifiers in listed
order, as engine modifiers; then its conditions in listed order (a name the
template does not define is `unknown_condition`, subject: the name). A
condition given that one of the unit's own tags blocks is kept: blocking
applies only when a condition is added.

### Resolution

Resolving a unit computes, in this order, reporting the first error:

1. **Stats**: the merged stat block resolved with the unit's effective
   modifiers (its own, then its conditions'; see [Conditions](#conditions)),
   as in the engine. Errors are the engine's.
2. **Resources**, in name order: `minimum`, then `maximum`, evaluated with the
   resolved stat values as variables. An unknown variable or arithmetic error
   keeps its code and position with the resource as subject. A range with
   `minimum > maximum` or wider than `2^53 - 1` is `invalid_definition`
   (subject: the resource).
3. **Clamping.** Each resource's `current` is clamped into its range. A resource
   whose `current` was never set starts at its `initial` amount (evaluated like
   the bounds), or its `maximum` if it has none. The clamped value is
   kept: when a maximum falls, the current amount falls with it and does not
   return when the maximum rises again.

Every unit operation below begins by resolving the unit, so it always sees
up-to-date stats and bounds. A failed resolution changes nothing.

A resolution result is:

```json
{
  "stats": { "ability.dex": { "value": 18, "applied": ["boots"], "suppressed": [] } },
  "resources": { "hit_points": { "current": 9, "minimum": 0, "maximum": 13 } }
}
```

with both maps in name order.

### Operations

Each operation validates what it can without resolving (an unknown resource or
check name), then resolves the unit, then performs the operation. Clamping done
by resolution is kept even if the operation then fails.

| Operation                                  | Result                                                      |
|--------------------------------------------|-------------------------------------------------------------|
| `resolve()`                                | The resolution result                                       |
| `variables()`                              | The resolved stat values, by name                          |
| `change_resource(name, amount)`            | An engine resource change, after resolution                 |
| `set_resource(name, amount)`               | An engine resource change, after resolution                 |
| `check(name, target_number?, modifiers?, variables?, rng?)` | A check result                             |
| `act(name, target, modifiers?, variables?, rng?)` | An action result (see [Actions](#actions))                |
| `take_damage(instances, tags?, rng?)`      | An intake result (see [Taking damage](#taking-damage))      |
| `add_modifier(modifier)`, `remove_modifier(id)` | Change the unit's modifiers; removal returns whether one was removed, and removes the first with that id |
| `add_condition(name)`, `remove_condition(name)` | Change the unit's conditions; each returns whether the list changed (see [Conditions](#conditions)) |
| `active_conditions()`                      | The conditions in effect, including those reached through `includes`, in name order |
| `effective_tags()`                         | The unit's own tags and its conditions' (see [Conditions](#conditions)), sorted |
| `to_dict()`                                | The unit's data, as above, without resolving                |

A resource name that is not one of the unit's resources is `unknown_resource`
(subject: the name). Resource amounts follow the engine (`invalid_amount`,
`overflow`), checked after resolution.

### Checks

`check(name, ...)` resolves the unit, then resolves an engine check request
through the unit's check pipeline (see [Pipelines](#pipelines)):

| Request field   | Value                                                           |
|-----------------|-----------------------------------------------------------------|
| `name`          | `name`                                                          |
| `roll`, `tags`, `comparator` | From the template's check definition                |
| `target_number` | From the call; default `null`                                   |
| `modifiers`     | The unit's effective modifiers, then the call's, in that order  |
| `variables`     | The resolved stat values, then the call's variables, which replace stats of the same name |

A name with no check definition is `unknown_check` (subject: the name). Errors
from resolving the unit or the check are reported as they are.

### Actions

An action is something a unit does to a target: an attack is the usual
example. Templates define actions by name in `actions`; a unit's own `actions`
field (same form) adds to them, replacing by name.

```json
{
  "scimitar": {
    "check": { "roll": "1d20 + 4", "tags": ["attack_roll", "melee", "weapon"] },
    "against": "armor_class",
    "damage": [
      { "type": "slashing", "roll": "1d6 + 2", "tags": ["weapon"] },
      { "type": "slashing", "roll": "1d4", "when": "advantage" }
    ]
  }
}
```

An action whose roll the *target* makes is a **save action**:

```json
{
  "frost_breath": {
    "save": { "check": "check.save.con", "dc": "8 + ability.con_mod + proficiency_bonus" },
    "damage": [{ "type": "cold", "roll": "3d4" }],
    "on_success": "half"
  },
  "bite": {
    "check": { "roll": "1d20 + 4", "tags": ["attack_roll", "melee"] },
    "against": "armor_class",
    "damage": [{ "type": "piercing", "roll": "1d4 + 2" }],
    "conditions": ["poisoned"]
  }
}
```

| Field     | Meaning                                                                |
|-----------|------------------------------------------------------------------------|
| `check`   | A check definition: the roll the actor makes. Exactly one of `check` and `save` |
| `against` | A stat of the target whose value is the check's target number; optional; only with `check` |
| `save`    | `{"check": name, "dc": text}`: the target makes its check of that name, against a target number from `dc`, a dice-free expression over the actor's stats |
| `on_success` | Only with `save`: `"none"` (default: a successful save takes no damage) or `"half"` (each damage part is halved, rounding down) |
| `damage`  | Damage parts dealt when the action lands; optional, default `[]`. A part is an engine damage part plus an optional `when`, a tag: the part is dealt only if the check result has that tag |
| `conditions` | Condition names added to the target when the action lands; optional, default `[]` (sorted, distinct) |

An action **lands** when its check does not fail (`success` is `true` or
`null`), or, for a save action, when the save fails (`success` is `false`).

An invalid action is `invalid_definition` with the action's name as subject:
an unknown field; neither or both of `check` and `save`; `against` or
`on_success` with the wrong form; or an invalid `save`, `when`, `conditions`
entry, or part. Its check, `dc`, and part rolls are then parsed in order,
keeping their errors with that subject; dice in `dc` are `dice_not_allowed`.
Condition names are checked against the target's template when the action is
performed, not when it is defined.

`act(name, target, ...)` performs, in order, reporting the first error:

1. An unknown action name is `unknown_action` (subject: the name).
2. Resolve the actor, then the target. Each of the action's `conditions` the
   target's template does not define is `unknown_condition` (subject: the
   name).
3. **Check**, for an action with `check`: as for `check`, through the actor's
   check pipeline, with name the action's name; the actor's stats as variables
   (then the call's); modifiers: the actor's effective modifiers, then the
   target's **incoming** modifiers (see [Conditions](#conditions)), then the
   call's; tags: the definition's tags plus `vs.<tag>` for each of the target's
   effective tags; and target number the target's resolved value of `against`
   (`unknown_variable`, subject the action, if the target has no such stat), or
   `null` without `against`. So a modifier targeting `#vs.undead` applies to
   actions against undead targets.

   **Save**, for an action with `save`: the target number is `dc` evaluated
   with the actor's stats (then the call's variables) as variables (errors keep
   their code and position, with the action as subject). The target makes its
   check named `save.check` (`unknown_check`, subject that name, if it has no
   such definition) as for `check`, through the target's check pipeline: the
   target's stats as variables; modifiers: the target's effective modifiers,
   then the call's; tags: the definition's tags plus `vs.<tag>` for each of
   the actor's effective tags.
4. **Damage**, if the action has damage parts and lands, or is a save action
   whose save succeeded with `on_success` `"half"`: an engine damage request
   named after the action, with the parts whose `when` is absent or among the
   check result's tags, the check result's tags as its tags, and the actor's
   effective modifiers then the call's, with the actor's stats (then the
   call's variables) as variables, through the actor's damage pipeline with
   the same random source.
5. **Intake**: the target takes the damage's parts as instances (below), with
   the damage result's tags and the same random source. After a successful
   save with `on_success` `"half"`, each instance's amount is the part's amount
   halved, rounding down.
6. **Conditions**: if the action landed, each of its `conditions` is added to
   the target in name order, as `add_condition` does.

The **action result** is `{ "check", "damage", "intake", "conditions" }`:
`check` is the actor's check or the target's save; `damage` and `intake` are
`null` when no damage was dealt; `conditions` lists the conditions added in
step 6 (those already present or blocked are not listed).

### Taking damage

`take_damage(instances, tags?, rng?)` applies damage to the unit. `tags` (names,
default `[]`) describe the damage, such as `critical_hit`; `rng` is the random
source for rolls hooks make (default: a system source). Each instance is exactly
`{ "type": name, "amount": non-negative safe integer }`; anything else is
`invalid_amount` (no subject). A unit whose template has no `damage` entry
cannot take damage (`invalid_definition`, subject: the unit's id, checked
first). The unit is resolved, then damage passes through the unit's **intake
pipeline**:

| Stage    | Default behavior                                                         | Typical ruleset use |
|----------|--------------------------------------------------------------------------|---------------------|
| `adjust` | For each instance, applies the unit's effective modifiers matching a target named `damage_taken.<type>` with tag `damage_taken` (dice-free, as when applying modifiers to a value, with the resolved stats as variables), then raises the result to at least `0` | Resistance, vulnerability, immunity |
| `apply`  | Spends the adjusted total: from each buffer in order, as much as it holds above its minimum; the rest from the damage resource, clamped at its minimum | Instant death, concentration |

The intake resolution carries the unit, its resolution, the instances, the
request `tags`, and `rng`, so hooks can make checks (through the unit's check
pipeline) and change resources.

The **intake result** is `{ "instances": [{ "type", "amount", "adjusted" }],
"total", "changes": [{ "resource", "before", "after", "requested", "applied" }],
"tags", "checks" }`. `total` is the sum of adjusted amounts (`overflow`, subject the
unit's id, if outside the safe range). `changes` lists the resources spent from,
in order, skipping any that gave nothing; `requested` is the negated amount
asked of that resource. `tags` is the sorted set added by hooks (none by
default), and `checks` the check results hooks made, in order (none by
default). So a modifier `add -5` targeting `#damage_taken` reduces every
instance, and one targeting `damage_taken.fire` only fire. A hook that changes
a resource after `apply` updates that resource's entry in `changes` (`after`,
and `applied` as `after - before`).

### Conditions

A condition is a named state a unit can be in, such as being poisoned. A
template defines conditions by name:

```json
{
  "conditions": {
    "poisoned": {
      "modifiers": [
        { "id": "poisoned.attack", "target": "#attack_roll", "operation": "tag", "value": "disadvantage" }
      ],
      "blocked_by": ["immunity.condition.poisoned"]
    },
    "prone": {
      "incoming": [
        { "id": "prone.melee", "target": "#melee", "operation": "tag", "value": "advantage" }
      ]
    },
    "unconscious": { "includes": ["incapacitated", "prone"] }
  }
}
```

| Field        | Meaning                                                              |
|--------------|----------------------------------------------------------------------|
| `modifiers`  | Engine modifiers that apply to the unit while the condition is active: to its stats, its checks, and the damage it takes; optional, default `[]` |
| `incoming`   | Engine modifiers that apply to an actor's check in an action targeting the unit (not to saves); optional, default `[]` |
| `tags`       | Names added to the unit's effective tags while active; optional, default `[]` |
| `includes`   | Names of other conditions that are also active while this one is; optional, default `[]` |
| `blocked_by` | Tags: the condition cannot be added to a unit whose effective tags include any of them; optional, default `[]` |

A condition definition is `invalid_definition` (subject: the condition) for an
invalid name, an unknown field, or a field of the wrong form; its modifiers are
then validated as engine modifiers in order (`modifiers`, then `incoming`). An
`includes` name the template does not define is `unknown_condition` (subject:
that name). A condition that reaches itself through `includes` is
`circular_dependency` (subject: the first condition, in name order, on a
cycle).

A unit's **active conditions** are its `conditions` and, transitively, every
condition they include. Each active condition counts once, however it is
reached. In name order of the active conditions:

- **Effective tags** are the unit's own tags, plus, for each active condition,
  `condition.<name>` and its `tags`.
- **Effective modifiers** are the unit's own modifiers, then each active
  condition's `modifiers` in listed order.
- **Incoming modifiers** are each active condition's `incoming` in listed
  order.

`add_condition(name)`: an undefined name is `unknown_condition` (subject: the
name). The condition is not added, and the result is `false`, if the unit
already has it in `conditions` or if the unit's effective tags include one of
its `blocked_by` tags. Otherwise it is appended and the result is `true`.
`remove_condition(name)` removes it from `conditions` and returns whether it
was there; conditions active only through `includes` cannot be removed on
their own. Conditions have no duration: callers remove them.

### Pipelines

Each unit has three pipelines, each with the engine's default hooks plus any
added by a ruleset: **check** (the engine's check pipeline), **damage** (the
engine's damage pipeline), and **intake** (above). Hooks follow the engine's
rules in all three.

`to_dict()` returns the unit's data: `id`, `name`, `tags`, `stats` (the unit's
own, normalized as in templates), `resources`, `actions` (the unit's own,
normalized), `modifiers` (each with all
seven fields), and `conditions` (the unit's own list, in the order given and
added), with maps in name order. A resource appears if the unit has an
entry for it (its given `maximum` and `minimum`) or once its `current` is known;
`current` is present once it has been set or resolved.

## Errors

These extend the engine's errors.

| Code               | Subject        | When                                          |
|--------------------|----------------|-----------------------------------------------|
| `unknown_resource` | resource name  | A resource operation names no resource of the unit |
| `unknown_check`    | check name     | `check` names no check definition             |
| `unknown_action`   | action name    | `act` names no action definition              |
| `unknown_condition` | condition name | A unit, an action, an `includes`, or `add_condition` names a condition the template does not define |

## Conformance vectors

| File                     | Cases                                                         |
|--------------------------|---------------------------------------------------------------|
| `units/resolve.json`     | template + unit → resolution result; or error (template, unit, or resolution) |
| `units/operations.json`  | unit + operations (resolve, variables, resource changes, modifier changes) → each result and the serialized unit; or error |
| `units/checks.json`      | unit + check call + seed → check result (default pipeline); or error |
| `units/actions.json`     | actor + target + action call + seed → action result and the target's resources; or error (attacks, save actions with `on_success`, conditions added and blocked, incoming modifiers) |
| `units/damage.json`      | unit + `take_damage` calls → intake results and resources; or error |
| `units/conditions.json`  | template with conditions + unit + operations (add, remove, active conditions, effective tags, resolve, check) → each result and the serialized unit; or error (unknown and circular conditions, blocking) |
