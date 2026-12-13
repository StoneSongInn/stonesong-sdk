# ADR-0006: Engine model of modifiers, stats, checks, and a hook pipeline

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

Layer 2 must support the mechanics shared by most tabletop games (bonuses and
penalties, derived values, spendable resources, rolls against a target) while
staying game-agnostic, per ADR-0001. Rulesets differ most in how modifiers
stack and in special cases around rolls (advantage, critical hits, rerolls).
Those differences must be expressible by rulesets without changing the engine,
and the engine's behavior must be identical across languages.

## Decision

1. **One modifier type** with six operations applied in fixed phases: `set`,
   `add`, `multiply`, `divide`, `minimum`, `maximum`. Modifier values are
   expressions, so a modifier can be `+2`, `+1d4`, or `+ability.str_mod`.
2. **Targets are names or tags.** A modifier targets one stat or check by name,
   or every stat or check carrying a tag (`#attack`). No implicit hierarchy:
   `ability.str` does not match `ability.str_mod`.
3. **Stacking is opt-in through groups.** Modifiers stack by default; those
   sharing a `group` do not, and the highest `priority` wins. Rulesets encode
   their own stacking rules by assigning groups and priorities.
4. **Stats are data.** A stat block maps names to a base or a dice-free formula,
   resolved in dependency order; modifiers to a stat flow into formulas that use
   it.
5. **A check is one roll.** The base roll (or a `set` replacement such as
   `2d20kh1`) and every `add` value are combined into a single expression and
   evaluated once, so the result shows every die and dice are rolled in a
   defined order.
6. **Rules plug into a pipeline.** Check resolution passes through the stages
   `build`, `modify`, `roll`, `evaluate`, `finalize`. Hooks run in ascending
   order around the engine's default hook (order 0). Game-specific behavior,
   such as advantage or critical hits, lives in ruleset hooks.

## Consequences

- Most ruleset differences become data (groups, priorities, tags) or small
  hooks, keeping the engine stable.
- Results explain themselves: every check reports the combined expression, all
  dice, and which modifiers applied or were suppressed.
- Hooks are code, so cross-language consistency of hook behavior relies on each
  ruleset's own tests; the engine's default behavior is pinned by vectors.
- Stacking rules that compare rolled values (for example, "only the larger of
  two dice bonuses applies") cannot be decided before rolling and must be
  implemented as hooks.
