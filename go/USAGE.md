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

| Symbol                | Description                       |
|-----------------------|-----------------------------------|
| `tabletopsdk.Version` | Shared version string (`VERSION`) |
