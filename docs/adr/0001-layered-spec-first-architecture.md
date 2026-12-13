# ADR-0001: Layered, spec-first architecture with rules as data

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

stonesong-sdk provides the same functionality in Python, Go, and JavaScript, and
must support several tabletop RPG rulesets, starting with fifth edition (SRD 5.2.1). Three
independent implementations will drift apart unless something keeps them
aligned, and game rules spread through the code would make adding rulesets
expensive.

## Decision

1. **Layers.** The libraries are built bottom-up (rng, dice, engine, units,
   rulesets, overlays). The lower layers contain nothing game-specific. Rules
   are added through hooks in a resolution pipeline.
2. **Spec first.** `spec/` defines shared behavior once, as a grammar, JSON
   Schemas, and conformance test vectors. Every implementation must pass every
   vector. A contract change updates the spec and all three languages together.
3. **Deterministic RNG.** A seedable generator and its range reduction are
   specified exactly, so seeded results are identical across languages and can
   be tested with shared vectors.
4. **Rules as data.** Rulesets are JSON in `rulesets/`, shared by all
   languages. Derived values such as ability modifiers use a small formula
   language (an extension of the dice notation grammar) that is part of the
   spec. Code is written only for behavior that data cannot express.

## Consequences

- Behavior has one definition, and conformance vectors catch drift in CI.
- Adding a ruleset is mostly a data change.
- Every language must implement the formula language and the RNG algorithm.
  This costs more up front but is small and fully covered by vectors.
- Contract changes touch more files, which is the intended trade-off.
