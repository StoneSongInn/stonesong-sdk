---
name: implement-contract
description: Workflow for adding or changing shared behavior across spec/ and the Python, Go, and JavaScript implementations. Use for any feature in rng, dice, engine, units, or rulesets.
---

# Implement a cross-language contract

Shared behavior is defined once in `spec/` and implemented three times. Follow
this order so the implementations cannot drift.

1. **Specify.** Update or add, as needed:
   - grammar in `spec/grammar/`
   - JSON Schema in `spec/schemas/` for any serialized type
   - conformance vectors in `spec/conformance/<layer>/`: inputs and exact
     expected outputs, including edge cases and errors. Seeded RNG vectors pin
     exact rolls.
   Vectors are generated, never hand-edited: extend the reference
   implementation for the layer (`tools/spec_reference.py`,
   `tools/engine_reference.py`, `tools/units_reference.py`) and the case lists
   in `tools/gen_vectors.py`, writing deterministic expectations by hand there,
   then run `make vectors`. `make check` fails if vectors are stale.
   If the change is project-wide, record an ADR (`new-adr` skill).
2. **Implement in each language**, in the matching package
   (`python/src/stonesong_sdk/<layer>/`, `go/<layer>/`, `js/src/<layer>/`):
   - Same concept names, adjusted only for casing (`roll_total`, `RollTotal`,
     `rollTotal`). Record new names in each module's `USAGE.md`.
   - Standard library only. Core JS uses language built-ins only (no
     `document`, `window`, or `node:` imports).
   - Docstrings, Go doc comments, or JSDoc on every public symbol.
3. **Test.** Each language's tests load and run every vector in the relevant
   `spec/conformance/` folder, plus language-specific unit tests.
4. **Verify.** `make all`. Then run the `preflight` skill.

Prefer data in `rulesets/` over code for game rules. After changing anything in
`rulesets/`, run `make bundle` to copy it into each package (`make check` fails
if the copies are stale); hooks for a bundled ruleset are code in each language
and need vectors in `spec/conformance/rulesets/`. Lower layers must not
depend on higher layers or on any specific ruleset.
