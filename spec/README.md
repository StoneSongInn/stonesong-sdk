# Specification

The language-neutral contracts that every implementation must satisfy. This
directory is the source of truth: when the spec and an implementation disagree,
the implementation is wrong. The spec is versioned with the repository
(`VERSION`); documents marked "v0 (draft)" may still change.

| Path | Contents |
|------|----------|
| [`rng.md`](rng.md) | `RandomSource`, the deterministic generator (xoshiro128\*\*), seeding, and range reduction |
| [`expressions.md`](expressions.md) | Dice notation and formulas: syntax, semantics, limits, errors, canonical form, roll results, dice transforms |
| [`engine.md`](engine.md) | Modifiers (including `tag`), stats, resources, checks, damage rolls, and their pipelines |
| [`units.md`](units.md) | Unit templates, units, resolution, resources, checks, actions, taking damage, and pipelines |
| [`rulesets.md`](rulesets.md) | Ruleset documents, composition and overlays, registry, bundling, configuration |
| [`srd52.md`](srd52.md) | The fifth edition ruleset (SRD 5.2.1): names, template, hooks, ready-made units (v0 draft) |
| [`characters.md`](characters.md) | Fifth edition character sheets: from choices to numbers. Not yet in the libraries; Tome and scribe test against it (v0 draft) |
| [`grammar/expression.ebnf`](grammar/expression.ebnf) | Formal grammar for expressions |
| [`schemas/`](schemas/) | JSON Schemas for serialized types |
| [`conformance/`](conformance/) | Shared test vectors run by every implementation |

Workflow for changing a contract: the `implement-contract` skill in
`.claude/skills/`.
