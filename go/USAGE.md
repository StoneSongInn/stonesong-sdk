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
rulesets/srd52/      hooks of the bundled srd52 ruleset (imported by rulesets, never the reverse)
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
| `(*Expression).ScaleDice(factor)`, `ReplaceDice(index, term)` | Dice transforms: new `*Expression` whose text is canonical; re-parsed so limits apply; bad factor/index/term is `invalid_range` (no position) |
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

dmg, _ := engine.NewDamageRequest("scimitar", []engine.DamagePart{{Type: "slashing", Roll: "1d6 + 2"}}, engine.DamageOptions{})
damage, err := engine.ResolveDamage(dmg, rng.NewXoshiro128StarStar(42)) // Total 7
```

| Symbol | Description |
|--------|-------------|
| `Operation` consts | `Set, Add, Multiply, Divide, Minimum, Maximum` (phase order), `Tag`; `Valid()`, `Numeric()` (false for `Tag`) |
| `NewModifier(id, target, op, value, ModifierOptions)`, `ModifierFromMap` | Validated; `Group ""` = none; `(*Modifier).Matches(Target)`. `Text` is the value as given; `Value` is the parsed expression, nil for `Tag` (value is a name, never parsed) |
| `Named(n)`, `Tagged(t)`, `ParseTarget(text)` | `ModifierTarget{Kind TargetKind, Value}`; `String()` and text marshaling give `"name"` or `"#tag"` |
| `Target{Name, Tags}` | What modifiers match |
| `ApplyModifiers(target, base, mods, vars)` | Dice-free; `*ModifierOutcome{Value, Applied, Suppressed}`; `Tag` modifiers ignored (also by `StatBlock.Resolve`) |
| `NewBaseStat`, `NewFormulaStat`, `NewStatBlock`, `StatBlockFromMap` | `(*StatBlock).Resolve(mods)` returns `map[string]*ModifierOutcome`; `Names()`, `Stat(name)` |
| `NewResource(min, max, current)`, `ResourceFromMap` | `Change(n)`, `Set(n)` return `ResourceChange`; failed operations change nothing |
| `NewCheckRequest(name, roll, CheckOptions)`, `CheckRequestFromMap` | Exported mutable fields for hooks |
| `Comparator` consts | `AtLeast` (default), `GreaterThan`, `AtMost`, `LessThan`, `Equal`; `Compare` |
| `CheckResult` | JSON tags give the spec form; nullable fields are pointers; `Tags` includes effective `Tag` modifier values |
| `Stage` consts, `Stages`, `Resolution`, `Hook`, `NewPipeline`, `ResolveCheck` | `(*Pipeline).AddHook`, `Hooks(stage)`, `Resolve`; a hook error stops resolution |
| `DamagePart{Type, Roll, Tags}`, `NewDamageRequest(name, parts, DamageOptions{Tags, Modifiers, Variables})`, `DamageRequestFromMap` | Validated; `DamageRequest` fields exported for hooks; `IsDamageType(s)` = name without dots |
| `DamagePipeline`, `NewDamagePipeline`, `DamageHook`, `DamageResolution{Request, Source, Parts, Tags, Total, Result}`, `PartResolution`, `ResolveDamage` | Same stages and hook rules as checks; parts match target `damage.<type>` with request and part tags; combined expression built in `Modify` (hooks may rewrite `PartResolution.Expression`) |
| `DamageResult{Name, Parts, Total, Tags}`, `DamagePartResult` | JSON tags give the spec form |
| `StagedPipeline[S, R]`, `NewStagedPipeline(stages)` | Generic ordered hooks per stage (`AddHook`, `Hooks`, `Run`); backs the check, damage, and intake pipelines |

`...FromMap` functions take maps from `encoding/json` decoded with
`UseNumber()`; integers may be `json.Number`, `int`, `int64`, or whole `float64`.

Also exported for higher layers: `IsName(s)`, `SafeInt(v)`,
`EvaluateDiceFree(expr, vars, subject)`, `Comparator.Valid()`,
`(*Stat).ToMap()`, `(*Modifier).ToMap()` (normalized serialized forms).

### Units (`github.com/ashahide/tabletopsdk/go/units`)

```go
template, _ := units.UnitTemplateFromMap(templateData)
scout, _ := units.UnitFromMap(map[string]any{"id": "scout"}, template, nil) // nil = units.NewPipelines()
change, err := scout.ChangeResource("hit_points", -5)
result, err := scout.Check("initiative", units.CheckCallOptions{TargetNumber: &dc, Source: src})
hit, err := scout.Act("strike", goblin, units.ActCallOptions{Source: src}) // *ActionResult{Check, Damage, Intake}
intake, err := goblin.TakeDamage([]units.DamageInstance{{Type: "fire", Amount: 3}})
```

| Symbol | Description |
|--------|-------------|
| `NewUnitTemplate(stats, resources, checks)`, `NewUnitTemplateWith(..., TemplateOptions{Actions, Damage, Partial})`, `UnitTemplateFromMap`, `PartialUnitTemplateFromMap`, `ToMap()` | Immutable; `Stats()`, `Resources()`, `Checks()`, `Actions()` name-sorted; lookups `Stat`, `Resource`, `Check`, `Action`; `Damage()` (copy or nil). Partial: damage entry may name undefined resources (ruleset documents) |
| `NewResourceDefinition(name, maximum, minimum)`, `(*ResourceDefinition).WithInitial(text)`, `Initial()` | Pass `"0"` for the default minimum; initial (template only) is the starting amount while current was never set, clamped |
| `ActionDefinitionFromMap(name, m)`, `ActionDefinition` (`Name`, `Check`, `Against`, `Damage`, `ToMap`), `ActionPart{Type, Roll, Tags, When}` | Actions; `When ""` = always |
| `DamageEntry{Resource, Buffers}` | Where damage goes; validated by the template (subject `damage`) |
| `NewCheckDefinition(name, roll, CheckDefinitionOptions{Tags, Comparator})` | Empty comparator = `at_least` |
| `NewUnit(id, UnitOptions{..., Actions, Pipelines})`, `UnitFromMap(m, template, pipelines)` | Mutable; every operation resolves first. Breaking: `Pipeline` became `Pipelines` |
| `NewResourceEntry(name, ResourceEntryOptions{Current, Maximum, Minimum})` | Pointers; nil = absent |
| `(*Unit).Resolve()`, `Variables()` | `*UnitResolution{Stats, Resources}` (JSON tags); `ResourceState{Current, Minimum, Maximum}` |
| `ChangeResource`, `SetResource` | Return `engine.ResourceChange` |
| `Check(name, CheckCallOptions{TargetNumber, Modifiers, Variables, Source})` | Through `Pipelines().Check`; call variables replace stats |
| `Act(name, target, ActCallOptions{Modifiers, Variables, Source})` | `*ActionResult` (JSON: `check`, `damage`, `intake`; nil = null); check tags add `vs.<tag>` per target tag; `unknown_action` |
| `TakeDamage([]DamageInstance)`, `DamageInstancesFromAny(v)` | `*IntakeResult{Instances, Total, Changes []ResourceSpend, Tags}`; no damage entry is `invalid_definition` (subject unit id), checked first; bad instance is `invalid_amount` |
| `Actions()` (merged, name order), `Action(name)`, `Pipelines()` | Unit's own actions replace the template's by name |
| `Pipelines{Check, Damage, Intake}`, `NewPipelines()` | A unit's three pipelines, default hooks only |
| `IntakePipeline`, `NewIntakePipeline`, `IntakeStage` (`Adjust`, `Apply`), `IntakeStages`, `IntakeHook`, `IntakeResolution{Unit, Resolution, Instances, Total, Changes, Tags}` | Adjust hooks set `Instances[i].Adjusted`; engine hook rules |
| `AddModifier`, `RemoveModifier`, `ToMap()`, `Modifiers()` (copy) | `ToMap` does not resolve; includes the unit's own `actions` |

### Rulesets (`github.com/ashahide/tabletopsdk/go/rulesets`)

```go
ruleset, err := rulesets.Load(nil) // TABLETOPSDK_RULESET, ./tabletopsdk.json, or core
unit, err := ruleset.CreateUnit(map[string]any{"id": "box"})
rat, err := ruleset.Unit("rat", "rat_1") // ready-made unit with a new id
```

| Symbol | Description |
|--------|-------------|
| `NewRulesetDefinition(document, install)`, `Installer func(*units.Pipelines)` | Validated document (with `actions`, `damage`, `units`) plus optional hooks; `Units()` (copy) |
| `NewRegistry()`, `Register`, `RegisterDefinition`, `Get`, `IDs`, `Compose(base, overlays...)`, `Load(Config)` | Mutable registry |
| `(*Ruleset).Components()`, `Template()`, `Units()` (copy), `Pipelines()` (new each call), `CreateUnit(data)`, `Unit(name, id)` | A composition; `Unit` fails with `unknown_unit` (subject name) |
| `Config{Ruleset, Overlays}`, `NewConfig`, `ConfigFromMap` | `ResolveConfig(explicit, environment, file)` is the pure precedence function |
| `LoadConfig(explicit)`, `LoadConfigFrom(explicit, getenv, dir)` | Read the environment and file when needed |
| `DefaultRegistry()`, `Load(explicit)` | Bundled rulesets embedded from `rulesets/data/` (generated by `make bundle`) |

### srd52 hooks (`github.com/ashahide/tabletopsdk/go/rulesets/srd52`)

```go
ruleset, _ := rulesets.DefaultRegistry().Compose("srd52") // hooks already installed
srd52.Install(pipelines)                                  // or add them to any *units.Pipelines
```

| Symbol | Description |
|--------|-------------|
| `HookOrder` | 100: every hook runs after its stage's default |
| `Advantage` | Check `modify`: both tags cancel; else first plain `1d20` of the base expression becomes `2d20kh1`/`2d20kl1` |
| `NaturalResults` | Check `evaluate`, request tag `attack_roll` only: natural 20 adds `critical_hit` (success if target number), 1 adds `automatic_miss` (failure); margin unchanged |
| `CriticalDamage` | Damage `modify`: tag `critical_hit` scales every part's expression by `ScaleDice(2)` |
| `DamageDefenses` | Intake `adjust`: unit tags `immunity.<t>` (0), then `resistance.<t>`/`resistance.all` (halve, floor), then `vulnerability.<t>`/`vulnerability.all` (double) |
| `Install(*units.Pipelines)` | Adds the four hooks; registered for `srd52` in `DefaultRegistry` |

`internal/conformance` loads `spec/conformance/` vectors for tests (`Load`,
`LoadNumbers`, `LoadFileNumbers`, `RunCase`).
