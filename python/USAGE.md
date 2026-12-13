# Python implementation: usage reference

Agent-facing reference for `python/`. Keep this file in sync with the public API.
Human-oriented documentation lives in the wiki (`wiki/`).

## Facts

| Item            | Value                                                      |
|-----------------|------------------------------------------------------------|
| Package         | `tabletopsdk` (source in `src/tabletopsdk/`)               |
| Python          | >= 3.11, standard library only                             |
| Import          | `PYTHONPATH=python/src` (no installable build yet, ADR-0002) |
| Tests           | `make test-py` (`unittest`, files `tests/test_*.py`)       |
| Lint            | `make lint-py` (`compileall`)                              |
| Typing          | Type hints on all public APIs; package ships `py.typed`    |

## Layout

```
src/tabletopsdk/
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
from tabletopsdk.dice import Expression, roll
from tabletopsdk.rng import Xoshiro128StarStar

roll("2d6 + 3").total                                   # SystemRandom by default
attack = Expression.parse("1d20 + bonus")               # parse once
attack.evaluate(Xoshiro128StarStar(42), {"bonus": 5})   # RollResult(total=20, ...)
```

| Symbol | Description |
|--------|-------------|
| `tabletopsdk.__version__` | Shared version string (`VERSION`) |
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
| `errors.SpecError.subject`, `.with_subject(s)` | Stat, check, or modifier involved in an engine error |

### Engine (`tabletopsdk.engine`)

```python
from tabletopsdk.engine import CheckRequest, Modifier, ModifierTarget, Operation, Pipeline, Stage, resolve_check

bless = Modifier("bless", ModifierTarget.tagged("attack"), Operation.ADD, "1d4", source="spell.bless")
request = CheckRequest("attack", "1d20 + 3", tags=["attack"], target_number=15, modifiers=[bless])
resolve_check(request, Xoshiro128StarStar(42))          # CheckResult(total=19, success=True, ...)

pipeline = Pipeline()                                   # defaults registered at order 0
pipeline.add_hook(Stage.EVALUATE, my_hook, order=1)     # hook(resolution) -> None
```

| Symbol | Description |
|--------|-------------|
| `Operation` | `StrEnum` in phase order: `SET, ADD, MULTIPLY, DIVIDE, MINIMUM, MAXIMUM` |
| `Modifier(id, target, operation, value, *, source, priority, group)` | Frozen, validated; `.from_dict()`, `.to_dict()`, `.matches(target)`; `value` is an `Expression`; `target` is a `ModifierTarget` |
| `ModifierTarget.named(n)`, `.tagged(t)`, `.parse(text)` | Frozen `(kind: TargetKind, value)`; `str()` gives `"name"` or `"#tag"` |
| `Target(name, tags)` | What modifiers match |
| `apply_modifiers(target, base, modifiers, variables)` | Dice-free application; returns `ModifierOutcome(value, applied, suppressed)` |
| `Stat(name, *, base=None, formula=None, tags=())` | Exactly one of base or formula |
| `StatBlock(stats)`, `.from_dict()`, `.resolve(modifiers)` | `resolve` returns `dict[str, ModifierOutcome]` in name order |
| `Resource(maximum, current=None, minimum=0)` | Mutable; `.change(n)`, `.set(n)` return `ResourceChange(before, after, requested, applied)` |
| `CheckRequest(name, roll, *, tags, target_number, comparator, modifiers, variables)` | Mutable for hooks; `.from_dict()` takes the spec form |
| `Comparator` | `AT_LEAST` (default), `GREATER_THAN`, `AT_MOST`, `LESS_THAN`, `EQUAL` |
| `CheckResult` | Frozen; `.to_dict()` gives the spec form |
| `Stage`, `Resolution`, `Hook`, `Pipeline`, `resolve_check(request, rng=None)` | Resolution pipeline |

Typed parameters are annotated with the enum (`Operation`, `Comparator`,
`Stage`, `ModifierTarget`); their serialized strings are also accepted at
runtime, for data loaded from JSON.

`Resolution` fields: `request`, `rng`, `effective`, `suppressed`, `base_expression`,
`expression`, `roll`, `total`, `success`, `margin`, `tags`, `result`. Hooks must
roll only with `resolution.rng`.

Modules prefixed `_` (`dice._lexer`, `dice._parser`, `engine._common`) are private.
