# Random number generation

Status: v0 (draft). Conformance vectors: [`conformance/rng/`](conformance/rng/).

Every implementation provides the same deterministic generator, so that a given
seed produces identical rolls in Python, Go, and JavaScript. See
[ADR-0004](../docs/adr/0004-deterministic-rng.md) for the rationale.

## Interface: `RandomSource`

| Operation           | Result                                                         |
|---------------------|----------------------------------------------------------------|
| `next_uint32()`     | An integer in `[0, 2^32 - 1]`                                  |
| `int_between(lo, hi)` | An integer in `[lo, hi]` (inclusive), derived from `next_uint32()` as specified below |

Names follow each language's casing: `next_uint32` / `NextUint32` / `nextUint32`,
`int_between` / `IntBetween` / `intBetween`.

Two implementations are required:

| Name                 | Behavior                                                   |
|----------------------|------------------------------------------------------------|
| `Xoshiro128StarStar` | Deterministic; constructed from a seed; specified exactly here |
| `SystemRandom`       | Non-deterministic; `next_uint32()` reads from the platform's cryptographic source (`secrets`, `crypto/rand`, `crypto.getRandomValues`). `int_between` uses the same algorithm as below. |

## Deterministic generator: xoshiro128\*\* 1.1

All arithmetic is on unsigned 32-bit integers, modulo 2^32. `rotl(x, k)` is
`(x << k) | (x >> (32 - k))`.

State: four words `s[0..3]`.

```
next_uint32():
    result = rotl(s[1] * 5, 7) * 9
    t      = s[1] << 9
    s[2]  ^= s[0]
    s[3]  ^= s[1]
    s[1]  ^= s[2]
    s[0]  ^= s[3]
    s[2]  ^= t
    s[3]   = rotl(s[3], 11)
    return result
```

This is the published algorithm by David Blackman and Sebastiano Vigna
(<https://prng.di.unimi.it/xoshiro128starstar.c>, public domain).

### Seeding

A seed is an integer in `[0, 2^64 - 1]`. Implementations must accept at least
`[0, 2^53 - 1]` (the range JavaScript numbers represent exactly). Negative,
non-integer, or too-large seeds fail with `invalid_seed`.

The state is expanded from the seed with SplitMix64. All arithmetic in this
step is on unsigned 64-bit integers, modulo 2^64:

```
splitmix64_next():
    x = x + 0x9E3779B97F4A7C15
    z = x
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
    z = (z ^ (z >> 27)) * 0x94D049BB133111EB
    return z ^ (z >> 31)

seed(seed):
    x = seed
    a = splitmix64_next()
    b = splitmix64_next()
    s[0] = a & 0xFFFFFFFF      # low 32 bits of a
    s[1] = a >> 32             # high 32 bits of a
    s[2] = b & 0xFFFFFFFF
    s[3] = b >> 32
```

SplitMix64's output function is a bijection and its two inputs differ, so `a`
and `b` are never both zero and the state is never all zero.

JavaScript implementations may use `BigInt` for seeding only; `next_uint32`
needs only 32-bit operations (`Math.imul`, `>>> 0`).

## Range reduction: `int_between(lo, hi)`

Requirements: `lo` and `hi` are integers with `lo <= hi`, both within
`[-(2^53 - 1), 2^53 - 1]`, and `n = hi - lo + 1 <= 2^32`. Otherwise the call
fails with `invalid_range`.

The result is unbiased, produced by rejection sampling:

```
int_between(lo, hi):
    n     = hi - lo + 1                  # 1 <= n <= 2^32
    limit = 2^32 - (2^32 mod n)          # largest multiple of n not above 2^32
    loop:
        x = next_uint32()
        if x < limit:
            return lo + (x mod n)
```

Notes:

- Every call consumes at least one `next_uint32()` value, including when `n = 1`.
- `limit` can equal `2^32`, which does not fit in 32 bits. Compute it in a wider
  type (Python `int`, Go `uint64`, JavaScript `number`).
- Values are drawn strictly in the order shown. Changing the order breaks
  cross-language reproducibility.

## Conformance vectors

[`conformance/rng/xoshiro128starstar.json`](conformance/rng/xoshiro128starstar.json)
contains, for several seeds, the state after seeding and the first outputs of
`next_uint32()`.
[`conformance/rng/int-between.json`](conformance/rng/int-between.json) contains
sequences of `int_between` results, including ranges that force rejections,
and invalid ranges.
