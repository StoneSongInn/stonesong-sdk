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

Modules prefixed `_` (`dice._lexer`, `dice._parser`) are private.
