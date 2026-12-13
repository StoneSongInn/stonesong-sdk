# Go implementation: usage reference

Agent-facing reference for `go/`. Keep this file in sync with the public API.
Human-oriented documentation lives in the wiki (`wiki/`).

## Facts

| Item     | Value                                                        |
|----------|--------------------------------------------------------------|
| Module   | `github.com/ashahide/tabletopsdk/go` (root package `tabletopsdk`) |
| Go       | >= 1.22, standard library only, `GOTOOLCHAIN=local`          |
| Tests    | `make test-go` (`go test ./...`)                             |
| Lint     | `make lint-go` (`go vet`, `gofmt -l`); `make fmt` rewrites   |
| Releases | Tagged `go/vX.Y.Z` alongside `vX.Y.Z` (ADR-0003)             |

## Layout

```
go.mod
tabletopsdk.go       root package, Version
<layer>/             one package per layer: rng, dice, engine, units, rulesets
  <layer>_test.go    unit tests and conformance-vector runners
```

## Conventions

- Interfaces for abstractions; structs for values; struct embedding for
  specialization (Go has no inheritance). Favor composition.
- Exported `PascalCase` names; the concept names match Python and JavaScript.
- Return `error` values; do not panic on invalid input.
- Tests read vectors relative to the package directory, for example
  `../../spec/conformance/<layer>/`.

## Public API

```go
result, err := dice.Roll("2d6 + 3", nil, nil) // nil source: SystemRandom
expr, err := dice.Parse("1d20 + bonus")
result, err = expr.Evaluate(rng.NewXoshiro128StarStar(42), map[string]int64{"bonus": 5}) // Total 20
```

| Symbol | Description |
|--------|-------------|
| `tabletopsdk.Version` | Shared version string (`VERSION`) |
| `specerr.Error` | `Code`, `Position` (`specerr.NoPosition` if none); inspect with `errors.As` |
| `specerr.Code` and constants | Every spec error code (`specerr.InvalidRange`, ...) |
| `rng.RandomSource` | Interface: `NextUint32() uint32`, `IntBetween(lo, hi int64) (int64, error)` |
| `rng.NewXoshiro128StarStar(seed uint64)` | Deterministic source; `State() [4]uint32` |
| `rng.NewSystemRandom()` | `crypto/rand`-backed source |
| `rng.MaxSafeInteger` | 2^53 - 1 |
| `dice.Parse(text)` | `(*Expression, error)` |
| `(*Expression).Evaluate(src, vars)` | `(*RollResult, error)`; nil `src` uses `SystemRandom` |
| `(*Expression).Canonical()`, `Variables()`, `Text()`, `String()`, `Root()` | Canonical form, sorted variable names, input, tree |
| `dice.Roll(text, src, vars)` | Parse and evaluate |
| `dice.RollResult`, `DiceRoll`, `DieRoll`, `Selector`, `SelectorMode` | JSON tags give the schema form |
| `dice.Node` | Sealed interface; `*NumberNode`, `*DiceNode`, `*VariableNode`, `*UnaryNode`, `*BinaryNode`, `*CallNode` |

`internal/conformance` loads `spec/conformance/` vectors for tests.
