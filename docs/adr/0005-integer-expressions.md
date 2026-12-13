# ADR-0005: Integer-only expressions with division rounding down

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

ADR-0001 introduces a formula language so ruleset rules can be written as data
(for example, an ability modifier). Floating-point arithmetic would make results
depend on rounding details that differ between languages, and exact fractions
would add a rational-number type to every implementation. Tabletop games almost
always work in whole numbers and round down.

## Decision

- Expressions (dice notation and formulas) evaluate to **integers only**. There
  are no decimal literals.
- `/` is **integer division rounding toward negative infinity**: `7 / 2 = 3`,
  `-7 / 2 = -4`. Division by zero is an error.
- Every value must stay within `[-(2^53 - 1), 2^53 - 1]`, the range JavaScript
  represents exactly. Leaving it is an `overflow` error, never silent wraparound
  or precision loss.
- Rounding helpers beyond this (`min`, `max`, `abs`, `clamp`) are functions.
  Other rounding modes, if a ruleset needs them, will be added as functions.

## Consequences

- `(score - 10) / 2` computes an ability modifier with no explicit rounding.
- Results are exact and identical across languages.
- Rules that round up or to nearest need a function added in a later spec
  version.
- Go and JavaScript implementations need care for floor division and overflow
  detection; `spec/expressions.md` gives implementation notes.
