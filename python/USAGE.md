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

| Symbol                    | Description                       |
|---------------------------|-----------------------------------|
| `tabletopsdk.__version__` | Shared version string (`VERSION`) |
