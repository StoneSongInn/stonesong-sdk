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
import engine_reference as eng  # noqa: E402
import spec_reference as ref  # noqa: E402
import units_reference as units  # noqa: E402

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
# engine/* (spec/engine.md)
# ---------------------------------------------------------------------------


def M(id: str, operation: str, value: str, target: str = "x", **extra: Any) -> dict[str, Any]:
    """Shorthand for a modifier definition."""
    return {"id": id, "target": target, "operation": operation, "value": value, **extra}


def expect_error(fn, expected: tuple[str, int | None, str | None], label: str) -> dict[str, Any]:
    """Run fn, assert it raises the expected (code, position, subject), and return the error JSON."""
    try:
        fn()
    except ref.SpecError as error:
        got = (error.code, error.position, error.subject)
        assert got == expected, f"{label}: reference gives {got}, expected {expected}"
        return error.to_json()
    raise AssertionError(f"{label}: expected {expected}")


X = {"name": "x"}
XT = {"name": "x", "tags": ["t"]}

MODIFIER_CASES: list[tuple[str, dict, int, list, dict | None, Any]] = [
    # name, target, base, modifiers, variables, expected (value, applied, suppressed) or error tuple
    ("no modifiers", X, 10, [], None, (10, [], [])),
    ("adds stack", X, 10, [M("a", "add", "2"), M("b", "add", "3")], None, (15, ["a", "b"], [])),
    ("negative add", X, 10, [M("a", "add", "-2")], None, (8, ["a"], [])),
    ("set replaces the base before adds", X, 10, [M("a", "add", "2"), M("s", "set", "18")], None, (20, ["s", "a"], [])),
    ("highest-priority set wins", X, 10, [M("s1", "set", "12"), M("s2", "set", "15", priority=1)], None, (15, ["s2"], ["s1"])),
    ("first set wins a priority tie", X, 10, [M("s1", "set", "12"), M("s2", "set", "15")], None, (12, ["s1"], ["s2"])),
    ("group keeps the first on a tie", X, 10, [M("g1", "add", "2", group="armor"), M("g2", "add", "3", group="armor")], None, (12, ["g1"], ["g2"])),
    ("group keeps the highest priority", X, 10, [M("g1", "add", "2", group="armor"), M("g2", "add", "3", group="armor", priority=5)], None, (13, ["g2"], ["g1"])),
    ("groups span operations", X, 10, [M("a", "add", "5", group="g"), M("s", "set", "1", group="g", priority=1)], None, (1, ["s"], ["a"])),
    ("group and set selection combine", X, 10, [M("s1", "set", "20", group="g"), M("s2", "set", "30", group="g", priority=2), M("s3", "set", "40", priority=1)], None, (30, ["s2"], ["s1", "s3"])),
    ("multiply then divide regardless of listing", X, 7, [M("d", "divide", "2"), M("m", "multiply", "3")], None, (10, ["m", "d"], [])),
    ("divide rounds down", X, -7, [M("d", "divide", "2")], None, (-4, ["d"], [])),
    ("minimum raises", X, 3, [M("lo", "minimum", "10")], None, (10, ["lo"], [])),
    ("maximum lowers", X, 30, [M("hi", "maximum", "20")], None, (20, ["hi"], [])),
    ("maximum wins a conflict with minimum", X, 7, [M("hi", "maximum", "5"), M("lo", "minimum", "10")], None, (5, ["lo", "hi"], [])),
    ("all phases in order", X, 4, [M("mx", "maximum", "100"), M("mn", "minimum", "0"), M("dv", "divide", "4"), M("ml", "multiply", "6"), M("ad", "add", "4"), M("st", "set", "6")], None, (15, ["st", "ad", "ml", "dv", "mn", "mx"], [])),
    ("tags and names select modifiers", XT, 10, [M("t1", "add", "1", target="#t"), M("y", "add", "100", target="y"), M("u", "add", "1000", target="#u")], None, (11, ["t1"], [])),
    ("non-matching modifiers do not suppress", X, 10, [M("m1", "add", "2", group="g"), M("m2", "add", "5", group="g", priority=9, target="y")], None, (12, ["m1"], [])),
    ("values use variables", X, 10, [M("a", "add", "bonus * 2")], {"bonus": 3}, (16, ["a"], [])),
    ("set uses variables", X, 0, [M("s", "set", "level + 1")], {"level": 4}, (5, ["s"], [])),
    ("source does not affect the result", X, 1, [M("a", "add", "1", source="item.ring")], None, (2, ["a"], [])),
    ("dice are not allowed", X, 10, [M("a", "add", "2 + 1d4")], None, ("dice_not_allowed", 4, "a")),
    ("divide by zero value", X, 10, [M("d", "divide", "0")], None, ("invalid_modifier", None, "d")),
    ("divide by a negative value", X, 10, [M("d", "divide", "-2")], None, ("invalid_modifier", None, "d")),
    ("overflow", X, MAX_SAFE, [M("m", "multiply", "2")], None, ("overflow", None, "m")),
    ("unknown variable in a value", X, 10, [M("a", "add", "1 + foo")], None, ("unknown_variable", 4, "a")),
    ("division by zero in a value", X, 10, [M("a", "add", "1 / 0")], None, ("division_by_zero", 2, "a")),
    ("unknown operation", X, 10, [M("m", "power", "2")], None, ("invalid_modifier", None, "m")),
    ("invalid id", X, 10, [M("Bad", "add", "2")], None, ("invalid_modifier", None, "Bad")),
    ("invalid target", X, 10, [M("m", "add", "2", target="#")], None, ("invalid_modifier", None, "m")),
    ("invalid group", X, 10, [M("m", "add", "2", group="Group")], None, ("invalid_modifier", None, "m")),
    ("unknown field", X, 10, [M("m", "add", "2", extra=1)], None, ("invalid_modifier", None, "m")),
    ("missing value", X, 10, [{"id": "m", "target": "x", "operation": "add"}], None, ("invalid_modifier", None, "m")),
    ("value does not parse", X, 10, [M("m", "add", "1 +")], None, ("unexpected_end", 3, "m")),
]


def modifier_vectors() -> dict[str, Any]:
    cases = []
    for name, target, base, modifiers, variables, expected in MODIFIER_CASES:
        case: dict[str, Any] = {"name": name, "target": target, "base": base, "modifiers": modifiers}
        if variables is not None:
            case["variables"] = variables
        run = lambda: eng.modifiers_case(target, base, modifiers, variables or {})  # noqa: E731
        if isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            value, applied, suppressed = expected
            want = {"value": value, "applied": applied, "suppressed": suppressed}
            got = run()
            assert got == want, f"{name}: reference gives {got}, expected {want}"
            case["result"] = want
        cases.append(case)
    return {
        "description": (
            "Apply modifiers to a base value for a target with a name and tags. Non-matching modifiers are "
            "ignored. Variables (none if absent) are available to modifier values. Results give the value and "
            "the applied (application order) and suppressed (listed order) modifier ids. See spec/engine.md."
        ),
        "cases": cases,
    }


ABILITIES = {
    "ability.str": {"base": 15, "tags": ["ability"]},
    "ability.dex": {"base": 12, "tags": ["ability"]},
    "ability.str_mod": {"formula": "(ability.str - 10) / 2", "tags": ["ability_mod"]},
    "ability.dex_mod": {"formula": "(ability.dex - 10) / 2", "tags": ["ability_mod"]},
    "armor_class": {"formula": "10 + ability.dex_mod"},
}


def R(value: int, applied: list[str] | None = None, suppressed: list[str] | None = None) -> dict[str, Any]:
    return {"value": value, "applied": applied or [], "suppressed": suppressed or []}


STAT_CASES: list[tuple[str, dict, list, Any]] = [
    # name, stat block, modifiers, expected {stat: R(...)} or error tuple
    ("bases only", {"stats": {"speed": {"base": 30}, "level": {"base": 3}}}, [], {"level": R(3), "speed": R(30)}),
    ("formulas use other stats", {"stats": ABILITIES}, [],
     {"ability.dex": R(12), "ability.dex_mod": R(1), "ability.str": R(15), "ability.str_mod": R(2), "armor_class": R(11)}),
    ("a modifier flows into formulas", {"stats": ABILITIES}, [M("belt", "set", "21", target="ability.str")],
     {"ability.dex": R(12), "ability.dex_mod": R(1), "ability.str": R(21, ["belt"]), "ability.str_mod": R(5), "armor_class": R(11)}),
    ("a tag modifier reaches every tagged stat", {"stats": ABILITIES}, [M("tome", "add", "2", target="#ability")],
     {"ability.dex": R(14, ["tome"]), "ability.dex_mod": R(2), "ability.str": R(17, ["tome"]), "ability.str_mod": R(3), "armor_class": R(12)}),
    ("modifier values may use stats", {"stats": ABILITIES}, [M("shield", "add", "2 + ability.str_mod", target="armor_class")],
     {"ability.dex": R(12), "ability.dex_mod": R(1), "ability.str": R(15), "ability.str_mod": R(2), "armor_class": R(15, ["shield"])}),
    ("formulas round down", {"stats": {"low": {"base": 8}, "lowest": {"base": 1}, "low_mod": {"formula": "(low - 10) / 2"}, "lowest_mod": {"formula": "(lowest - 10) / 2"}}}, [],
     {"low": R(8), "low_mod": R(-1), "lowest": R(1), "lowest_mod": R(-5)}),
    ("groups and suppression per stat", {"stats": {"armor_class": {"base": 10}}},
     [M("ring", "add", "1", target="armor_class", group="protection"), M("cloak", "add", "2", target="armor_class", group="protection", priority=1)],
     {"armor_class": R(12, ["cloak"], ["ring"])}),
    ("a cycle", {"stats": {"a": {"formula": "b"}, "b": {"formula": "a"}}}, [], ("circular_dependency", None, "a")),
    ("a self-reference", {"stats": {"a": {"formula": "a + 1"}}}, [], ("circular_dependency", None, "a")),
    ("a cycle through a modifier", {"stats": {"a": {"base": 1}}}, [M("m", "add", "a", target="a")], ("circular_dependency", None, "a")),
    ("the first stat on a cycle is named", {"stats": {"a": {"base": 1}, "c": {"formula": "b"}, "b": {"formula": "c"}}}, [], ("circular_dependency", None, "b")),
    ("unknown variable in a formula", {"stats": {"a": {"formula": "1 + missing"}}}, [], ("unknown_variable", 4, "a")),
    ("unknown variable in a modifier", {"stats": {"a": {"base": 1}}}, [M("m", "add", "missing", target="a")], ("unknown_variable", 0, "m")),
    ("dice in a formula", {"stats": {"hp": {"formula": "8 + 1d8"}}}, [], ("dice_not_allowed", 4, "hp")),
    ("dice in a modifier", {"stats": {"hp": {"base": 8}}}, [M("roll", "add", "1d8", target="hp")], ("dice_not_allowed", 0, "roll")),
    ("dice are checked before cycles", {"stats": {"a": {"formula": "a"}, "b": {"base": 1}}}, [M("d", "add", "1d4", target="b")], ("dice_not_allowed", 0, "d")),
    ("cycles are checked before evaluation", {"stats": {"a": {"formula": "missing"}, "b": {"formula": "b"}}}, [], ("circular_dependency", None, "b")),
    ("evaluation errors follow name order", {"stats": {"b": {"formula": "2 / 0"}, "a": {"formula": "1 / 0"}}}, [], ("division_by_zero", 2, "a")),
    ("dependencies are resolved first", {"stats": {"a": {"formula": "b + 1"}, "b": {"formula": "10 / 0"}}}, [], ("division_by_zero", 3, "b")),
    ("non-positive divisor", {"stats": {"a": {"base": 1}}}, [M("d", "divide", "0", target="a")], ("invalid_modifier", None, "d")),
    ("formula does not parse", {"stats": {"a": {"formula": "(1 +"}}}, [], ("unexpected_end", 4, "a")),
    ("both base and formula", {"stats": {"a": {"base": 1, "formula": "2"}}}, [], ("invalid_definition", None, "a")),
    ("neither base nor formula", {"stats": {"a": {"tags": []}}}, [], ("invalid_definition", None, "a")),
    ("invalid stat name", {"stats": {"Str": {"base": 1}}}, [], ("invalid_definition", None, "Str")),
    ("invalid tag", {"stats": {"a": {"base": 1, "tags": ["Bad"]}}}, [], ("invalid_definition", None, "a")),
    ("unknown stat field", {"stats": {"a": {"base": 1, "max": 2}}}, [], ("invalid_definition", None, "a")),
    ("base outside the safe range", {"stats": {"a": {"base": MAX_SAFE + 1}}}, [], ("invalid_definition", None, "a")),
    ("definitions are validated in name order", {"stats": {"b": {"tags": []}, "a": {"base": 1, "formula": "1"}}}, [], ("invalid_definition", None, "a")),
    ("malformed stat block", {"stats": 5}, [], ("invalid_definition", None, None)),
]


def stat_vectors() -> dict[str, Any]:
    cases = []
    for name, block, modifiers, expected in STAT_CASES:
        case: dict[str, Any] = {"name": name, "stat_block": block, "modifiers": modifiers}
        run = lambda: eng.resolve_stats(block, modifiers)  # noqa: E731
        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            want = {"stats": expected}
            got = run()
            assert got == want, f"{name}: reference gives {got}, expected {want}"
            case["result"] = want
        cases.append(case)
    return {
        "description": (
            "Resolve a stat block with a list of modifiers. Results give every stat's value and applied and "
            "suppressed modifier ids. See spec/engine.md."
        ),
        "cases": cases,
    }


def C(before: int, after: int, requested: int) -> dict[str, int]:
    return {"before": before, "after": after, "requested": requested, "applied": after - before}


RESOURCE_CASES: list[tuple[str, dict, list, Any]] = [
    # name, resource, operations, expected (initial, changes) or error tuple
    ("spend and restore within the range", {"maximum": 10}, [{"change": -3}, {"change": 2}], (10, [C(10, 7, -3), C(7, 9, 2)])),
    ("clamped at the minimum", {"maximum": 10, "current": 4}, [{"change": -20}], (4, [C(4, 0, -20)])),
    ("clamped at the maximum", {"maximum": 10, "current": 8}, [{"change": 5}], (8, [C(8, 10, 5)])),
    ("set clamps and reports the requested change", {"maximum": 10, "current": 5}, [{"set": 100}, {"set": -5}, {"set": 3}], (5, [C(5, 10, 95), C(10, 0, -15), C(0, 3, 3)])),
    ("current is clamped on creation", {"maximum": 10, "current": 50}, [], (10, [])),
    ("negative minimum", {"minimum": -10, "maximum": 10, "current": 0}, [{"change": -15}], (0, [C(0, -10, -15)])),
    ("minimum equals maximum", {"minimum": 3, "maximum": 3}, [{"change": 1}], (3, [C(3, 3, 1)])),
    ("minimum above maximum", {"minimum": 5, "maximum": 4}, [], ("invalid_definition", None, None)),
    ("missing maximum", {"current": 4}, [], ("invalid_definition", None, None)),
    ("unknown field", {"maximum": 4, "temporary": 2}, [], ("invalid_definition", None, None)),
    ("range wider than the safe range", {"minimum": -MAX_SAFE, "maximum": MAX_SAFE}, [], ("invalid_definition", None, None)),
    ("amount outside the safe range", {"maximum": 4}, [{"change": MAX_SAFE + 1}], ("invalid_amount", None, None)),
    ("requested change outside the safe range", {"minimum": -(2**52), "maximum": 2**52 - 1, "current": -(2**52)}, [{"set": MAX_SAFE}], ("overflow", None, None)),
]


def resource_vectors() -> dict[str, Any]:
    cases = []
    for name, resource, operations, expected in RESOURCE_CASES:
        case: dict[str, Any] = {"name": name, "resource": resource, "operations": operations}
        run = lambda: eng.resource_case(resource, operations)  # noqa: E731
        if isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            initial, changes = expected
            want = {"initial": initial, "changes": changes}
            got = run()
            assert got == want, f"{name}: reference gives {got}, expected {want}"
            case["result"] = want
        cases.append(case)
    return {
        "description": (
            "Create a resource, then apply each operation ({\"change\": n} or {\"set\": n}) in order. Results "
            "give the initial amount and each resource change. See spec/engine.md."
        ),
        "cases": cases,
    }


ATTACK = {
    "name": "attack.melee",
    "tags": ["attack"],
    "roll": "1d20",
    "target_number": 15,
    "modifiers": [
        M("str", "add", "ability.str_mod", target="attack.melee"),
        M("bless", "add", "1d4", target="#attack", source="spell.bless"),
        M("unrelated", "add", "100", target="#save"),
    ],
    "variables": {"ability.str_mod": 3},
}

CHECK_CASES: list[tuple[str, dict, int, Any]] = [
    # name, request, seed, expected error tuple or None (result from the reference)
    ("plain roll without a target", {"name": "luck", "roll": "1d20"}, 42, None),
    ("attack with modifiers", ATTACK, 42, None),
    ("attack with another seed", ATTACK, 7, None),
    ("set replaces the roll (advantage)", {**ATTACK, "modifiers": ATTACK["modifiers"] + [M("adv", "set", "2d20kh1", target="#attack")]}, 3, None),
    ("highest-priority set wins", {"name": "save.dex", "roll": "1d20", "modifiers": [M("adv", "set", "2d20kh1", target="save.dex"), M("dis", "set", "2d20kl1", target="save.dex", priority=1)]}, 3, None),
    ("phases after the roll apply to the total", {"name": "damage", "roll": "2d6", "modifiers": [M("crit", "multiply", "2", target="damage"), M("resist", "divide", "2", target="damage"), M("floor", "minimum", "1", target="damage")]}, 5, None),
    ("grouped adds do not stack", {"name": "skill.stealth", "roll": "1d20", "modifiers": [M("cloak", "add", "2", target="skill.stealth", group="magic"), M("boots", "add", "5", target="skill.stealth", group="magic")]}, 9, None),
    ("variables in the roll", {"name": "skill.athletics", "roll": "1d20 + prof", "target_number": 12, "variables": {"prof": 2}}, 11, None),
    ("greater_than", {"name": "c", "roll": "1d20", "target_number": 10, "comparator": "greater_than"}, 42, None),
    ("at_most", {"name": "c", "roll": "1d20", "target_number": 10, "comparator": "at_most"}, 42, None),
    ("less_than", {"name": "c", "roll": "1d20", "target_number": 10, "comparator": "less_than"}, 42, None),
    ("equal", {"name": "c", "roll": "1d20", "target_number": 15, "comparator": "equal"}, 42, None),
    ("no dice at all", {"name": "c", "roll": "10", "target_number": 25, "modifiers": [M("a", "add", "5", target="c"), M("m", "multiply", "2", target="c"), M("cap", "maximum", "25", target="c")]}, 0, None),
    ("dice in a multiply", {"name": "c", "roll": "1d20", "modifiers": [M("m", "multiply", "1d4", target="c")]}, 0, ("dice_not_allowed", 0, "m")),
    ("dice in a suppressed maximum", {"name": "c", "roll": "1d20", "modifiers": [M("a", "maximum", "20", target="c", group="g", priority=1), M("b", "maximum", "1d20", target="c", group="g")]}, 0, ("dice_not_allowed", 0, "b")),
    ("unknown variable in the roll", {"name": "c", "roll": "1d20 + prof"}, 0, ("unknown_variable", 8, "c")),
    ("unknown variable in an add", {"name": "c", "roll": "1d20", "modifiers": [M("a", "add", "bonus", target="c")]}, 0, ("unknown_variable", 10, "c")),
    ("unknown variable in a multiply", {"name": "c", "roll": "1d20", "modifiers": [M("m", "multiply", "factor", target="c")]}, 0, ("unknown_variable", 0, "m")),
    ("non-positive divisor", {"name": "c", "roll": "1d20", "modifiers": [M("d", "divide", "0", target="c")]}, 0, ("invalid_modifier", None, "d")),
    ("combined expression too long", {"name": "c", "roll": "1+" * 496 + "1", "modifiers": [M("a", "add", "1", target="c")]}, 0, ("expression_too_long", 1000, "c")),
    ("margin outside the safe range", {"name": "c", "roll": "9007199254740991", "target_number": -MAX_SAFE}, 0, ("overflow", None, "c")),
    ("roll does not parse", {"name": "c", "roll": "1d20 +"}, 0, ("unexpected_end", 6, "c")),
    ("invalid comparator", {"name": "c", "roll": "1d20", "target_number": 10, "comparator": "beats"}, 0, ("invalid_definition", None, "c")),
    ("invalid name", {"name": "Check", "roll": "1d20"}, 0, ("invalid_definition", None, None)),
    ("missing roll", {"name": "c"}, 0, ("invalid_definition", None, "c")),
    ("unknown field", {"name": "c", "roll": "1d20", "dc": 10}, 0, ("invalid_definition", None, "c")),
    ("invalid variable", {"name": "c", "roll": "1d20", "variables": {"x": 1.5}}, 0, ("invalid_variable", None, "c")),
    ("invalid modifier", {"name": "c", "roll": "1d20", "modifiers": [M("m", "add", "2", target="c", priority=1.5)]}, 0, ("invalid_modifier", None, "m")),
]


def check_vectors() -> dict[str, Any]:
    cases = []
    for name, request, seed, expected in CHECK_CASES:
        case: dict[str, Any] = {"name": name, "request": request, "seed": seed}
        run = lambda: eng.resolve_check(request, seed)  # noqa: E731
        if expected is not None:
            case["error"] = expect_error(run, expected, name)
        else:
            result = run()
            check_check_result(request, result)
            case["result"] = result
        cases.append(case)
    by_name = {c["name"]: c for c in cases}
    no_dice = by_name["no dice at all"]["result"]
    assert (no_dice["total"], no_dice["success"], no_dice["margin"]) == (25, True, 0)
    assert by_name["equal"]["result"]["success"] is True  # 1d20 with seed 42 rolls 15
    return {
        "description": (
            "Resolve a check request with the default pipeline and a fresh Xoshiro128StarStar generator from "
            "seed. Results give the full check result. See spec/engine.md."
        ),
        "cases": cases,
    }


def check_check_result(request: dict[str, Any], result: dict[str, Any]) -> None:
    """Internal consistency of a check result, independent of the generator."""
    assert result["roll"]["expression"] == result["expression"]
    target = request.get("target_number")
    if target is None:
        assert result["success"] is None and result["margin"] is None
    else:
        assert result["margin"] == result["total"] - target
        op = {"at_least": int.__ge__, "greater_than": int.__gt__, "at_most": int.__le__, "less_than": int.__lt__, "equal": int.__eq__}
        assert result["success"] == op[request.get("comparator", "at_least")](result["total"], target)
    if not any(m["operation"] in ("multiply", "divide", "minimum", "maximum") for m in request.get("modifiers", [])):
        assert result["total"] == result["roll"]["total"]
    assert result["tags"] == []

# ---------------------------------------------------------------------------
# units/* (spec/units.md)
# ---------------------------------------------------------------------------

TEMPLATE = {
    "stats": {
        "ability.dex": {"base": 10, "tags": ["ability"]},
        "ability.dex_mod": {"formula": "(ability.dex - 10) / 2"},
        "level": {"base": 2},
    },
    "resources": {"hit_points": {"maximum": "8 + level * 5"}},
    "checks": {
        "initiative": {"roll": "1d20 + ability.dex_mod", "tags": ["dexterity"]},
        "stealth": {"roll": "1d20 + ability.dex_mod", "tags": ["dexterity", "skill"], "comparator": "greater_than"},
        "attack": {"roll": "1d20 + prof"},
    },
}
U = {"id": "u"}


def S(value: int, applied: list[str] | None = None) -> dict[str, Any]:
    return {"value": value, "applied": applied or [], "suppressed": []}


def stats3(dex: int = 10, mod: int = 0, level: int = 2, level_applied: list[str] | None = None,
           dex_applied: list[str] | None = None) -> dict[str, Any]:
    return {"ability.dex": S(dex, dex_applied), "ability.dex_mod": S(mod), "level": S(level, level_applied)}


def HP(current: int, maximum: int, minimum: int = 0) -> dict[str, int]:
    return {"current": current, "minimum": minimum, "maximum": maximum}


def T(**changes: Any) -> dict[str, Any]:
    """TEMPLATE with top-level fields replaced."""
    return {**TEMPLATE, **changes}


RESOLVE_CASES: list[tuple[str, dict, dict, Any]] = [
    # name, template, unit, expected resolution or error tuple
    ("template defaults only", TEMPLATE, U, {"stats": stats3(), "resources": {"hit_points": HP(18, 18)}}),
    ("unit stats replace template stats", TEMPLATE, {"id": "u", "stats": {"ability.dex": {"base": 16}}},
     {"stats": stats3(dex=16, mod=3), "resources": {"hit_points": HP(18, 18)}}),
    ("modifiers flow into formulas and bounds", TEMPLATE, {"id": "u", "modifiers": [M("train", "add", "1", target="level")]},
     {"stats": stats3(level=3, level_applied=["train"]), "resources": {"hit_points": HP(23, 23)}}),
    ("modifiers match template stat tags", TEMPLATE, {"id": "u", "modifiers": [M("gloves", "add", "2", target="#ability")]},
     {"stats": stats3(dex=12, mod=1, dex_applied=["gloves"]), "resources": {"hit_points": HP(18, 18)}}),
    ("current is clamped to the maximum", TEMPLATE, {"id": "u", "resources": {"hit_points": {"current": 50}}},
     {"stats": stats3(), "resources": {"hit_points": HP(18, 18)}}),
    ("current below the maximum is kept", TEMPLATE, {"id": "u", "resources": {"hit_points": {"current": 9}}},
     {"stats": stats3(), "resources": {"hit_points": HP(9, 18)}}),
    ("unit-only resource", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "level"}}},
     {"stats": stats3(), "resources": {"hit_points": HP(18, 18), "ki": HP(2, 2)}}),
    ("unit entry overrides bounds", TEMPLATE, {"id": "u", "resources": {"hit_points": {"maximum": "5", "minimum": "-5", "current": -9}}},
     {"stats": stats3(), "resources": {"hit_points": HP(-5, 5, -5)}}),
    ("empty template", {}, {"id": "u", "stats": {"a": {"base": 1}}}, {"stats": {"a": S(1)}, "resources": {}}),
    ("template formula uses a unit stat", {"stats": {"total": {"formula": "a + 1"}}}, {"id": "u", "stats": {"a": {"base": 4}}},
     {"stats": {"a": S(4), "total": S(5)}, "resources": {}}),
    ("template unknown field", {"stat": {}}, U, ("invalid_definition", None, None)),
    ("template resource without maximum", T(resources={"hp": {"minimum": "0"}}), U, ("invalid_definition", None, "hp")),
    ("template resource unknown field", T(resources={"hp": {"maximum": "1", "temporary": "0"}}), U, ("invalid_definition", None, "hp")),
    ("dice in a template resource bound", T(resources={"hp": {"maximum": "1d8"}}), U, ("dice_not_allowed", 0, "hp")),
    ("template resource bound does not parse", T(resources={"hp": {"maximum": "8 +"}}), U, ("unexpected_end", 3, "hp")),
    ("template check unknown comparator", T(checks={"save": {"roll": "1d20", "comparator": "beats"}}), U, ("invalid_definition", None, "save")),
    ("template check invalid tags", T(checks={"save": {"roll": "1d20", "tags": ["Bad"]}}), U, ("invalid_definition", None, "save")),
    ("template check without roll", T(checks={"save": {"tags": []}}), U, ("invalid_definition", None, "save")),
    ("template check roll does not parse", T(checks={"save": {"roll": "1d20 +"}}), U, ("unexpected_end", 6, "save")),
    ("template stats are validated first", T(stats={"a": {}}, resources={"hp": {}}), U, ("invalid_definition", None, "a")),
    ("template resources before checks", T(resources={"hp": {}}, checks={"c": {}}), U, ("invalid_definition", None, "hp")),
    ("unit invalid id", TEMPLATE, {"id": "Bad"}, ("invalid_definition", None, "Bad")),
    ("unit without id", TEMPLATE, {"name": "x"}, ("invalid_definition", None, None)),
    ("unit unknown field", TEMPLATE, {"id": "u", "level": 3}, ("invalid_definition", None, "u")),
    ("unit invalid tags", TEMPLATE, {"id": "u", "tags": "monster"}, ("invalid_definition", None, "u")),
    ("unit stat conflicts", TEMPLATE, {"id": "u", "stats": {"level": {"base": 1, "formula": "2"}}}, ("invalid_definition", None, "level")),
    ("unit-only resource without maximum", TEMPLATE, {"id": "u", "resources": {"ki": {"current": 1}}}, ("invalid_definition", None, "ki")),
    ("unit resource current not an integer", TEMPLATE, {"id": "u", "resources": {"hit_points": {"current": 1.5}}}, ("invalid_definition", None, "hit_points")),
    ("dice in a unit resource bound", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "level + 1d4"}}}, ("dice_not_allowed", 8, "ki")),
    ("unit invalid modifier", TEMPLATE, {"id": "u", "modifiers": [M("m", "add", "1", priority="high")]}, ("invalid_modifier", None, "m")),
    ("unit validation order: resources before modifiers", TEMPLATE, {"id": "u", "resources": {"ki": {}}, "modifiers": [M("Bad", "add", "1")]}, ("invalid_definition", None, "ki")),
    ("stat cycle in a unit", TEMPLATE, {"id": "u", "stats": {"level": {"formula": "level + 1"}}}, ("circular_dependency", None, "level")),
    ("unknown variable in a bound", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "monk_level"}}}, ("unknown_variable", 0, "ki")),
    ("minimum is evaluated before maximum", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "foo", "minimum": "1 + bar"}}}, ("unknown_variable", 4, "ki")),
    ("resources are resolved in name order", TEMPLATE, {"id": "u", "resources": {"zz": {"maximum": "z"}, "aa": {"maximum": "1 + a"}}}, ("unknown_variable", 4, "aa")),
    ("division by zero in a bound", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "level / 0"}}}, ("division_by_zero", 6, "ki")),
    ("minimum above maximum", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": "1", "minimum": "level"}}}, ("invalid_definition", None, "ki")),
    ("range wider than the safe range", TEMPLATE, {"id": "u", "resources": {"ki": {"maximum": str(MAX_SAFE), "minimum": f"-{MAX_SAFE}"}}}, ("invalid_definition", None, "ki")),
]


def resolve_vectors() -> dict[str, Any]:
    cases = []
    for name, template, unit, expected in RESOLVE_CASES:
        case: dict[str, Any] = {"name": name, "template": template, "unit": unit}
        run = lambda: units.Unit(template, unit).resolve()  # noqa: E731
        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            got = run()
            assert got == expected, f"{name}: reference gives {got}, expected {expected}"
            case["result"] = expected
        cases.append(case)
    return {
        "description": (
            "Create a unit from a template and unit data, then resolve it. Results give every stat's value, "
            "applied, and suppressed modifier ids, and every resource's current amount and bounds. Errors may "
            "come from validating the template, validating the unit, or resolving. See spec/units.md."
        ),
        "cases": cases,
    }


def CH(before: int, after: int, requested: int) -> dict[str, int]:
    return {"before": before, "after": after, "requested": requested, "applied": after - before}


def unit_json(resources: dict[str, Any], modifiers: list[dict] | None = None, **fields: Any) -> dict[str, Any]:
    base = {"id": "u", "name": "", "tags": [], "stats": {}, "resources": resources, "modifiers": modifiers or []}
    return {**base, **fields}


def full(modifier: dict[str, Any]) -> dict[str, Any]:
    return {"source": "", "priority": 0, "group": None, **modifier}


DRAIN = M("drain", "add", "-1", target="level")
OPERATION_CASES: list[tuple[str, dict, list, Any]] = [
    # name, unit, operations, expected (results, final unit) or error tuple; template is TEMPLATE.
    # A resolve result is compared on its resources only.
    ("spend, heal, and set", U,
     [{"op": "change_resource", "resource": "hit_points", "amount": -5},
      {"op": "change_resource", "resource": "hit_points", "amount": 10},
      {"op": "set_resource", "resource": "hit_points", "amount": 0}],
     ([CH(18, 13, -5), CH(13, 18, 10), CH(18, 0, -18)], unit_json({"hit_points": {"current": 0}}))),
    ("a falling maximum lowers current, which stays lowered", U,
     [{"op": "add_modifier", "modifier": DRAIN}, {"op": "resolve"}, {"op": "remove_modifier", "id": "drain"}, {"op": "resolve"}],
     ([None, {"hit_points": HP(13, 13)}, True, {"hit_points": HP(13, 18)}], unit_json({"hit_points": {"current": 13}}))),
    ("an unset current starts at the maximum when first resolved", U,
     [{"op": "add_modifier", "modifier": M("boost", "add", "2", target="level")},
      {"op": "change_resource", "resource": "hit_points", "amount": 5}],
     ([None, CH(28, 28, 5)], unit_json({"hit_points": {"current": 28}}, [full(M("boost", "add", "2", target="level"))]))),
    ("removing a missing modifier", U, [{"op": "remove_modifier", "id": "x"}], ([False], unit_json({}))),
    ("removing removes the first with the id",
     {"id": "u", "modifiers": [M("m", "add", "1", target="level"), M("m", "add", "2", target="level")]},
     [{"op": "remove_modifier", "id": "m"}, {"op": "variables"}],
     ([True, {"ability.dex": 10, "ability.dex_mod": 0, "level": 4}],
      unit_json({"hit_points": {"current": 28}}, [full(M("m", "add", "2", target="level"))]))),
    ("unit-only resources and serialization",
     {"id": "u", "name": "Monk", "tags": ["humanoid", "agile", "humanoid"], "stats": {"ability.dex": {"base": 16, "tags": ["b", "a"]}},
      "resources": {"ki": {"maximum": "level"}}},
     [{"op": "change_resource", "resource": "ki", "amount": -1}],
     ([CH(2, 1, -1)],
      unit_json({"hit_points": {"current": 18}, "ki": {"maximum": "level", "current": 1}}, name="Monk",
                tags=["agile", "humanoid"], stats={"ability.dex": {"base": 16, "tags": ["a", "b"]}}))),
    ("unresolved entries serialize as given", {"id": "u", "resources": {"hit_points": {"minimum": "-10"}}}, [],
     ([], unit_json({"hit_points": {"minimum": "-10"}}))),
    ("unknown resource", U, [{"op": "change_resource", "resource": "mana", "amount": -1}], ("unknown_resource", None, "mana")),
    ("invalid amount", U, [{"op": "set_resource", "resource": "hit_points", "amount": 1.5}], ("invalid_amount", None, None)),
    ("invalid modifier added", U, [{"op": "add_modifier", "modifier": M("m", "triple", "3")}], ("invalid_modifier", None, "m")),
    ("resolution errors stop operations", U,
     [{"op": "add_modifier", "modifier": M("bad", "add", "nope", target="level")},
      {"op": "change_resource", "resource": "hit_points", "amount": -1}], ("unknown_variable", 0, "bad")),
]


def operation_vectors() -> dict[str, Any]:
    cases = []
    for name, unit, operations, expected in OPERATION_CASES:
        case: dict[str, Any] = {"name": name, "unit": unit, "operations": operations}

        def run(unit: dict = unit, operations: list = operations) -> tuple[list, dict]:
            u = units.Unit(TEMPLATE, unit)
            results = units.run_operations(u, operations)
            return results, u.to_dict()

        if isinstance(expected, tuple) and isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            want_results, want_unit = expected
            results, final = run()
            for op, got, want in zip(operations, results, want_results, strict=True):
                if op["op"] == "resolve":
                    assert got["resources"] == want, f"{name}: {got['resources']} != {want}"
                else:
                    assert got == want, f"{name}: reference gives {got}, expected {want}"
            assert final == want_unit, f"{name}: final {final} != {want_unit}"
            case["result"] = {"results": results, "unit": final}
        cases.append(case)
    return {
        "description": (
            "Create a unit from the template below, then apply each operation in order. Operations: "
            "{\"op\": \"resolve\"}, {\"op\": \"variables\"}, {\"op\": \"change_resource\"|\"set_resource\", "
            "\"resource\", \"amount\"}, {\"op\": \"add_modifier\", \"modifier\"}, {\"op\": \"remove_modifier\", "
            "\"id\"}. Results give each operation's result (null for add_modifier) and the unit's serialized "
            "form afterwards. See spec/units.md."
        ),
        "template": TEMPLATE,
        "cases": cases,
    }


CHECK_UNIT_CASES: list[tuple[str, dict, dict, int, Any]] = [
    # name, unit, check call, seed, expected error tuple or hand assertions {field: value}
    ("stats become variables", {"id": "u", "stats": {"ability.dex": {"base": 16}}}, {"name": "initiative"}, 42,
     {"expression": "(1d20 + ability.dex_mod)", "applied": [], "tags": []}),
    ("unit modifiers on stats reach the check", {"id": "u", "modifiers": [M("boots", "add", "6", target="ability.dex")]},
     {"name": "initiative", "target_number": 10}, 7, {"expression": "(1d20 + ability.dex_mod)", "applied": []}),
    ("unit modifiers match check tags", {"id": "u", "modifiers": [M("alert", "add", "5", target="#dexterity")]},
     {"name": "initiative"}, 42, {"expression": "(1d20 + ability.dex_mod) + (5)", "applied": ["alert"]}),
    ("call modifiers follow unit modifiers", {"id": "u", "modifiers": [M("a", "add", "1", target="#skill", group="g")]},
     {"name": "stealth", "modifiers": [M("b", "add", "2", target="stealth", group="g")]}, 3,
     {"expression": "(1d20 + ability.dex_mod) + (1)", "applied": ["a"], "suppressed": ["b"]}),
    ("call variables replace stats", U, {"name": "initiative", "variables": {"ability.dex_mod": 10}}, 42, {"applied": []}),
    ("comparator comes from the definition", U, {"name": "stealth", "target_number": 15}, 42, {"comparator": "greater_than"}),
    ("call variables supply missing names", U, {"name": "attack", "variables": {"prof": 2}, "target_number": 12}, 11,
     {"expression": "(1d20 + prof)"}),
    ("unknown check", U, {"name": "jump"}, 0, ("unknown_check", None, "jump")),
    ("unknown check before resolution", {"id": "u", "stats": {"level": {"formula": "level"}}}, {"name": "jump"}, 0, ("unknown_check", None, "jump")),
    ("resolution errors", {"id": "u", "stats": {"level": {"formula": "level"}}}, {"name": "initiative"}, 0, ("circular_dependency", None, "level")),
    ("unknown variable in the roll", U, {"name": "attack"}, 0, ("unknown_variable", 8, "attack")),
    ("invalid target number", U, {"name": "initiative", "target_number": 1.5}, 0, ("invalid_definition", None, "initiative")),
]


def unit_check_vectors() -> dict[str, Any]:
    cases = []
    for name, unit, call, seed, expected in CHECK_UNIT_CASES:
        case: dict[str, Any] = {"name": name, "unit": unit, "check": call, "seed": seed}

        def run(unit: dict = unit, call: dict = call, seed: int = seed) -> dict[str, Any]:
            u = units.Unit(TEMPLATE, unit)
            return u.check(call["name"], seed, call.get("target_number"), call.get("modifiers"), call.get("variables"))

        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            result = run()
            for field, value in expected.items():
                assert result[field] == value, f"{name}: {field} = {result[field]}, expected {value}"
            assert result["name"] == call["name"]
            case["result"] = result
        cases.append(case)
    by_name = {c["name"]: c["result"] for c in cases if "result" in c}
    # Same seed and roll: the variables (dex 16 -> +3; override +10) shift the total exactly.
    plain = units.Unit(TEMPLATE, U).check("initiative", 42)["total"]
    assert by_name["stats become variables"]["total"] == plain + 3
    assert by_name["call variables replace stats"]["total"] == plain + 10
    assert by_name["unit modifiers on stats reach the check"]["roll"]["total"] == units.Unit(TEMPLATE, U).check("initiative", 7)["total"] + 3
    return {
        "description": (
            "Create a unit from the template below, then make a check: {\"name\", \"target_number\"?, "
            "\"modifiers\"?, \"variables\"?}, resolved with the default pipeline and a fresh Xoshiro128StarStar "
            "generator from seed. Results give the full check result. See spec/units.md."
        ),
        "template": TEMPLATE,
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# rulesets/* (spec/rulesets.md)
# ---------------------------------------------------------------------------

DOC_CORE = {"id": "core", "name": "Core", "version": "0.1.0", "license": "MIT"}
DOC_BASIC = {
    "id": "basic", "name": "Basic", "version": "1.0.0", "license": "MIT", "extends": "core",
    "stats": {"level": {"base": 1}, "might": {"base": 10, "tags": ["ability"]}},
    "resources": {"health": {"maximum": "10 + level"}},
    "checks": {"test": {"roll": "1d20 + might / 2"}},
}
DOC_HEROIC = {
    "id": "heroic", "name": "Heroic", "version": "1.0.0", "license": "CC-BY-4.0",
    "stats": {"might": {"base": 14}},
    "resources": {"luck": {"maximum": "3", "minimum": "0"}},
    "checks": {"test": {"roll": "2d20kh1 + might / 2", "tags": ["heroic"]}},
}
DOC_GRITTY = {"id": "gritty", "name": "Gritty", "version": "1.0.0", "license": "MIT", "extends": "basic",
              "resources": {"health": {"maximum": "5 + level"}}}
EMPTY = {"stats": {}, "resources": {}, "checks": {}}
BASIC_TEMPLATE = {
    "stats": {"level": {"base": 1}, "might": {"base": 10, "tags": ["ability"]}},
    "resources": {"health": {"maximum": "10 + level", "minimum": "0"}},
    "checks": {"test": {"roll": "1d20 + might / 2", "tags": [], "comparator": "at_least"}},
}
HEROIC_TEMPLATE = {
    "stats": {"level": {"base": 1}, "might": {"base": 14}},
    "resources": {"health": {"maximum": "10 + level", "minimum": "0"}, "luck": {"maximum": "3", "minimum": "0"}},
    "checks": {"test": {"roll": "2d20kh1 + might / 2", "tags": ["heroic"], "comparator": "at_least"}},
}
ALL_DOCS = [DOC_CORE, DOC_BASIC, DOC_HEROIC, DOC_GRITTY]


def doc(id: str, **fields: Any) -> dict[str, Any]:
    return {"id": id, "name": id.title(), "version": "1.0.0", "license": "MIT", **fields}


COMPOSE_CASES: list[tuple[str, list, str, list, Any]] = [
    # name, documents, base, overlays, expected (components, template) or error tuple
    ("core alone", [DOC_CORE], "core", [], (["core"], EMPTY)),
    ("ancestors come first", [DOC_CORE, DOC_BASIC], "basic", [], (["core", "basic"], BASIC_TEMPLATE)),
    ("documents may be registered in any order", [DOC_BASIC, DOC_CORE], "basic", [], (["core", "basic"], BASIC_TEMPLATE)),
    ("overlays replace entries whole", ALL_DOCS, "basic", ["heroic"], (["core", "basic", "heroic"], HEROIC_TEMPLATE)),
    ("an overlay brings its ancestors once", ALL_DOCS, "core", ["gritty"],
     (["core", "basic", "gritty"], {**BASIC_TEMPLATE, "resources": {"health": {"maximum": "5 + level", "minimum": "0"}}})),
    ("overlays apply in order", ALL_DOCS, "basic", ["heroic", "gritty"],
     (["core", "basic", "heroic", "gritty"], {**HEROIC_TEMPLATE, "resources": {**HEROIC_TEMPLATE["resources"], "health": {"maximum": "5 + level", "minimum": "0"}}})),
    ("a repeated overlay is included once", ALL_DOCS, "basic", ["heroic", "heroic"], (["core", "basic", "heroic"], HEROIC_TEMPLATE)),
    ("unknown base", ALL_DOCS, "missing", [], ("unknown_ruleset", None, "missing")),
    ("unknown overlay", ALL_DOCS, "basic", ["missing"], ("unknown_ruleset", None, "missing")),
    ("unknown parent", [doc("orphan", extends="ghost")], "orphan", [], ("unknown_ruleset", None, "ghost")),
    ("extends cycle", [doc("a", extends="b"), doc("b", extends="a")], "a", [], ("circular_dependency", None, "a")),
    ("extends cycle above the base", [doc("a", extends="b"), doc("b", extends="c"), doc("c", extends="b")], "a", [], ("circular_dependency", None, "b")),
    ("extends itself", [doc("a", extends="a")], "a", [], ("circular_dependency", None, "a")),
    ("duplicate id", [DOC_CORE, DOC_CORE], "core", [], ("invalid_definition", None, "core")),
    ("missing license", [{"id": "x", "name": "X", "version": "1"}], "x", [], ("invalid_definition", None, "x")),
    ("invalid id", [doc("Core")], "core", [], ("invalid_definition", None, "Core")),
    ("id with a dot", [doc("my.rules")], "core", [], ("invalid_definition", None, "my.rules")),
    ("id not a string", [{**DOC_CORE, "id": 5}], "core", [], ("invalid_definition", None, None)),
    ("unknown field", [doc("x", rules=[])], "x", [], ("invalid_definition", None, "x")),
    ("invalid extends", [doc("x", extends=5)], "x", [], ("invalid_definition", None, "x")),
    ("invalid template entry", [doc("x", stats={"hp": {"formula": "1d6"}})], "x", [], ("dice_not_allowed", 0, "hp")),
    ("documents are validated in listed order", [doc("x", stats={"s": {}}), doc("Y")], "x", [], ("invalid_definition", None, "s")),
]


def compose_vectors() -> dict[str, Any]:
    cases = []
    for name, documents, base, overlays, expected in COMPOSE_CASES:
        case: dict[str, Any] = {"name": name, "documents": documents, "base": base, "overlays": overlays}
        run = lambda: units.compose(documents, base, overlays)  # noqa: E731
        if isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            components, template = expected
            want = {"components": components, "template": template}
            got = run()
            assert got == want, f"{name}: reference gives {got}, expected {want}"
            case["result"] = want
        cases.append(case)
    return {
        "description": (
            "Register the documents in order, then compose base with overlays. Results give the component ids "
            "in order and the merged template in normalized form. See spec/rulesets.md."
        ),
        "cases": cases,
    }


CONFIG_CASES: list[tuple[str, dict, Any]] = [
    # name, inputs (explicit, environment, file), expected config or error tuple
    ("default", {}, {"ruleset": "core", "overlays": []}),
    ("environment", {"environment": "srd52"}, {"ruleset": "srd52", "overlays": []}),
    ("file", {"file": '{"ruleset": "basic", "overlays": ["heroic"]}'}, {"ruleset": "basic", "overlays": ["heroic"]}),
    ("explicit wins", {"explicit": {"ruleset": "basic"}, "environment": "srd52", "file": '{"ruleset": "x"}'}, {"ruleset": "basic", "overlays": []}),
    ("environment wins over the file", {"environment": "srd52", "file": '{"ruleset": "x"}'}, {"ruleset": "srd52", "overlays": []}),
    ("an empty environment value is unset", {"environment": "", "file": '{"ruleset": "basic"}'}, {"ruleset": "basic", "overlays": []}),
    ("later sources are not read", {"environment": "srd52", "file": "{"}, {"ruleset": "srd52", "overlays": []}),
    ("invalid explicit configuration", {"explicit": {"ruleset": "core", "extras": []}}, ("invalid_definition", None, "config")),
    ("explicit configuration without a ruleset", {"explicit": {"overlays": []}}, ("invalid_definition", None, "config")),
    ("invalid overlays", {"explicit": {"ruleset": "core", "overlays": "heroic"}}, ("invalid_definition", None, "config")),
    ("invalid environment value", {"environment": "Fifth Edition"}, ("invalid_definition", None, "config")),
    ("malformed file", {"file": "{"}, ("invalid_definition", None, "config")),
    ("file is not an object", {"file": "[]"}, ("invalid_definition", None, "config")),
]


def config_vectors() -> dict[str, Any]:
    cases = []
    for name, inputs, expected in CONFIG_CASES:
        case: dict[str, Any] = {"name": name, **inputs}
        run = lambda: units.resolve_config(inputs.get("explicit"), inputs.get("environment"), inputs.get("file"))  # noqa: E731
        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            got = run()
            assert got == expected, f"{name}: reference gives {got}, expected {expected}"
            case["result"] = expected
        cases.append(case)
    return {
        "description": (
            "Resolve the effective configuration from an explicit configuration, the TABLETOPSDK_RULESET value, "
            "and the text of tabletopsdk.json; each is absent if not given. See spec/rulesets.md."
        ),
        "cases": cases,
    }


def bundled_documents() -> list[dict[str, Any]]:
    folders = sorted(p for p in (ROOT / "rulesets").iterdir() if p.is_dir())
    return [json.loads((f / "ruleset.json").read_text(encoding="utf-8")) for f in folders]


BUNDLED_CASES: list[tuple[str, str, list, dict, Any]] = [
    # name, base, overlays, unit, expected (components, template, resolution)
    ("core is empty", "core", [], {"id": "u", "stats": {"a": {"base": 3}}},
     (["core"], EMPTY, {"stats": {"a": S(3)}, "resources": {}})),
]


def bundled_vectors() -> dict[str, Any]:
    documents = bundled_documents()
    assert [d["id"] for d in documents] == sorted(p.name for p in (ROOT / "rulesets").iterdir() if p.is_dir())
    cases = []
    for name, base, overlays, unit, expected in BUNDLED_CASES:
        composed = units.compose(documents, base, overlays)
        resolution = units.Unit(composed["template"], unit).resolve()
        components, template, want_resolution = expected
        got = {"components": composed["components"], "template": composed["template"], "resolution": resolution}
        want = {"components": components, "template": template, "resolution": want_resolution}
        assert got == want, f"{name}: reference gives {got}, expected {want}"
        cases.append({"name": name, "base": base, "overlays": overlays, "unit": unit, "result": want})
    return {
        "description": (
            "Load a composition from the default registry (the bundled rulesets), create a unit from its "
            "template, and resolve it. Pins each bundled ruleset. See spec/rulesets.md."
        ),
        "cases": cases,
    }

# ---------------------------------------------------------------------------


FILES = {
    "rng/xoshiro128starstar.json": xoshiro_vectors,
    "rng/int-between.json": int_between_vectors,
    "dice/parse.json": parse_vectors,
    "dice/evaluate.json": evaluate_vectors,
    "engine/modifiers.json": modifier_vectors,
    "engine/stats.json": stat_vectors,
    "engine/resources.json": resource_vectors,
    "engine/checks.json": check_vectors,
    "units/resolve.json": resolve_vectors,
    "units/operations.json": operation_vectors,
    "units/checks.json": unit_check_vectors,
    "rulesets/compose.json": compose_vectors,
    "rulesets/config.json": config_vectors,
    "rulesets/bundled.json": bundled_vectors,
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
