#!/usr/bin/env python3
"""Generate the conformance vectors in spec/conformance/.

Usage:
    python3 tools/gen_vectors.py           # write the vector files
    python3 tools/gen_vectors.py --check   # fail if any file is out of date

Inputs are listed below. Parse expectations (canonical forms and error
positions) are written by hand and checked against the reference
implementation, so they are derived twice. Seeded outputs come from
tools/spec_reference.py, whose generator has been checked against the
published C implementation of xoshiro128** and SplitMix64.

Uses only the Python standard library (see ADR-0002).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import spec_reference as ref  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "spec" / "conformance"
MAX_SAFE = 2**53 - 1

# ---------------------------------------------------------------------------
# rng/xoshiro128starstar.json
# ---------------------------------------------------------------------------

RNG_SEEDS = [
    ("zero", 0),
    ("one", 1),
    ("small", 42),
    ("medium", 12345),
    ("32-bit", 0xDEADBEEF),
    ("above 32 bits", 2**32),
    ("largest safe integer", MAX_SAFE),
]


def xoshiro_vectors() -> dict[str, Any]:
    cases = []
    for name, seed in RNG_SEEDS:
        rng = ref.Xoshiro128StarStar(seed)
        state = list(rng.s)
        cases.append({
            "name": name,
            "seed": seed,
            "state": state,
            "outputs": [rng.next_uint32() for _ in range(16)],
        })
    return {
        "description": "xoshiro128** seeded with SplitMix64: state after seeding and the first 16 next_uint32() outputs. See spec/rng.md.",
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# rng/int-between.json
# ---------------------------------------------------------------------------

INT_BETWEEN = [
    # name, seed, lo, hi, count
    ("d6", 42, 1, 6, 20),
    ("d20", 1, 1, 20, 20),
    ("d100", 7, 1, 100, 20),
    ("single value still consumes draws", 3, 5, 5, 5),
    ("negative range", 11, -10, 10, 20),
    ("full 32-bit range", 5, 0, 2**32 - 1, 8),
    ("near half of 2^32 forces rejections", 2, 0, 2**31, 16),
    ("top of the safe range", 9, MAX_SAFE - 5, MAX_SAFE, 10),
    ("bottom of the safe range", 9, -MAX_SAFE, -MAX_SAFE + 5, 10),
]

INT_BETWEEN_ERRORS = [
    ("lo greater than hi", 0, 6, 1),
    ("range wider than 2^32", 0, 0, 2**32),
    ("hi above the safe range", 0, 0, MAX_SAFE + 1),
    ("lo below the safe range", 0, -MAX_SAFE - 1, 0),
]


def int_between_vectors() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for name, seed, lo, hi, count in INT_BETWEEN:
        rng = ref.Xoshiro128StarStar(seed)
        values = [rng.int_between(lo, hi) for _ in range(count)]
        cases.append({"name": name, "seed": seed, "lo": lo, "hi": hi, "values": values, "draws": rng.draws})
    rejecting = next(c for c in cases if c["name"].startswith("near half"))
    assert rejecting["draws"] > len(rejecting["values"]), "rejection case must reject at least once"
    for name, seed, lo, hi in INT_BETWEEN_ERRORS:
        try:
            ref.Xoshiro128StarStar(seed).int_between(lo, hi)
        except ref.SpecError as error:
            assert error.code == "invalid_range"
            cases.append({"name": name, "seed": seed, "lo": lo, "hi": hi, "error": {"code": error.code}})
        else:
            raise AssertionError(f"expected invalid_range for {name}")
    return {
        "description": (
            "int_between(lo, hi) called len(values) times on a fresh generator from seed. "
            "draws is the total number of next_uint32() calls consumed. "
            "Error cases fail with the given code. See spec/rng.md."
        ),
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# dice/parse.json (expectations written by hand)
# ---------------------------------------------------------------------------

PARSE_OK = [
    ("1", "1"),
    ("007", "7"),
    ("9007199254740991", "9007199254740991"),
    ("d20", "1d20"),
    ("2d6", "2d6"),
    ("D6", "1d6"),
    ("d%", "1d100"),
    ("3d%", "3d100"),
    ("4d6kh3", "4d6kh3"),
    ("4d6k3", "4d6kh3"),
    ("2d20kh", "2d20kh1"),
    ("2d20k", "2d20kh1"),
    ("2D20KL1", "2d20kl1"),
    ("4d6dl1", "4d6dl1"),
    ("4d6dh", "4d6dh1"),
    ("4d6kh4", "4d6kh4"),
    ("4d6dl3", "4d6dl3"),
    ("1000d1000000", "1000d1000000"),
    ("1+2", "(1 + 2)"),
    ("1+2*3", "(1 + (2 * 3))"),
    ("(1+2)*3", "((1 + 2) * 3)"),
    ("1-2-3", "((1 - 2) - 3)"),
    ("8/4/2", "((8 / 4) / 2)"),
    ("((1))", "1"),
    ("-3", "(-3)"),
    ("+3", "(+3)"),
    ("--3", "(-(-3))"),
    ("2*-3", "(2 * (-3))"),
    ("-2d6 + 3*4", "((-2d6) + (3 * 4))"),
    ("1d20 + 5", "(1d20 + 5)"),
    ("  2d6\t+\n1 ", "(2d6 + 1)"),
    ("score", "score"),
    ("(score - 10) / 2", "((score - 10) / 2)"),
    ("ability.str", "ability.str"),
    ("d6_bonus", "d6_bonus"),
    ("dex + d6", "(dex + 1d6)"),
    ("max(1, level / 2)", "max(1, (level / 2))"),
    ("min(3)", "min(3)"),
    ("max(1d6, 1d8, 2)", "max(1d6, 1d8, 2)"),
    ("clamp(x, 0, 10)", "clamp(x, 0, 10)"),
    ("abs(-5)", "abs((-5))"),
]

PARSE_ERRORS = [
    # expression, code, position
    ("", "empty_expression", 0),
    ("   ", "empty_expression", 0),
    ("1" * 1001, "expression_too_long", 1000),
    ("1+" * 500, "unexpected_end", 1000),
    ("2d6 # note", "unexpected_character", 4),
    ("2d6 + ⚔", "unexpected_character", 6),
    ("1 + * #", "unexpected_character", 6),
    ("1 + # \u2694", "unexpected_character", 6),
    ("1" * 999 + "\U0001F3B2", "unexpected_character", 999),
    ("1" * 1001 + "\u2694", "unexpected_character", 1001),
    ("1.5", "invalid_token", 0),
    ("2d6x", "invalid_token", 0),
    ("Dex", "invalid_token", 0),
    ("50%", "invalid_token", 0),
    ("a..b", "invalid_token", 0),
    ("9007199254740992", "number_out_of_range", 0),
    ("0d6", "dice_count_out_of_range", 0),
    ("1001d6", "dice_count_out_of_range", 0),
    ("d0", "dice_sides_out_of_range", 0),
    ("1 + d1000001", "dice_sides_out_of_range", 4),
    ("4d6kh0", "selector_count_out_of_range", 0),
    ("4d6kh5", "selector_count_out_of_range", 0),
    ("4d6dl4", "selector_count_out_of_range", 0),
    ("1d6dl", "selector_count_out_of_range", 0),
    ("foo(1)", "unknown_function", 0),
    ("abs(1, 2)", "wrong_argument_count", 0),
    ("clamp(1, 2)", "wrong_argument_count", 0),
    ("abs(1, foo(2))", "unknown_function", 7),
    ("max + 1", "reserved_name", 0),
    ("max()", "unexpected_token", 4),
    ("max(1,)", "unexpected_token", 6),
    ("max(1 2)", "unexpected_token", 6),
    ("max(1", "unexpected_end", 5),
    ("1 +", "unexpected_end", 3),
    ("(1 + 2", "unexpected_end", 6),
    ("1 + 2)", "unexpected_token", 5),
    ("2d6 3", "unexpected_token", 4),
    ("1 + 2 d6", "unexpected_token", 6),
    ("*3", "unexpected_token", 0),
    ("2d6(1)", "unexpected_token", 3),
    ("()", "unexpected_token", 1),
]


def parse_vectors() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for expression, expected in PARSE_OK:
        got = ref.canonical(ref.parse(expression))
        assert got == expected, f"{expression!r}: reference gives {got!r}, expected {expected!r}"
        cases.append({"expression": expression, "canonical": expected})
    for expression, code, position in PARSE_ERRORS:
        try:
            ref.parse(expression)
        except ref.SpecError as error:
            got = (error.code, error.position)
            assert got == (code, position), f"{expression!r}: reference gives {got}, expected {(code, position)}"
        else:
            raise AssertionError(f"{expression!r}: expected {code}")
        cases.append({"expression": expression, "error": {"code": code, "position": position}})
    return {
        "description": (
            "Parsing only. Successful cases give the canonical form; error cases give the "
            "error code and zero-based position. See spec/expressions.md."
        ),
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# dice/evaluate.json
# ---------------------------------------------------------------------------

EVALUATE = [
    # expression, seed, variables
    ("10", 0, None),
    ("3d1", 0, None),
    ("1d20", 42, None),
    ("2d6+3", 1, None),
    ("d%", 99, None),
    ("1d6 + 1d8 + 1d10", 5, None),
    ("4d6kh3", 7, None),
    ("4d6dl1", 7, None),
    ("2d20kh1", 3, None),
    ("2d20kl1", 3, None),
    ("4d2kh2", 1, None),
    ("5d3kl2", 4, None),
    ("6d4dh2", 8, None),
    ("8d6dh2 * 2", 2024, None),
    ("abs(1d6 - 1d6)", 11, None),
    ("max(1d6, 1d8, 2)", 13, None),
    ("-2d6 + 3*4", 21, None),
    ("(score - 10) / 2", 0, {"score": 15}),
    ("(score - 10) / 2", 0, {"score": 10}),
    ("(score - 10) / 2", 0, {"score": 8}),
    ("(score - 10) / 2", 0, {"score": 1}),
    ("7 / 2", 0, None),
    ("-7 / 2", 0, None),
    ("7 / -2", 0, None),
    ("-7 / -2", 0, None),
    ("max(1, level / 2)", 0, {"level": 1}),
    ("max(1, level / 2)", 0, {"level": 9}),
    ("clamp(x, 0, 10)", 0, {"x": 15}),
    ("clamp(x, 0, 10)", 0, {"x": -3}),
    ("ability.str + 1d20", 6, {"ability.str": 3}),
    ("9007199254740991 + 0", 0, None),
    ("-9007199254740991", 0, None),
]

EVALUATE_ERRORS = [
    # expression, seed, variables, code, position
    ("1 / 0", 0, None, "division_by_zero", 2),
    ("1d6 / (2 - 2)", 1, None, "division_by_zero", 4),
    ("x + 1", 0, None, "unknown_variable", 0),
    ("1d6 + y", 0, {"x": 1}, "unknown_variable", 6),
    ("9007199254740991 + 1", 0, None, "overflow", 17),
    ("9007199254740991 * 2", 0, None, "overflow", 17),
    ("-9007199254740991 - 1", 0, None, "overflow", 18),
    ("max(9007199254740991 + 1, 0)", 0, None, "overflow", 21),
]


def evaluate_vectors() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for expression, seed, variables in EVALUATE:
        case: dict[str, Any] = {"expression": expression, "seed": seed}
        if variables is not None:
            case["variables"] = variables
        case["result"] = ref.evaluate(expression, seed, variables)
        cases.append(case)
    for expression, seed, variables, code, position in EVALUATE_ERRORS:
        try:
            ref.evaluate(expression, seed, variables)
        except ref.SpecError as error:
            got = (error.code, error.position)
            assert got == (code, position), f"{expression!r}: reference gives {got}, expected {(code, position)}"
        else:
            raise AssertionError(f"{expression!r}: expected {code}")
        case = {"expression": expression, "seed": seed}
        if variables is not None:
            case["variables"] = variables
        case["error"] = {"code": code, "position": position}
        cases.append(case)
    check_hand_verified(cases)
    return {
        "description": (
            "Evaluate each expression with a fresh Xoshiro128StarStar generator from seed and the "
            "given variables (none if absent). Successful cases give the full RollResult "
            "(spec/schemas/roll-result.schema.json); error cases give the error code and position. "
            "See spec/expressions.md."
        ),
        "cases": cases,
    }


def check_hand_verified(cases: list[dict[str, Any]]) -> None:
    """Assert results that can be derived without the generator."""
    by_key = {(c["expression"], json.dumps(c.get("variables"), sort_keys=True)): c for c in cases}

    def total(expression: str, variables: dict[str, int] | None = None) -> int:
        return by_key[(expression, json.dumps(variables, sort_keys=True))]["result"]["total"]

    assert total("10") == 10
    assert total("3d1") == 3
    assert total("(score - 10) / 2", {"score": 15}) == 2
    assert total("(score - 10) / 2", {"score": 10}) == 0
    assert total("(score - 10) / 2", {"score": 8}) == -1
    assert total("(score - 10) / 2", {"score": 1}) == -5
    assert (total("7 / 2"), total("-7 / 2"), total("7 / -2"), total("-7 / -2")) == (3, -4, -4, 3)
    assert total("max(1, level / 2)", {"level": 1}) == 1
    assert total("max(1, level / 2)", {"level": 9}) == 4
    assert total("clamp(x, 0, 10)", {"x": 15}) == 10
    assert total("clamp(x, 0, 10)", {"x": -3}) == 0

    # kh3 and dl1 on the same seed roll the same dice and keep the same ones.
    kh = by_key[("4d6kh3", "null")]["result"]["dice"][0]
    dl = by_key[("4d6dl1", "null")]["result"]["dice"][0]
    assert kh["rolls"] == dl["rolls"]

    # Every successful result is internally consistent.
    for case in cases:
        result = case.get("result")
        if not result:
            continue
        for term in result["dice"]:
            assert len(term["rolls"]) == term["count"]
            assert all(1 <= r["value"] <= term["sides"] for r in term["rolls"])
            assert term["subtotal"] == sum(r["value"] for r in term["rolls"] if r["kept"])
            kept = sum(r["kept"] for r in term["rolls"])
            selector = term["selector"]
            if selector is None:
                assert kept == term["count"]
            elif selector["mode"].startswith("keep"):
                assert kept == selector["count"]
            else:
                assert kept == term["count"] - selector["count"]


# ---------------------------------------------------------------------------


FILES = {
    "rng/xoshiro128starstar.json": xoshiro_vectors,
    "rng/int-between.json": int_between_vectors,
    "dice/parse.json": parse_vectors,
    "dice/evaluate.json": evaluate_vectors,
}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any vector file is out of date")
    args = parser.parse_args()

    stale = []
    for relative, build in FILES.items():
        path = OUT / relative
        content = render(build())
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        if args.check:
            stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"wrote spec/conformance/{relative}")
    if stale:
        print("Out-of-date vectors (run `make vectors`):", *stale, sep="\n  ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
