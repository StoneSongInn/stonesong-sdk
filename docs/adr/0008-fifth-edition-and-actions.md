# ADR-0008: Fifth edition ruleset, actions, and damage through generic mechanisms

- **Status:** Accepted
- **Date:** 2026-12-13

## Context

Milestone M5 adds the first game content: fifth edition rules from the SRD
5.2.1. Those rules need things the lower layers do not yet have: advantage and
disadvantage (which cancel and do not stack), natural results on attack rolls,
attacks by one unit against another, typed damage, critical hits that double
dice, and resistance, vulnerability, and immunity applied in a fixed order.
Per ADR-0001 and ADR-0006, the lower layers must stay game-agnostic and game
rules must be data or ruleset hooks.

## Decision

1. **Generic mechanisms in the lower layers, rules in hooks.**
   - Engine: a `tag` modifier operation that marks a roll (for example
     `advantage`) for hooks to act on; dice transforms on expressions
     (`scale_dice`, `replace_dice`); and damage rolls with typed parts,
     resolved by a damage pipeline with the same stages and hook rules as
     checks.
   - Units: resource `initial` amounts; **actions** (a check against a stat of
     a target, then damage parts, optionally conditional on a tag of the check
     result); `vs.<tag>` check tags so modifiers can depend on the target;
     **taking damage** through an intake pipeline that spends buffer resources
     first; and a set of three pipelines (check, damage, intake) per unit.
   - Rulesets: ready-made `units` (monsters) in ruleset documents, and hook
     installers that receive all three pipelines.
2. **srd52 rules are four hooks**: advantage/disadvantage, natural 20 and 1 on
   attack rolls, critical damage, and damage defenses. Everything else
   (abilities, proficiency, saves, skills, AC, hit points, checks, monsters) is
   data.
3. **Defenses and conditions are unit tags** read by hooks
   (`resistance.fire`, `immunity.poison`), and advantage is a `tag` modifier,
   so set semantics give the SRD's "don't stack" rules for free.
4. **Monster stat blocks are partial in v0.** Only the modeled mechanics are
   included; the omissions are stated in `ATTRIBUTION.md`.
5. **Implementation in two pull requests**: first the generic additions
   (engine, units, rulesets) with their vectors; then `srd52` data, hooks, and
   vectors.

## Consequences

- The engine still knows no game: `advantage`, `critical_hit`, and resistance
  exist only in `srd52`.
- Hooks are code in three languages; the srd52 conformance vectors pin them,
  with seeds chosen to produce natural 20s and 1s.
- Breaking changes before 1.0: a unit's `pipeline` becomes `pipelines`, and a
  hook installer receives the set of pipelines instead of one.
- Saving-throw actions (a target rolls against a DC), conditions, traits, and
  reactions are out of scope for v0; actions and tags leave room for them.
- Challenge Rating has no integer representation yet; monsters carry `xp` and
  `proficiency_bonus` instead.
