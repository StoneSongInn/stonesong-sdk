# Architecture

tabletopsdk is a set of matching libraries in Python, Go, and JavaScript. They
are built bottom-up: a generic dice engine at the base, with game-specific
behavior added in higher layers and, wherever possible, in data.

## Layers

Each layer depends only on the layers below it. Layers L0 to L3 contain nothing
specific to any game.

| Layer | Package    | Responsibility                                                         |
|-------|------------|------------------------------------------------------------------------|
| L0    | `rng`      | `RandomSource` interface; a seedable deterministic generator and a system (cryptographic) generator |
| L1    | `dice`     | Parse dice notation into an expression tree; evaluate it into a `RollResult` that records every die |
| L2    | `engine`   | `Check`, `Modifier`, `Stat`, `Resource`, `Effect`, and the resolution `Pipeline` |
| L3    | `units`    | `Unit`, the base for creatures, characters, monsters, and other game entities |
| L4    | `rulesets` | `Ruleset` interface, registry, and configuration loading; the `core` and `srd52` rulesets |
| L5    | overlays   | Optional or homebrew rules stacked on a base ruleset                   |

### Resolution pipeline

Every resolution (a check, an attack, a saving throw) passes through named
stages:

```
build -> modify -> roll -> evaluate -> finalize
```

Rulesets and overlays attach hooks to these stages. For example, the fifth edition ruleset (`srd52`) adds
advantage in `modify` and critical hits in `evaluate`. This is how game rules
are added without changing the core.

### Selecting a ruleset

Rulesets are passed explicitly where possible (for example,
`load({"ruleset": "srd52"})` in Python). For convenience, a default can come
from the `TABLETOPSDK_RULESET` environment variable or a `tabletopsdk.json`
configuration file (Python and Go; the JavaScript core takes these as
arguments). Overlays stack on a base:

```json
{ "ruleset": "srd52", "overlays": ["flanking"] }
```

Units never refer to rulesets: a ruleset supplies a unit template and the
pipeline hooks for the units it creates. Ruleset documents in `rulesets/` are
copied into each package by `tools/bundle_rulesets.py`, so no implementation
reads repository files at runtime ([ADR-0007](adr/0007-units-and-rulesets.md)).

## Cross-language contracts

The [`spec/`](../spec/) directory defines every shared behavior once
([`rng.md`](../spec/rng.md), [`expressions.md`](../spec/expressions.md),
[`engine.md`](../spec/engine.md), [`units.md`](../spec/units.md),
[`rulesets.md`](../spec/rulesets.md)):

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
`js/src/html/` renders HTML strings (escaped) or DOM elements. `make check`
enforces this boundary.

## Decision records

Significant decisions are recorded in [`docs/adr/`](adr/).
