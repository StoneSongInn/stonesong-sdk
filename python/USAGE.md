# Python implementation: usage reference

Agent-facing reference for `python/`. Keep this file in sync with the public API.
Human-oriented documentation lives in the wiki (`wiki/`).

## Facts

| Item            | Value                                                      |
|-----------------|------------------------------------------------------------|
| Package         | `stonesong-sdk` (source in `src/stonesong-sdk/`)               |
| Python          | >= 3.11, standard library only                             |
| Import          | `PYTHONPATH=python/src` (no installable build yet, ADR-0002) |
| Tests           | `make test-py` (`unittest`, files `tests/test_*.py`)       |
| Lint            | `make lint-py` (`compileall`)                              |
| Typing          | Type hints on all public APIs; package ships `py.typed`    |

## Layout

```
src/stonesong-sdk/
  __init__.py        package root, __version__
  <layer>/           one subpackage per layer: rng, dice, engine, units, rulesets
tests/
  test_<layer>_*.py  unit tests and conformance-vector runners
```

## Conventions

- Interfaces use `abc.ABC`; value types use `@dataclass(frozen=True, slots=True)`.
- `snake_case` names; the concept names match Go and JavaScript (see
  `docs/architecture.md`).
- Conformance tests locate vectors via the repository root:
  `pathlib.Path(__file__).resolve().parents[2] / "spec" / "conformance"`.

## Public API

```python
from stonesong_sdk.dice import Expression, roll
from stonesong_sdk.rng import Xoshiro128StarStar

roll("2d6 + 3").total                                   # SystemRandom by default
attack = Expression.parse("1d20 + bonus")               # parse once
attack.evaluate(Xoshiro128StarStar(42), {"bonus": 5})   # RollResult(total=20, ...)
```

| Symbol | Description |
|--------|-------------|
| `stonesong_sdk.__version__` | Shared version string (`VERSION`) |
| `errors.SpecError` | `ValueError` subclass; `.code` (`ErrorCode`), `.position` (`int` or `None`) |
| `errors.ErrorCode` | `StrEnum` of every spec error code |
| `rng.RandomSource` | ABC: abstract `next_uint32()`, concrete `int_between(lo, hi)` |
| `rng.Xoshiro128StarStar(seed)` | Deterministic source; `seed` in `[0, 2^64)`; `.state` tuple |
| `rng.SystemRandom()` | `secrets`-backed source |
| `dice.Expression.parse(text)` | Parse; raises `SpecError` |
| `Expression.evaluate(rng=None, variables=None)` | Returns `RollResult`; default rng is `SystemRandom` |
| `Expression.canonical()`, `.variables()`, `.text`, `.root` | Canonical form, sorted variable names, input, tree |
| `dice.roll(text, rng=None, variables=None)` | Parse and evaluate |
| `dice.RollResult`, `DiceRoll`, `DieRoll`, `Selector`, `SelectorMode` | Frozen dataclasses; `.to_dict()` gives the schema form |
| `dice.nodes.*Node` | Expression tree: `NumberNode`, `DiceNode`, `VariableNode`, `UnaryNode`, `BinaryNode`, `CallNode` |

| `Expression.dice_nodes()` | Dice terms in evaluation order |
| `Expression.scale_dice(factor)`, `.replace_dice(index, term)` | Dice transforms; return a new `Expression` in canonical form |
| `errors.SpecError.subject`, `.with_subject(s)` | Stat, check, or modifier involved in an engine error |

### Engine (`stonesong_sdk.engine`)

```python
from stonesong_sdk.engine import CheckRequest, Modifier, ModifierTarget, Operation, Pipeline, Stage, resolve_check

bless = Modifier("bless", ModifierTarget.tagged("attack"), Operation.ADD, "1d4", source="spell.bless")
request = CheckRequest("attack", "1d20 + 3", tags=["attack"], target_number=15, modifiers=[bless])
resolve_check(request, Xoshiro128StarStar(42))          # CheckResult(total=19, success=True, ...)

pipeline = Pipeline()                                   # defaults registered at order 0
pipeline.add_hook(Stage.EVALUATE, my_hook, order=1)     # hook(resolution) -> None

from stonesong_sdk.engine import DamagePart, DamageRequest, resolve_damage
resolve_damage(DamageRequest("scimitar", [DamagePart("slashing", "1d6 + 2")]), Xoshiro128StarStar(42))  # total 7
```

| Symbol | Description |
|--------|-------------|
| `Operation` | `StrEnum` in phase order: `SET, ADD, MULTIPLY, DIVIDE, MINIMUM, MAXIMUM`, then `TAG` (phase -1; `.numeric` is false) |
| `Modifier(id, target, operation, value, *, source, priority, group)` | Frozen, validated; `.from_dict()`, `.to_dict()`, `.matches(target)`; `.text` is the value as given; `.value` is its `Expression`, or `None` for `TAG`; `target` is a `ModifierTarget` |
| `ModifierTarget.named(n)`, `.tagged(t)`, `.parse(text)` | Frozen `(kind: TargetKind, value)`; `str()` gives `"name"` or `"#tag"` |
| `Target(name, tags)` | What modifiers match |
| `apply_modifiers(target, base, modifiers, variables)` | Dice-free application; returns `ModifierOutcome(value, applied, suppressed)` |
| `Stat(name, *, base=None, formula=None, tags=())` | Exactly one of base or formula |
| `StatBlock(stats)`, `.from_dict()`, `.resolve(modifiers)` | `resolve` returns `dict[str, ModifierOutcome]` in name order |
| `Resource(maximum, current=None, minimum=0)` | Mutable; `.change(n)`, `.set(n)` return `ResourceChange(before, after, requested, applied)` |
| `CheckRequest(name, roll, *, tags, target_number, comparator, modifiers, variables)` | Mutable for hooks; `.from_dict()` takes the spec form |
| `Comparator` | `AT_LEAST` (default), `GREATER_THAN`, `AT_MOST`, `LESS_THAN`, `EQUAL` |
| `CheckResult` | Frozen; `.to_dict()` gives the spec form |
| `Stage`, `Resolution`, `Hook`, `Pipeline`, `resolve_check(request, rng=None)` | Check resolution pipeline |
| `StagedPipeline` | Generic base: `.add_hook(stage, hook, order=0)`, `.hooks(stage)` |
| `DamagePart(type, roll, tags)`, `DamageRequest(name, parts, *, tags, modifiers, variables)` | `.from_dict()` takes the spec form; parts may be mappings |
| `DamagePipeline`, `DamageResolution`, `PartResolution`, `DamageHook`, `resolve_damage(request, rng=None)` | Damage pipeline (same `Stage`s); `DamageResult(name, parts, total, tags)` with `DamagePartResult` |

Typed parameters are annotated with the enum (`Operation`, `Comparator`,
`Stage`, `ModifierTarget`); their serialized strings are also accepted at
runtime, for data loaded from JSON.

`Resolution` fields: `request`, `rng`, `effective`, `suppressed`, `base_expression`,
`expression`, `roll`, `total`, `success`, `margin`, `tags`, `result`. Hooks must
roll only with `resolution.rng`.

`DamageResolution` fields: `request`, `rng`, `parts` (`PartResolution`: `part`,
`effective`, `suppressed`, `base_expression`, `expression`, `roll`, `amount`),
`tags` (starts as the request's), `total`, `result`. `modify` builds each
`expression`; a hook after it may replace it (for example with `scale_dice(2)`).

### Units (`stonesong_sdk.units`)

```python
from stonesong_sdk.units import Unit, UnitTemplate

template = UnitTemplate.from_dict({"stats": {...}, "resources": {...}, "checks": {...}})
scout = Unit.from_dict({"id": "scout", "stats": {"ability.dex": {"base": 16}}}, template)
scout.resolve()                                  # UnitResolution(stats, resources)
scout.change_resource("hit_points", -5)          # engine ResourceChange
scout.check("initiative", target_number=10, rng=Xoshiro128StarStar(42))
```

| Symbol | Description |
|--------|-------------|
| `UnitTemplate(stats, resources, checks, actions, damage, *, conditions=(), partial=False)`, `.from_dict(data, *, partial=False)`, `.to_dict()` | Immutable; `.stats`, `.resources`, `.checks`, `.actions`, `.conditions` are name-ordered mappings; `.damage` is a `DamageEntry` or `None`; `partial` skips the damage entry's resource check and condition includes (ruleset documents) |
| `ResourceDefinition(name, maximum, minimum="0", initial=None)` | Bounds and starting amount are dice-free formulas over stats |
| `CheckDefinition(name, roll, *, tags, comparator)`, `.from_dict(name, data)` | A named check |
| `ActionDefinition(name, check, against=None, damage=(), save=None, on_success=None, conditions=())`, `.from_dict(name, data)` | `check` is `None` for a save action; `on_success` is `OnSuccess.NONE` or `.HALF` for a save action, else `None`; `save` is `ActionSave(check, dc)` (dc a dice-free `Expression`); `ActionPart(type, roll, tags, when)`; `conditions` sorted names |
| `ConditionDefinition(name, modifiers=(), incoming=(), tags, includes, blocked_by)`, `.from_dict(name, data)` | Tag fields are frozensets |
| `DamageEntry(resource, buffers=())` | Where damage goes |
| `Unit(id, *, template, name, tags, stats, resources, actions, modifiers, conditions, pipelines)`, `Unit.from_dict(data, template=None, pipelines=None)` | Mutable; every operation resolves first; `.actions` merges the template's and the unit's |
| `Pipelines(check, damage, intake)` | A unit's pipelines; each defaults to a new pipeline |
| `ResourceEntry(name, *, current, maximum, minimum)` | A unit's own resource data |
| `Unit.resolve()`, `.variables()` | `UnitResolution(stats, resources)` with `ResourceState(current, minimum, maximum)`; stat values by name |
| `Unit.change_resource(name, n)`, `.set_resource(name, n)` | Return engine `ResourceChange` |
| `Unit.check(name, *, target_number, modifiers, variables, rng)` | Template check through `unit.pipelines.check`; call variables replace stats |
| `Unit.act(name, target, *, modifiers, variables, rng)` | `ActionResult(check, damage, intake, conditions)`; `check` is the target's save for a save action; damage and intake are `None` when none was dealt; `conditions` were added to the target |
| `Unit.take_damage(instances, tags=(), rng=None)` | `IntakeResult(instances, total, changes, tags, checks)`; instances are `DamageInstance(type, amount)` or dicts with exactly `type` and `amount`; `tags` describe the damage; `rng` defaults to `SystemRandom()` |
| `Unit.conditions`, `.add_condition(name)`, `.remove_condition(name)` | Added conditions in order; add returns `False` if present or blocked, raises `unknown_condition` |
| `Unit.active_conditions()`, `.effective_tags()`, `.effective_modifiers()`, `.incoming_modifiers()` | Name-ordered lists; effective modifiers are used for resolution, checks, damage, and damage taken |
| `IntakePipeline`, `IntakeStage` (`ADJUST`, `APPLY`), `IntakeResolution`, `IntakeHook` | Intake pipeline; resolution fields `unit`, `resolution`, `instances` (`InstanceResult`: `type`, `amount`, `adjusted`), `request_tags`, `rng`, `total`, `changes` (`ResourceSpend`), `tags` (added by hooks), `checks`, `result` |
| `Unit.add_modifier(m)`, `.remove_modifier(id)`, `.to_dict()` | `to_dict` does not resolve |

### Rulesets (`stonesong_sdk.rulesets`)

```python
from stonesong_sdk.rulesets import load

ruleset = load()                        # STONESONG_SDK_RULESET, ./stonesong-sdk.json, or core
ruleset = load({"ruleset": "core", "overlays": []})
unit = ruleset.create_unit({"id": "box"})
```

| Symbol | Description |
|--------|-------------|
| `RulesetDefinition(document, install=None)` | Validated document plus optional hook installer `install(pipelines)`; `.units` |
| `Registry()`, `.register(document, install=None)`, `.get(id)`, `.ids()`, `.compose(base, overlays)`, `.load(config)` | Mutable registry |
| `Ruleset` | `.components`, `.template`, `.units`, `.pipelines()` (new each call), `.create_unit(data)`, `.unit(name, id)` |
| `Config(ruleset, overlays=())`, `.from_dict()`, `.to_dict()` | Frozen |
| `resolve_config(explicit=None, environment=None, file=None)` | Pure precedence function |
| `load_config(explicit=None, *, environ=None, directory=None)` | Reads `STONESONG_SDK_RULESET` and `stonesong-sdk.json` when needed |
| `default_registry()`, `load(config=None)` | Bundled rulesets (copied by `make bundle` into `rulesets/data/`) |
| `rulesets.srd52` | `install(pipelines)` (registered for `srd52`), hooks `advantage`, `natural_results`, `automatic_failure`, `automatic_critical`, `critical_damage`, `damage_defenses`, `undead_fortitude`; `HOOK_ORDER` (100), `AUTOMATIC_FAILURE_ORDER` (110), `AUTOMATIC_CRITICAL_ORDER` (120) |

Modules prefixed `_` (`dice._lexer`, `dice._parser`, `engine._common`,
`rulesets._bundled`) are private.
