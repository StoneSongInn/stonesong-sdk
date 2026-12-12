# Specification

The language-neutral contracts that every implementation must satisfy. This
directory is the source of truth: when the spec and an implementation disagree,
the implementation is wrong.

Planned contents:

| Path           | Contents                                                       |
|----------------|----------------------------------------------------------------|
| `grammar/`     | Grammar for dice notation and rule formulas (EBNF)             |
| `schemas/`     | JSON Schemas for serialized types (roll results, units, ...)   |
| `conformance/` | Shared test vectors (input and expected output) run by the test suite of every language |

The RNG algorithm is also specified here so that a seeded roll produces the
same result in Python, Go, and JavaScript.
