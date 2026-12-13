# Architecture

stonesong-sdk is a set of matching libraries in Python, Go, and JavaScript. They
are built bottom-up: a generic dice engine at the base, with game-specific
behavior added in higher layers and, wherever possible, in data.

## Layers

Each layer depends only on the layers below it. Layers L0 to L3 contain nothing
specific to any game.

| Layer | Package    | Responsibility                                                         |
|-------|------------|------------------------------------------------------------------------|
| L0    | `rng`      | `RandomSource` interface; a seedable deterministic generator and a system (cryptographic) generator |
| L1    | `dice`     | Parse dice notation into an expression tree; evaluate it into a `RollResult` that records every die |
| L2    | `engine`   | `Modifier`, `Stat`, `Resource`, checks, damage rolls, and their resolution pipelines |
| L3    | `units`    | `Unit`, the base for creatures, characters, monsters, and other game entities; actions and taking damage |
| L4    | `rulesets` | `Ruleset` interface, registry, and configuration loading; the `core` and `srd52` rulesets |
| L5    | overlays   | Optional or homebrew rules stacked on a base ruleset                   |

On top, JavaScript only: `js/src/html/` renders results and units as HTML
(escaped element trees; stat block layouts are data), styled by
`web/css/stonesong-sdk.css` ([ADR-0009](adr/0009-html-rendering.md)).

### Resolution pipelines

Every check and every damage roll passes through named stages:

```
build -> modify -> roll -> evaluate -> finalize
```

Damage a unit takes passes through `adjust -> apply`. Each unit has all three
pipelines (check, damage, intake). Rulesets and overlays attach hooks to their
stages. For example, the fifth edition ruleset (`srd52`) adds advantage in the
check pipeline's `modify` stage, critical hits in `evaluate`, and resistance in
the intake pipeline's `adjust`. Lower layers provide only generic mechanisms
(`tag` modifiers, dice transforms, typed damage, buffer resources), so game
rules are added without changing the core
([ADR-0008](adr/0008-fifth-edition-and-actions.md)).

### Selecting a ruleset

Rulesets are passed explicitly where possible (for example,
`load({"ruleset": "srd52"})` in Python). For convenience, a default can come
from the `STONESONG_SDK_RULESET` environment variable or a `stonesong-sdk.json`
configuration file (Python and Go; the JavaScript core takes these as
arguments). Overlays stack on a base:

```json
{ "ruleset": "srd52", "overlays": ["flanking"] }
```

Units never refer to rulesets: a ruleset supplies a unit template, the
pipeline hooks for the units it creates, and optionally ready-made units. Ruleset documents in `rulesets/` are
copied into each package by `tools/bundle_rulesets.py`, so no implementation
reads repository files at runtime ([ADR-0007](adr/0007-units-and-rulesets.md)).

## Cross-language contracts

The [`spec/`](../spec/) directory defines every shared behavior once
([`rng.md`](../spec/rng.md), [`expressions.md`](../spec/expressions.md),
[`engine.md`](../spec/engine.md), [`units.md`](../spec/units.md),
[`rulesets.md`](../spec/rulesets.md), [`srd52.md`](../spec/srd52.md)):

- **Grammar** for dice notation and rule formulas.
- **JSON Schemas** for serialized types. The canonical JSON form of a type is
  identical in every language, so data written by one implementation can be
  read by the others.
- **Conformance vectors**: JSON files with inputs and expected outputs. Each
  language's test suite runs all of them.
- **The RNG algorithm.** The built-in random generators of the three languages
  all differ, so the deterministic generator and its range reduction are
  specified exactly. The same seed produces the same rolls everywhere.

## Object model

The libraries are object-oriented in a way that suits each language:

| Concept        | Python               | Go                          | JavaScript             |
|----------------|----------------------|-----------------------------|------------------------|
| Interface      | `abc.ABC`, `Protocol`| `interface`                 | Base class with JSDoc  |
| Value type     | frozen `dataclass`   | `struct`                    | `class` (frozen)       |
| Specialization | Subclass             | Struct embedding            | Subclass               |

Go has no inheritance, so specialization favors composition (components and
modifiers attached to a unit) over deep class hierarchies in every language.
Names match across languages, adjusted only for each language's casing rules.

## JavaScript portability

Core modules use only language built-ins (`Math`, `JSON`, classes, and
`crypto.getRandomValues`), so the same files run in browsers and in Node. Code
that needs a host environment lives in separate modules. For example,
`js/src/html/` renders escaped HTML strings or DOM elements. `make check`
enforces this boundary.

## Decision records

Significant decisions are recorded in [`docs/adr/`](adr/).
