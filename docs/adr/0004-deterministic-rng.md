# ADR-0004: xoshiro128** with SplitMix64 seeding as the deterministic generator

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

ADR-0001 requires seeded rolls to be identical in Python, Go, and JavaScript.
The built-in generators differ (Mersenne Twister, Go's PCG/ChaCha8, and an
unseedable `Math.random`), so the project must specify its own. JavaScript
numbers are 64-bit floats, so 64-bit integer arithmetic needs `BigInt`, which is
slow and awkward in hot paths.

## Decision

- The deterministic generator is **xoshiro128\*\* 1.1** (32-bit output, 128-bit
  state), specified exactly in `spec/rng.md`. Its operations are all 32-bit,
  which JavaScript performs natively with `Math.imul` and `>>> 0`.
- The state is expanded from a seed (an integer up to 2^64 - 1, of which at
  least 0 to 2^53 - 1 must be accepted) with **SplitMix64**, as the generator's
  authors recommend. JavaScript may use `BigInt` here, since seeding is rare.
- Integers in a range are produced by **rejection sampling** on the modulus,
  which is unbiased and needs no 64-bit multiplication. Every call consumes at
  least one output, and values are drawn in a fixed order.
- A non-deterministic `SystemRandom` uses each platform's cryptographic source
  through the same interface and range reduction.

## Consequences

- Seeded results are identical across languages and are pinned by conformance
  vectors, which were cross-checked against the published C implementations.
- xoshiro128\*\* is fast and statistically strong but not cryptographically
  secure. Tools needing unpredictability (for example, rolls players must not be
  able to predict) use `SystemRandom`.
- Changing the algorithm, seeding, or range reduction changes every seeded
  result, so it is a breaking change to the spec.
