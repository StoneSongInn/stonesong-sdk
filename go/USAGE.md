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

| `(*Expression).DiceNodes()`, `Node.Children()` | Dice terms in evaluation order; tree walking |
| `specerr.Error.Subject`, `specerr.WithSubject(err, s)` | Stat, check, or modifier involved in an engine error (`""` = none) |

### Engine (`github.com/ashahide/tabletopsdk/go/engine`)

```go
bless, _ := engine.NewModifier("bless", engine.Tagged("attack"), engine.Add, "1d4", engine.ModifierOptions{Source: "spell.bless"})
target := int64(15)
req, _ := engine.NewCheckRequest("attack", "1d20 + 3", engine.CheckOptions{
	Tags: []string{"attack"}, TargetNumber: &target, Modifiers: []*engine.Modifier{bless},
})
result, err := engine.ResolveCheck(req, rng.NewXoshiro128StarStar(42)) // Total 19, *Success true

p := engine.NewPipeline()                       // defaults registered at order 0
p.AddHook(engine.Evaluate, myHook, 1)           // func(*engine.Resolution) error
```

| Symbol | Description |
|--------|-------------|
| `Operation` consts | `Set, Add, Multiply, Divide, Minimum, Maximum` (phase order) |
| `NewModifier(id, target, op, value, ModifierOptions)`, `ModifierFromMap` | Validated; `Group ""` = none; `(*Modifier).Matches(Target)` |
| `Named(n)`, `Tagged(t)`, `ParseTarget(text)` | `ModifierTarget{Kind TargetKind, Value}`; `String()` and text marshaling give `"name"` or `"#tag"` |
| `Target{Name, Tags}` | What modifiers match |
| `ApplyModifiers(target, base, mods, vars)` | Dice-free; `*ModifierOutcome{Value, Applied, Suppressed}` |
| `NewBaseStat`, `NewFormulaStat`, `NewStatBlock`, `StatBlockFromMap` | `(*StatBlock).Resolve(mods)` returns `map[string]*ModifierOutcome`; `Names()`, `Stat(name)` |
| `NewResource(min, max, current)`, `ResourceFromMap` | `Change(n)`, `Set(n)` return `ResourceChange`; failed operations change nothing |
| `NewCheckRequest(name, roll, CheckOptions)`, `CheckRequestFromMap` | Exported mutable fields for hooks |
| `Comparator` consts | `AtLeast` (default), `GreaterThan`, `AtMost`, `LessThan`, `Equal`; `Compare` |
| `CheckResult` | JSON tags give the spec form; nullable fields are pointers |
| `Stage` consts, `Stages`, `Resolution`, `Hook`, `NewPipeline`, `ResolveCheck` | `(*Pipeline).AddHook`, `Hooks(stage)`, `Resolve`; a hook error stops resolution |

`...FromMap` functions take maps from `encoding/json` decoded with
`UseNumber()`; integers may be `json.Number`, `int`, `int64`, or whole `float64`.

Also exported for higher layers: `IsName(s)`, `SafeInt(v)`,
`EvaluateDiceFree(expr, vars, subject)`, `Comparator.Valid()`,
`(*Stat).ToMap()`, `(*Modifier).ToMap()` (normalized serialized forms).

### Units (`github.com/ashahide/tabletopsdk/go/units`)

```go
template, _ := units.UnitTemplateFromMap(templateData)
scout, _ := units.UnitFromMap(map[string]any{"id": "scout"}, template, nil) // nil pipeline = engine default
change, err := scout.ChangeResource("hit_points", -5)
result, err := scout.Check("initiative", units.CheckCallOptions{TargetNumber: &dc, Source: src})
```

| Symbol | Description |
|--------|-------------|
| `NewUnitTemplate(stats, resources, checks)`, `UnitTemplateFromMap`, `ToMap()` | Immutable; `Stats()`, `Resources()`, `Checks()` name-sorted; lookups `Stat`, `Resource`, `Check` |
| `NewResourceDefinition(name, maximum, minimum)` | Pass `"0"` for the default minimum |
| `NewCheckDefinition(name, roll, CheckDefinitionOptions{Tags, Comparator})` | Empty comparator = `at_least` |
| `NewUnit(id, UnitOptions{...})`, `UnitFromMap(m, template, pipeline)` | Mutable; every operation resolves first |
| `NewResourceEntry(name, ResourceEntryOptions{Current, Maximum, Minimum})` | Pointers; nil = absent |
| `(*Unit).Resolve()`, `Variables()` | `*UnitResolution{Stats, Resources}` (JSON tags); `ResourceState{Current, Minimum, Maximum}` |
| `ChangeResource`, `SetResource` | Return `engine.ResourceChange` |
| `Check(name, CheckCallOptions{TargetNumber, Modifiers, Variables, Source})` | Through `Pipeline()`; call variables replace stats |
| `AddModifier`, `RemoveModifier`, `ToMap()`, `Modifiers()` (copy) | `ToMap` does not resolve |

### Rulesets (`github.com/ashahide/tabletopsdk/go/rulesets`)

```go
ruleset, err := rulesets.Load(nil) // TABLETOPSDK_RULESET, ./tabletopsdk.json, or core
unit, err := ruleset.CreateUnit(map[string]any{"id": "box"})
```

| Symbol | Description |
|--------|-------------|
| `NewRulesetDefinition(document, install)`, `Installer func(*engine.Pipeline)` | Validated document plus optional hooks |
| `NewRegistry()`, `Register`, `RegisterDefinition`, `Get`, `IDs`, `Compose(base, overlays...)`, `Load(Config)` | Mutable registry |
| `(*Ruleset).Components()`, `Template()`, `Pipeline()` (new each call), `CreateUnit(data)` | A composition |
| `Config{Ruleset, Overlays}`, `NewConfig`, `ConfigFromMap` | `ResolveConfig(explicit, environment, file)` is the pure precedence function |
| `LoadConfig(explicit)`, `LoadConfigFrom(explicit, getenv, dir)` | Read the environment and file when needed |
| `DefaultRegistry()`, `Load(explicit)` | Bundled rulesets embedded from `rulesets/data/` (generated by `make bundle`) |

`internal/conformance` loads `spec/conformance/` vectors for tests (`Load`,
`LoadNumbers`, `LoadFileNumbers`, `RunCase`).
