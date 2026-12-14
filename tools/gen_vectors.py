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
import characters_reference as characters  # noqa: E402
import engine_reference as eng  # noqa: E402
import spec_reference as ref  # noqa: E402
import srd52_reference as srd  # noqa: E402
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
    ("tag modifiers are ignored, even in a group", X, 10, [M("t", "tag", "advantage", group="g", priority=9), M("a", "add", "2", group="g")], None, (12, ["a"], [])),
    ("tag value must be a name", X, 10, [M("t", "tag", "1d4")], None, ("invalid_modifier", None, "t")),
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
    ("tag modifiers add tags and come first", {"name": "c", "roll": "1d20", "modifiers": [M("a", "add", "1", target="c"), M("adv", "tag", "advantage", target="c"), M("x", "tag", "zeal", target="#none")]}, 42, None),
    ("tags are a set", {"name": "c", "roll": "1d20", "tags": ["attack"], "modifiers": [M("b", "tag", "blessed", target="#attack"), M("a", "tag", "blessed", target="c")]}, 42, None),
    ("a suppressed tag modifier adds no tag", {"name": "c", "roll": "1d20", "modifiers": [M("t", "tag", "advantage", target="c", group="g"), M("a", "add", "2", target="c", group="g", priority=1)]}, 42, None),
    ("invalid tag value", {"name": "c", "roll": "1d20", "modifiers": [M("t", "tag", "Advantage", target="c")]}, 0, ("invalid_modifier", None, "t")),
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
    tagged = by_name["tag modifiers add tags and come first"]["result"]
    assert (tagged["tags"], tagged["applied"], tagged["total"]) == (["advantage"], ["adv", "a"], 16)
    assert by_name["tags are a set"]["result"]["tags"] == ["blessed"]
    suppressed = by_name["a suppressed tag modifier adds no tag"]["result"]
    assert (suppressed["tags"], suppressed["suppressed"], suppressed["total"]) == ([], ["t"], 17)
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
    expected_tags = {m["value"] for m in request.get("modifiers", []) if m["operation"] == "tag"}
    assert set(result["tags"]) <= expected_tags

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
    ("initial sets the starting amount", T(resources={"hp": {"maximum": "10", "initial": "level + 1"}}), U,
     {"stats": stats3(), "resources": {"hp": HP(3, 10)}}),
    ("initial is clamped", T(resources={"hp": {"maximum": "10", "minimum": "2", "initial": "0"}}), U,
     {"stats": stats3(), "resources": {"hp": HP(2, 10, 2)}}),
    ("a given current ignores initial", T(resources={"hp": {"maximum": "10", "initial": "0"}}), {"id": "u", "resources": {"hp": {"current": 7}}},
     {"stats": stats3(), "resources": {"hp": HP(7, 10)}}),
    ("dice in initial", T(resources={"hp": {"maximum": "10", "initial": "1d4"}}), U, ("dice_not_allowed", 0, "hp")),
    ("unknown variable in initial", T(resources={"hp": {"maximum": "10", "initial": "zz"}}), U, ("unknown_variable", 0, "hp")),
    ("unit resource entries have no initial", TEMPLATE, {"id": "u", "resources": {"hit_points": {"initial": "1"}}}, ("invalid_definition", None, "hit_points")),
    ("template action without check", T(actions={"hit": {"against": "ac"}}), U, ("invalid_definition", None, "hit")),
    ("template action unknown field", T(actions={"hit": {"check": {"roll": "1d20"}, "range": 5}}), U, ("invalid_definition", None, "hit")),
    ("template action invalid against", T(actions={"hit": {"check": {"roll": "1d20"}, "against": "AC"}}), U, ("invalid_definition", None, "hit")),
    ("template action invalid when", T(actions={"hit": {"check": {"roll": "1d20"}, "damage": [{"type": "fire", "roll": "1", "when": "On Hit"}]}}), U, ("invalid_definition", None, "hit")),
    ("template action part type with a dot", T(actions={"hit": {"check": {"roll": "1d20"}, "damage": [{"type": "a.b", "roll": "1"}]}}), U, ("invalid_definition", None, "hit")),
    ("template action part without type", T(actions={"hit": {"check": {"roll": "1d20"}, "damage": [{"roll": "1"}]}}), U, ("invalid_definition", None, "hit")),
    ("template action check roll does not parse", T(actions={"hit": {"check": {"roll": "1d20 +"}, "damage": [{"type": "fire", "roll": "1 +"}]}}), U, ("unexpected_end", 6, "hit")),
    ("template action part roll does not parse", T(actions={"hit": {"check": {"roll": "1d20"}, "damage": [{"type": "fire", "roll": "1 +"}]}}), U, ("unexpected_end", 3, "hit")),
    ("template action with a null save", T(actions={"hit": {"save": None}}), U, ("invalid_definition", None, "hit")),
    ("template action with both check and save", T(actions={"hit": {"check": {"roll": "1d20"}, "save": {"check": "s", "dc": "10"}}}), U, ("invalid_definition", None, "hit")),
    ("save action with against", T(actions={"hit": {"save": {"check": "s", "dc": "10"}, "against": "ac"}}), U, ("invalid_definition", None, "hit")),
    ("save without a dc", T(actions={"hit": {"save": {"check": "s"}}}), U, ("invalid_definition", None, "hit")),
    ("save check not a name", T(actions={"hit": {"save": {"check": "Save", "dc": "10"}}}), U, ("invalid_definition", None, "hit")),
    ("on_success without a save", T(actions={"hit": {"check": {"roll": "1d20"}, "on_success": "half"}}), U, ("invalid_definition", None, "hit")),
    ("unknown on_success", T(actions={"hit": {"save": {"check": "s", "dc": "10"}, "on_success": "quarter"}}), U, ("invalid_definition", None, "hit")),
    ("action conditions not names", T(actions={"hit": {"check": {"roll": "1d20"}, "conditions": ["Dazed"]}}), U, ("invalid_definition", None, "hit")),
    ("dice in a dc", T(actions={"hit": {"save": {"check": "s", "dc": "10 + 1d4"}}}), U, ("dice_not_allowed", 5, "hit")),
    ("a dc that does not parse", T(actions={"hit": {"save": {"check": "s", "dc": "10 +"}}}), U, ("unexpected_end", 4, "hit")),
    ("template checks before actions", T(checks={"c": {}}, actions={"a": {}}), U, ("invalid_definition", None, "c")),
    ("damage entry names an unknown resource", T(damage={"resource": "health"}), U, ("invalid_definition", None, "damage")),
    ("damage entry names an unknown buffer", T(damage={"resource": "hit_points", "buffers": ["shield"]}), U, ("invalid_definition", None, "damage")),
    ("damage entry unknown field", T(damage={"resource": "hit_points", "order": []}), U, ("invalid_definition", None, "damage")),
    ("actions before the damage entry", T(actions={"a": {}}, damage={}), U, ("invalid_definition", None, "a")),
    ("unit action invalid", TEMPLATE, {"id": "u", "actions": {"kick": {"check": {}}}}, ("invalid_definition", None, "kick")),
    ("unit actions before modifiers", TEMPLATE, {"id": "u", "actions": {"kick": {}}, "modifiers": [M("Bad", "add", "1")]}, ("invalid_definition", None, "kick")),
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
    base = {"id": "u", "name": "", "tags": [], "stats": {}, "resources": resources, "actions": {}, "modifiers": modifiers or [], "conditions": []}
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
EMPTY = {"stats": {}, "resources": {}, "checks": {}, "actions": {}, "conditions": {}, "damage": None}
BASIC_TEMPLATE = {
    "stats": {"level": {"base": 1}, "might": {"base": 10, "tags": ["ability"]}},
    "resources": {"health": {"maximum": "10 + level", "minimum": "0"}},
    "checks": {"test": {"roll": "1d20 + might / 2", "tags": [], "comparator": "at_least"}},
    "actions": {},
    "conditions": {},
    "damage": None,
}
HEROIC_TEMPLATE = {
    "stats": {"level": {"base": 1}, "might": {"base": 14}},
    "resources": {"health": {"maximum": "10 + level", "minimum": "0"}, "luck": {"maximum": "3", "minimum": "0"}},
    "checks": {"test": {"roll": "2d20kh1 + might / 2", "tags": ["heroic"], "comparator": "at_least"}},
    "actions": {},
    "conditions": {},
    "damage": None,
}
ALL_DOCS = [DOC_CORE, DOC_BASIC, DOC_HEROIC, DOC_GRITTY]
BITE = {"check": {"roll": "1d20 + 4", "tags": ["attack"]}, "against": "defense", "damage": [{"type": "piercing", "roll": "1d4 + 2"}]}
BITE_NORMAL = {"check": {"roll": "1d20 + 4", "tags": ["attack"], "comparator": "at_least"}, "against": "defense",
               "damage": [{"type": "piercing", "roll": "1d4 + 2", "tags": []}]}
BEASTS_UNITS = {"rat": {"name": "Rat"}, "wolf": {"name": "Wolf", "tags": ["beast"]}}
DOC_BEASTS = {
    "id": "beasts", "name": "Beasts", "version": "1.0.0", "license": "MIT", "extends": "core",
    "stats": {"defense": {"base": 10}},
    "resources": {"health": {"maximum": "10"}, "shield": {"maximum": "5", "initial": "0"}},
    "actions": {"bite": BITE},
    "damage": {"resource": "health", "buffers": ["shield"]},
    "units": BEASTS_UNITS,
}
DOC_MORE_BEASTS = {
    "id": "more_beasts", "name": "More beasts", "version": "1.0.0", "license": "MIT",
    "actions": {"bite": {**BITE, "damage": [{"type": "piercing", "roll": "1d6", "when": "critical_hit"}]}},
    "damage": {"resource": "health"},
    "units": {"rat": {"name": "Big Rat"}},
}
BEASTS_TEMPLATE = {
    "stats": {"defense": {"base": 10}},
    "resources": {"health": {"maximum": "10", "minimum": "0"}, "shield": {"maximum": "5", "minimum": "0", "initial": "0"}},
    "checks": {},
    "actions": {"bite": {**BITE_NORMAL, "damage": [{"type": "piercing", "roll": "1d6", "tags": [], "when": "critical_hit"}]}},
    "conditions": {},
    "damage": {"resource": "health", "buffers": []},
}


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
    ("units, actions, and damage merge", [DOC_CORE, DOC_BEASTS, DOC_MORE_BEASTS], "beasts", ["more_beasts"],
     (["core", "beasts", "more_beasts"], BEASTS_TEMPLATE, {"rat": {"name": "Big Rat"}, "wolf": {"name": "Wolf", "tags": ["beast"]}})),
    ("a later null damage entry keeps the earlier one", [DOC_CORE, DOC_BEASTS, doc("plain", damage=None)], "beasts", ["plain"],
     (["core", "beasts", "plain"], {**BEASTS_TEMPLATE, "actions": {"bite": BITE_NORMAL},
                                   "damage": {"resource": "health", "buffers": ["shield"]}}, BEASTS_UNITS)),
    ("a composed damage entry must name its resources", [DOC_CORE, DOC_MORE_BEASTS], "core", ["more_beasts"], ("invalid_definition", None, "damage")),
    ("conditions merge and may include inherited ones",
     [DOC_CORE, doc("cond_base", extends="core", conditions={"dazed": {"tags": ["slow"]}, "prone": {}}),
      doc("cond_more", conditions={"dazed": {"tags": ["dizzy"]}, "stunned": {"includes": ["dazed", "prone"]}})],
     "cond_base", ["cond_more"],
     (["core", "cond_base", "cond_more"],
      {**EMPTY, "conditions": {
          "dazed": {"modifiers": [], "incoming": [], "tags": ["dizzy"], "includes": [], "blocked_by": []},
          "prone": {"modifiers": [], "incoming": [], "tags": [], "includes": [], "blocked_by": []},
          "stunned": {"modifiers": [], "incoming": [], "tags": [], "includes": ["dazed", "prone"], "blocked_by": []}}})),
    ("a composed include must be defined", [DOC_CORE, doc("cond_more", conditions={"stunned": {"includes": ["dazed"]}})],
     "core", ["cond_more"], ("unknown_condition", None, "dazed")),
    ("unit data with an id", [doc("x", units={"rat": {"id": "rat"}})], "x", [], ("invalid_definition", None, "x")),
    ("unit key not a name", [doc("x", units={"Rat": {}})], "x", [], ("invalid_definition", None, "x")),
    ("unit data not an object", [doc("x", units={"rat": []})], "x", [], ("invalid_definition", None, "x")),
    ("unit data is not validated in documents", [doc("x", units={"rat": {"stats": {"a": {}}}})], "x", [], (["x"], EMPTY, {"rat": {"stats": {"a": {}}}})),
]


def compose_vectors() -> dict[str, Any]:
    cases = []
    for name, documents, base, overlays, expected in COMPOSE_CASES:
        case: dict[str, Any] = {"name": name, "documents": documents, "base": base, "overlays": overlays}
        run = lambda: units.compose(documents, base, overlays)  # noqa: E731
        if isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            components, template, *rest = expected
            want = {"components": components, "template": template, "units": rest[0] if rest else {}}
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
            "Resolve the effective configuration from an explicit configuration, the STONESONG_SDK_RULESET value, "
            "and the text of stonesong-sdk.json; each is absent if not given. See spec/rulesets.md."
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
        assert composed["units"] == {}, "update BUNDLED_CASES when bundled rulesets gain units"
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
# dice/transforms.json (spec/expressions.md, "Dice transforms")
# ---------------------------------------------------------------------------

TRANSFORM_CASES: list[tuple[str, str, dict, Any]] = [
    # name, expression, transform, expected text or error tuple
    ("scale one term", "1d6 + 2", {"scale": 2}, "(2d6 + 2)"),
    ("scale keeps selectors", "2d20kh1", {"scale": 2}, "4d20kh1"),
    ("scale every term", "1d8 + 2d6 + str", {"scale": 3}, "((3d8 + 6d6) + str)"),
    ("scale inside functions", "max(1d4, 2) * 1d6", {"scale": 2}, "(max(2d4, 2) * 2d6)"),
    ("scale by one gives the canonical form", "d% + 1", {"scale": 1}, "(1d100 + 1)"),
    ("scale without dice", "2 + 3", {"scale": 2}, "(2 + 3)"),
    ("scaled count beyond the limit", "1 + 600d6", {"scale": 2}, ("dice_count_out_of_range", 5, None)),
    ("scale factor zero", "1d6", {"scale": 0}, ("invalid_range", None, None)),
    ("scale input does not parse", "1d6 +", {"scale": 2}, ("unexpected_end", 5, None)),
    ("replace the first term", "1d20 + 5", {"replace": [0, "2d20kh1"]}, "(2d20kh1 + 5)"),
    ("replace a later term", "1d20 + 1d20", {"replace": [1, "2d20kl1"]}, "(1d20 + 2d20kl1)"),
    ("replace uses evaluation order", "max(1d4, 1d6) + 1d8", {"replace": [1, "1d12"]}, "(max(1d4, 1d12) + 1d8)"),
    ("replace index out of range", "1d20 + 1", {"replace": [1, "2d20kh1"]}, ("invalid_range", None, None)),
    ("replace negative index", "1d20", {"replace": [-1, "2d20kh1"]}, ("invalid_range", None, None)),
    ("replace with more than a term", "1d20", {"replace": [0, "2d20kh1 + 1"]}, ("invalid_range", None, None)),
    ("replace with an invalid term", "1d20", {"replace": [0, "2d20kh3"]}, ("invalid_range", None, None)),
]


def transform_vectors() -> dict[str, Any]:
    cases = []
    for name, expression, transform, expected in TRANSFORM_CASES:
        case: dict[str, Any] = {"name": name, "expression": expression, "transform": transform}
        if "scale" in transform:
            run = lambda: eng.scale_dice(expression, transform["scale"])  # noqa: E731
        else:
            run = lambda: eng.replace_dice(expression, *transform["replace"])  # noqa: E731
        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            got = run()
            assert got == expected, f"{name}: reference gives {got}, expected {expected}"
            case["result"] = expected
        cases.append(case)
    return {
        "description": (
            "Apply a dice transform to an expression: {\"scale\": factor} is scale_dice(factor); "
            "{\"replace\": [index, term]} is replace_dice(index, term). Results give the canonical text. "
            "See spec/expressions.md."
        ),
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# engine/damage.json (spec/engine.md, "Damage")
# ---------------------------------------------------------------------------

SLASH = {"type": "slashing", "roll": "1d6 + 2", "tags": ["weapon"]}
FIRE = {"type": "fire", "roll": "1d4"}
DAMAGE_CASES: list[tuple[str, dict, int, Any]] = [
    # name, request, seed, expected error tuple or None (result from the reference, checked below)
    ("one part", {"name": "scimitar", "parts": [SLASH]}, 42, None),
    ("parts roll in order from one generator", {"name": "scimitar", "parts": [SLASH, FIRE]}, 42, None),
    ("modifiers match damage types", {"name": "s", "parts": [SLASH, FIRE], "modifiers": [M("hot", "add", "3", target="damage.fire")]}, 42, None),
    ("modifiers match part tags", {"name": "s", "parts": [SLASH, FIRE], "modifiers": [M("rage", "add", "2", target="#weapon")]}, 42, None),
    ("modifiers match request tags", {"name": "s", "tags": ["critical_hit"], "parts": [SLASH, FIRE], "modifiers": [M("c", "add", "1", target="#critical_hit")]}, 42, None),
    ("added dice join the part's roll", {"name": "s", "parts": [SLASH], "modifiers": [M("smite", "add", "2d8", target="#weapon")]}, 42, None),
    ("set replaces a part's roll", {"name": "s", "parts": [SLASH], "modifiers": [M("max", "set", "8", target="damage.slashing")]}, 42, None),
    ("amounts are never negative", {"name": "s", "parts": [FIRE, SLASH], "modifiers": [M("weak", "add", "-10", target="damage.fire")]}, 42, None),
    ("phases after the roll", {"name": "s", "parts": [{"type": "cold", "roll": "10"}], "modifiers": [M("m", "multiply", "3", target="damage.cold"), M("d", "divide", "4", target="damage.cold")]}, 0, None),
    ("tag modifiers add tags", {"name": "s", "tags": ["a"], "parts": [FIRE], "modifiers": [M("t", "tag", "brutal", target="damage.fire")]}, 42, None),
    ("variables", {"name": "s", "parts": [{"type": "fire", "roll": "1d4 + level"}], "variables": {"level": 3}}, 42, None),
    ("empty parts", {"name": "s", "parts": []}, 0, ("invalid_definition", None, "s")),
    ("part type not a name", {"name": "s", "parts": [{"type": "Fire", "roll": "1"}]}, 0, ("invalid_definition", None, "s")),
    ("part unknown field", {"name": "s", "parts": [{"type": "fire", "roll": "1", "when": "x"}]}, 0, ("invalid_definition", None, "s")),
    ("part type with a dot", {"name": "s", "parts": [{"type": "fire.magic", "roll": "1"}]}, 0, ("invalid_definition", None, "s")),
    ("part without roll", {"name": "s", "parts": [{"type": "fire"}]}, 0, ("invalid_definition", None, "s")),
    ("unknown field", {"name": "s", "parts": [FIRE], "critical": True}, 0, ("invalid_definition", None, "s")),
    ("invalid name", {"name": "S", "parts": [FIRE]}, 0, ("invalid_definition", None, None)),
    ("part roll does not parse", {"name": "s", "parts": [FIRE, {"type": "cold", "roll": "1d6 +"}]}, 0, ("unexpected_end", 5, "s")),
    ("invalid variable", {"name": "s", "parts": [FIRE], "variables": {"x": "1"}}, 0, ("invalid_variable", None, "s")),
    ("unknown variable in a part", {"name": "s", "parts": [{"type": "fire", "roll": "1d4 + str"}]}, 0, ("unknown_variable", 7, "s")),
    ("dice in a multiply", {"name": "s", "parts": [FIRE], "modifiers": [M("m", "multiply", "1d2", target="damage.fire")]}, 0, ("dice_not_allowed", 0, "m")),
    ("total outside the safe range", {"name": "s", "parts": [{"type": "fire", "roll": str(MAX_SAFE)}, {"type": "cold", "roll": "1"}]}, 0, ("overflow", None, "s")),
]


def damage_vectors() -> dict[str, Any]:
    cases = []
    for name, request, seed, expected in DAMAGE_CASES:
        case: dict[str, Any] = {"name": name, "request": request, "seed": seed}
        run = lambda: eng.resolve_damage(request, ref.Xoshiro128StarStar(seed))  # noqa: E731
        if expected is not None:
            case["error"] = expect_error(run, expected, name)
        else:
            result = run()
            assert result["total"] == sum(p["amount"] for p in result["parts"])
            for part in result["parts"]:
                assert part["roll"]["expression"] == part["expression"] and part["amount"] >= 0
            case["result"] = result
        cases.append(case)
    by = {c["name"]: c["result"] for c in cases if "result" in c}
    one, two = by["one part"], by["parts roll in order from one generator"]
    assert two["parts"][0] == one["parts"][0]  # the first part is unaffected by the second
    base_fire = two["parts"][1]["amount"]
    assert [p["amount"] for p in by["modifiers match damage types"]["parts"]] == [one["total"], base_fire + 3]
    assert [p["amount"] for p in by["modifiers match part tags"]["parts"]] == [one["total"] + 2, base_fire]
    assert [p["amount"] for p in by["modifiers match request tags"]["parts"]] == [one["total"] + 1, base_fire + 1]
    assert by["added dice join the part's roll"]["parts"][0]["expression"] == "(1d6 + 2) + (2d8)"
    assert by["set replaces a part's roll"]["total"] == 8
    weak = by["amounts are never negative"]
    assert weak["parts"][0]["amount"] == 0 and weak["parts"][0]["roll"]["total"] < 0
    assert by["phases after the roll"]["total"] == 7  # 10 * 3 / 4
    assert by["tag modifiers add tags"]["tags"] == ["a", "brutal"]
    return {
        "description": (
            "Resolve a damage request with the default damage pipeline and a fresh Xoshiro128StarStar generator "
            "from seed. Results give the full damage result. See spec/engine.md."
        ),
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# units/actions.json and units/damage.json (spec/units.md)
# ---------------------------------------------------------------------------

COMBAT_TEMPLATE = {
    "stats": {
        "ability.str": {"base": 14},
        "ability.str_mod": {"formula": "(ability.str - 10) / 2"},
        "proficiency": {"base": 2},
        "armor_class": {"base": 12},
        "hit_point_maximum": {"base": 20},
        "save_bonus": {"base": 1},
    },
    "resources": {
        "hit_points": {"maximum": "hit_point_maximum"},
        "temporary_hit_points": {"maximum": "1000", "initial": "0"},
    },
    "checks": {"save.con": {"roll": "1d20 + save_bonus", "tags": ["saving_throw"]}},
    "actions": {
        "strike": {
            "check": {"roll": "1d20 + ability.str_mod + proficiency", "tags": ["attack", "melee"]},
            "against": "armor_class",
            "damage": [
                {"type": "slashing", "roll": "1d6 + ability.str_mod", "tags": ["weapon"]},
                {"type": "fire", "roll": "1d4", "when": "flaming"},
            ],
        },
        "shove": {"check": {"roll": "1d20 + ability.str_mod"}, "against": "armor_class"},
        "bolt": {"check": {"roll": "1d20"}, "damage": [{"type": "force", "roll": "2d4"}]},
        "gaze": {"check": {"roll": "1d20"}, "against": "willpower", "damage": [{"type": "psychic", "roll": "1"}]},
        "breath": {"save": {"check": "save.con", "dc": "10 + proficiency"}, "on_success": "half",
                   "damage": [{"type": "cold", "roll": "4d6"}, {"type": "acid", "roll": "3"}]},
        "freeze": {"save": {"check": "save.con", "dc": "10 + proficiency"}, "damage": [{"type": "cold", "roll": "2d6"}]},
        "glare": {"save": {"check": "save.con", "dc": "10 + proficiency"}, "conditions": ["dazed"]},
        "sting": {"check": {"roll": "1d20 + ability.str_mod + proficiency", "tags": ["attack", "melee"]}, "against": "armor_class",
                  "damage": [{"type": "piercing", "roll": "1"}], "conditions": ["sleepy", "dazed"]},
        "curse": {"save": {"check": "save.wis", "dc": "12"}, "conditions": ["dazed"]},
        "hex": {"check": {"roll": "1d20"}, "conditions": ["missing"]},
        "bad_dc": {"save": {"check": "save.con", "dc": "nope"}},
    },
    "conditions": {
        "dazed": {"modifiers": [M("dazed.armor", "add", "-2", target="armor_class"), M("dazed.slow", "add", "-3", target="#saving_throw")],
                  "incoming": [M("dazed.exposed", "add", "5", target="#attack")], "blocked_by": ["steady"]},
        "sleepy": {"includes": ["dazed"], "tags": ["drowsy"]},
        "marked": {"incoming": [M("marked.attack", "add", "1", target="#attack"), M("marked.save", "add", "50", target="save.con")]},
        "warded": {"tags": ["steady"], "modifiers": [M("warded.soak", "add", "-1", target="#damage_taken")]},
    },
    "damage": {"resource": "hit_points", "buffers": ["temporary_hit_points"]},
}
A = {"id": "actor"}
TGT = {"id": "target"}

ACTION_CASES: list[tuple[str, dict, dict, dict, int, Any]] = [
    # name, actor, target, call, seed, expected error tuple or None (result from the reference, checked below)
    ("a hit deals damage", A, TGT, {"name": "strike"}, 42, None),
    ("a miss deals none", A, TGT, {"name": "strike"}, 0, None),
    ("without a target number damage is always dealt", A, TGT, {"name": "bolt"}, 0, None),
    ("an action without damage", A, TGT, {"name": "shove"}, 42, None),
    ("a conditional part needs its tag", A, TGT, {"name": "strike", "modifiers": [M("fl", "tag", "flaming", target="strike")]}, 42, None),
    ("target tags become vs tags", A, {"id": "target", "tags": ["undead"]},
     {"name": "strike", "modifiers": [M("holy", "add", "10", target="#vs.undead")]}, 0, None),
    ("vs modifiers need the target tag", A, TGT, {"name": "strike", "modifiers": [M("holy", "add", "10", target="#vs.undead")]}, 0, None),
    ("the actor's modifiers reach damage", {"id": "actor", "modifiers": [M("rage", "add", "2", target="#weapon")]}, TGT, {"name": "strike"}, 42, None),
    ("the target's modifiers reduce damage taken", A, {"id": "target", "modifiers": [M("tough", "add", "-3", target="#damage_taken")]}, {"name": "strike"}, 42, None),
    ("temporary hit points absorb damage first", A, {"id": "target", "resources": {"temporary_hit_points": {"current": 3}}}, {"name": "strike"}, 42, None),
    ("the target's stats give the target number", A, {"id": "target", "stats": {"armor_class": {"base": 30}}}, {"name": "strike"}, 42, None),
    ("unit actions replace template actions", {"id": "actor", "actions": {"strike": {"check": {"roll": "20"}, "damage": [{"type": "cold", "roll": "5"}]}}},
     TGT, {"name": "strike"}, 0, None),
    ("call variables replace stats", A, TGT, {"name": "shove", "variables": {"ability.str_mod": 100}}, 0, None),
    ("unknown action", A, TGT, {"name": "fly"}, 0, ("unknown_action", None, "fly")),
    ("target without the against stat", A, TGT, {"name": "gaze"}, 0, ("unknown_variable", None, "gaze")),
    ("the actor is resolved before the target", {"id": "actor", "modifiers": [M("bad", "add", "x", target="proficiency")]},
     {"id": "target", "modifiers": [M("worse", "add", "y", target="armor_class")]}, {"name": "strike"}, 0, ("unknown_variable", 0, "bad")),
    ("a failed save takes full damage", A, TGT, {"name": "breath"}, 0, None),
    ("a successful save takes half damage", A, TGT, {"name": "breath"}, 42, None),
    ("a successful save takes no damage by default", A, TGT, {"name": "freeze"}, 42, None),
    ("a failed save without on_success takes full damage", A, TGT, {"name": "freeze"}, 0, None),
    ("the dc uses the actor's stats", {"id": "actor", "stats": {"proficiency": {"base": 20}}}, TGT, {"name": "breath"}, 42, None),
    ("call variables reach the dc", A, TGT, {"name": "breath", "variables": {"proficiency": 0}}, 0, None),
    ("the target's modifiers apply to its save", A, {"id": "target", "modifiers": [M("grit", "add", "10", target="save.con")]}, {"name": "freeze"}, 0, None),
    ("call modifiers apply to the save", A, TGT, {"name": "freeze", "modifiers": [M("luck", "add", "10", target="#saving_throw")]}, 0, None),
    ("actor tags become vs tags on the save", {"id": "actor", "tags": ["dragon"]}, TGT,
     {"name": "freeze", "modifiers": [M("ward", "add", "10", target="#vs.dragon")]}, 0, None),
    ("the actor's condition tags become vs tags on the save", {"id": "actor", "conditions": ["sleepy"]}, TGT,
     {"name": "freeze", "modifiers": [M("ward", "add", "10", target="#vs.drowsy")]}, 0, None),
    ("a failed save adds conditions", A, TGT, {"name": "glare"}, 0, None),
    ("a successful save adds none", A, TGT, {"name": "glare"}, 42, None),
    ("an attack that lands adds conditions", A, TGT, {"name": "sting"}, 42, None),
    ("an attack that misses adds none", A, TGT, {"name": "sting"}, 0, None),
    ("blocked conditions are not added", A, {"id": "target", "tags": ["steady"]}, {"name": "sting"}, 42, None),
    ("conditions already present are not listed", A, {"id": "target", "conditions": ["dazed"]}, {"name": "sting"}, 42, None),
    ("incoming modifiers apply to attacks against the unit", A, {"id": "target", "conditions": ["dazed"]}, {"name": "strike"}, 0, None),
    ("incoming modifiers do not apply to saves", A, {"id": "target", "conditions": ["marked"]}, {"name": "freeze"}, 0, None),
    ("the target's condition tags become vs tags", A, {"id": "target", "conditions": ["sleepy"]},
     {"name": "strike", "modifiers": [M("prey", "add", "1", target="#vs.drowsy"), M("prey2", "add", "1", target="#vs.condition.dazed")]}, 0, None),
    ("a save the target cannot make", A, TGT, {"name": "curse"}, 0, ("unknown_check", None, "save.wis")),
    ("a condition the target's template lacks", A, TGT, {"name": "hex"}, 0, ("unknown_condition", None, "missing")),
    ("a dc that cannot be evaluated", A, TGT, {"name": "bad_dc"}, 0, ("unknown_variable", 0, "bad_dc")),
]


def action_vectors() -> dict[str, Any]:
    cases = []
    for name, actor, target, call, seed, expected in ACTION_CASES:
        case: dict[str, Any] = {"name": name, "actor": actor, "target": target, "act": call, "seed": seed}

        def run(actor: dict = actor, target: dict = target, call: dict = call, seed: int = seed) -> dict[str, Any]:
            a, t = units.Unit(COMBAT_TEMPLATE, actor), units.Unit(COMBAT_TEMPLATE, target)
            result = a.act(call["name"], t, seed, call.get("modifiers"), call.get("variables"))
            return {**result, "target_resources": t.resolve()["resources"]}

        if expected is not None:
            case["error"] = expect_error(run, expected, name)
        else:
            result = run()
            assert (result["damage"] is None) == (result["intake"] is None)
            halved = "save" in COMBAT_TEMPLATE["actions"][call["name"]] and result["check"]["success"] is True
            if result["intake"] is not None:
                assert [i["amount"] for i in result["intake"]["instances"]] == [
                    p["amount"] // 2 if halved else p["amount"] for p in result["damage"]["parts"]]
            case["result"] = result
        cases.append(case)
    by = {c["name"]: c["result"] for c in cases if "result" in c}
    hit = by["a hit deals damage"]
    assert (hit["check"]["total"], hit["check"]["target_number"], hit["check"]["success"]) == (19, 12, True)  # 15 + 2 + 2
    assert [p["type"] for p in hit["damage"]["parts"]] == ["slashing"]
    assert hit["target_resources"]["hit_points"]["current"] == 20 - hit["damage"]["total"]
    assert by["a miss deals none"]["check"]["success"] is False and by["a miss deals none"]["damage"] is None
    assert by["without a target number damage is always dealt"]["check"]["success"] is None
    assert by["an action without damage"]["damage"] is None and by["an action without damage"]["check"]["success"]
    flaming = by["a conditional part needs its tag"]
    assert [p["type"] for p in flaming["damage"]["parts"]] == ["slashing", "fire"] and flaming["damage"]["tags"] == ["flaming"]
    assert flaming["damage"]["parts"][0] == hit["damage"]["parts"][0]
    assert by["target tags become vs tags"]["check"]["applied"] == ["holy"] and by["target tags become vs tags"]["check"]["success"]
    assert by["vs modifiers need the target tag"]["check"]["applied"] == [] and by["vs modifiers need the target tag"]["damage"] is None
    assert by["the actor's modifiers reach damage"]["damage"]["total"] == hit["damage"]["total"] + 2
    tough = by["the target's modifiers reduce damage taken"]["intake"]
    assert tough["total"] == max(0, hit["damage"]["total"] - 3)
    temp = by["temporary hit points absorb damage first"]
    assert [c["resource"] for c in temp["intake"]["changes"]] == ["temporary_hit_points", "hit_points"]
    assert temp["target_resources"]["hit_points"]["current"] == 20 - (hit["damage"]["total"] - 3)
    assert by["the target's stats give the target number"]["check"]["success"] is False
    own = by["unit actions replace template actions"]
    assert (own["check"]["total"], own["damage"]["total"], own["target_resources"]["hit_points"]["current"]) == (20, 5, 15)
    assert by["call variables replace stats"]["check"]["total"] == 106  # 1d20 (6) + 100
    # Saves: the target rolls 1d20 + 1 against 10 + proficiency (12); seed 0 rolls 6, seed 42 rolls 15.
    fail, half = by["a failed save takes full damage"], by["a successful save takes half damage"]
    assert (fail["check"]["name"], fail["check"]["total"], fail["check"]["target_number"], fail["check"]["success"]) == ("save.con", 7, 12, False)
    assert (half["check"]["total"], half["check"]["success"]) == (16, True)
    assert [i["amount"] for i in half["intake"]["instances"]] == [half["damage"]["parts"][0]["amount"] // 2, 1]  # acid 3 halves to 1
    assert half["target_resources"]["hit_points"]["current"] == 20 - half["intake"]["total"]
    assert fail["intake"]["instances"][1]["amount"] == 3 and fail["conditions"] == []
    assert by["a successful save takes no damage by default"]["damage"] is None
    assert by["a failed save without on_success takes full damage"]["damage"] is not None
    assert by["the dc uses the actor's stats"]["check"]["target_number"] == 30
    assert by["call variables reach the dc"]["check"]["target_number"] == 10
    for case in ("the target's modifiers apply to its save", "call modifiers apply to the save", "actor tags become vs tags on the save"):
        assert by[case]["check"]["total"] == 17 and by[case]["check"]["success"] is True and by[case]["damage"] is None, case
    assert by["actor tags become vs tags on the save"]["check"]["applied"] == ["ward"]
    assert by["the actor's condition tags become vs tags on the save"]["check"]["applied"] == ["ward"]
    assert by["a failed save adds conditions"]["conditions"] == ["dazed"] and by["a successful save adds none"]["conditions"] == []
    assert by["an attack that lands adds conditions"]["conditions"] == ["dazed", "sleepy"]
    assert by["an attack that misses adds none"]["conditions"] == []
    assert by["blocked conditions are not added"]["conditions"] == ["sleepy"]  # dazed is blocked, sleepy (which includes it) is not
    assert by["conditions already present are not listed"]["conditions"] == ["sleepy"]
    exposed = by["incoming modifiers apply to attacks against the unit"]["check"]
    assert (exposed["total"], exposed["target_number"], exposed["applied"], exposed["success"]) == (15, 10, ["dazed.exposed"], True)  # 6 + 4 + 5 vs 12 - 2
    marked = by["incoming modifiers do not apply to saves"]["check"]
    assert marked["applied"] == [] and marked["success"] is False
    prey = by["the target's condition tags become vs tags"]["check"]
    assert prey["applied"] == ["dazed.exposed", "prey", "prey2"] and prey["total"] == 17
    return {
        "description": (
            "Create an actor and a target from the template below, then call actor.act(name, target, modifiers?, "
            "variables?) with a fresh Xoshiro128StarStar generator from seed. Results give the action result "
            "({check, damage, intake, conditions}) and target_resources, the target's resolved resources afterwards. "
            "See spec/units.md."
        ),
        "template": COMBAT_TEMPLATE,
        "cases": cases,
    }


CONDITION_CASES: list[tuple[str, Any, dict, list, Any]] = [
    # name, template (None: the file's), unit, operations, expected (results, final unit conditions) or error tuple
    ("adding and removing", None, TGT,
     [{"op": "add_condition", "name": "dazed"}, {"op": "add_condition", "name": "dazed"}, {"op": "active_conditions"},
      {"op": "effective_tags"}, {"op": "remove_condition", "name": "dazed"}, {"op": "remove_condition", "name": "dazed"},
      {"op": "active_conditions"}],
     ([True, False, ["dazed"], ["condition.dazed"], True, False, []], [])),
    ("included conditions are active and tagged", None, {"id": "target", "tags": ["brave"]},
     [{"op": "add_condition", "name": "sleepy"}, {"op": "active_conditions"}, {"op": "effective_tags"},
      {"op": "remove_condition", "name": "dazed"}],
     ([True, ["dazed", "sleepy"], ["brave", "condition.dazed", "condition.sleepy", "drowsy"], False], ["sleepy"])),
    ("a condition counts once however it is reached", None, TGT,
     [{"op": "add_condition", "name": "dazed"}, {"op": "add_condition", "name": "sleepy"}, {"op": "variables"}],
     ([True, True, {"ability.str": 14, "ability.str_mod": 2, "armor_class": 10, "hit_point_maximum": 20, "proficiency": 2, "save_bonus": 1}],
      ["dazed", "sleepy"])),
    ("condition modifiers apply to checks", None, TGT,
     [{"op": "check", "check": "save.con", "seed": 42}, {"op": "add_condition", "name": "dazed"}, {"op": "check", "check": "save.con", "seed": 42}],
     None),
    ("blocked by the unit's own tags", None, {"id": "target", "tags": ["steady"]}, [{"op": "add_condition", "name": "dazed"}], ([False], [])),
    ("blocked by another condition's tags", None, TGT,
     [{"op": "add_condition", "name": "warded"}, {"op": "add_condition", "name": "dazed"}, {"op": "effective_tags"}],
     ([True, False, ["condition.warded", "steady"]], ["warded"])),
    ("conditions given in unit data, duplicates dropped", None, {"id": "target", "conditions": ["sleepy", "marked", "sleepy"]},
     [{"op": "active_conditions"}], ([["dazed", "marked", "sleepy"]], ["sleepy", "marked"])),
    ("a blocked condition given in unit data is kept", None, {"id": "target", "tags": ["steady"], "conditions": ["dazed"]},
     [{"op": "active_conditions"}], ([["dazed"]], ["dazed"])),
    ("unknown condition in unit data", None, {"id": "target", "conditions": ["cursed"]}, [], ("unknown_condition", None, "cursed")),
    ("unit conditions not names", None, {"id": "target", "conditions": ["Dazed"]}, [], ("invalid_definition", None, "target")),
    ("adding an unknown condition", None, TGT, [{"op": "add_condition", "name": "cursed"}], ("unknown_condition", None, "cursed")),
    ("an include the template lacks", {"conditions": {"a": {"includes": ["b"]}}}, TGT, [], ("unknown_condition", None, "b")),
    ("circular includes", {"conditions": {"b": {"includes": ["a"]}, "a": {"includes": ["c"]}, "c": {"includes": ["b"]}}}, TGT, [],
     ("circular_dependency", None, "a")),
    ("a condition that includes itself", {"conditions": {"z": {}, "y": {"includes": ["y"]}}}, TGT, [], ("circular_dependency", None, "y")),
    ("condition unknown field", {"conditions": {"a": {"duration": 1}}}, TGT, [], ("invalid_definition", None, "a")),
    ("condition tags not names", {"conditions": {"a": {"tags": ["Bad"]}}}, TGT, [], ("invalid_definition", None, "a")),
    ("condition name not a name", {"conditions": {"A": {}}}, TGT, [], ("invalid_definition", None, "A")),
    ("condition modifiers are validated, modifiers before incoming", {"conditions": {"a": {"modifiers": [M("m", "triple", "1")], "incoming": [M("Bad", "add", "1")]}}},
     TGT, [], ("invalid_modifier", None, "m")),
    ("conditions are validated in name order", {"conditions": {"b": {"tags": ["X"]}, "a": {"tags": ["Y"]}}}, TGT, [], ("invalid_definition", None, "a")),
]


def condition_vectors() -> dict[str, Any]:
    cases = []
    for name, template_changes, unit, operations, expected in CONDITION_CASES:
        template = COMBAT_TEMPLATE if template_changes is None else {"stats": {}, "resources": {}, **template_changes}
        case: dict[str, Any] = {"name": name}
        if template_changes is not None:
            case["template"] = template
        case.update({"unit": unit, "operations": operations})

        def run(template: dict = template, unit: dict = unit, operations: list = operations) -> tuple[list, dict]:
            u = units.Unit(template, unit)
            return units.run_operations(u, operations), u.to_dict()

        if isinstance(expected, tuple) and isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            results, final = run()
            if expected is not None:
                assert (results, final["conditions"]) == expected, f"{name}: reference gives {results}, {final['conditions']}"
            case["result"] = {"results": results, "unit": final}
        cases.append(case)
    by = {c["name"]: c["result"] for c in cases if "result" in c}
    before, _, after = by["condition modifiers apply to checks"]["results"]
    assert (before["total"], after["total"], after["applied"]) == (16, 13, ["dazed.slow"])
    return {
        "description": (
            "Create a unit from the template below (or the case's own template), then run the operations in order: "
            "add_condition / remove_condition (name) give whether the list changed; active_conditions and "
            "effective_tags give sorted names; variables gives resolved stat values; check (check, seed) gives a "
            "check result. Results give each operation's result and the serialized unit. See spec/units.md "
            "(Conditions)."
        ),
        "template": COMBAT_TEMPLATE,
        "cases": cases,
    }


def IN(type: str, amount: int) -> dict[str, Any]:
    return {"type": type, "amount": amount}


def ADJ(type: str, amount: int, adjusted: int | None = None) -> dict[str, Any]:
    return {"type": type, "amount": amount, "adjusted": amount if adjusted is None else adjusted}


def RC(resource: str, before: int, after: int, requested: int) -> dict[str, Any]:
    return {"resource": resource, "before": before, "after": after, "requested": requested, "applied": after - before}


def INTAKE(instances: list, changes: list) -> dict[str, Any]:
    return {"instances": instances, "total": sum(i["adjusted"] for i in instances), "changes": changes, "tags": [], "checks": []}


TAKE_CASES: list[tuple[str, dict, list, Any]] = [
    # name, unit, calls (each a list of instances), expected (results, hit points, temporary hit points) or error tuple
    ("damage reduces hit points", TGT, [[IN("slashing", 7)]], ([INTAKE([ADJ("slashing", 7)], [RC("hit_points", 20, 13, -7)])], 13, 0)),
    ("instances are summed", TGT, [[IN("slashing", 4), IN("fire", 3)]],
     ([INTAKE([ADJ("slashing", 4), ADJ("fire", 3)], [RC("hit_points", 20, 13, -7)])], 13, 0)),
    ("hit points stop at the minimum", TGT, [[IN("fire", 25)]], ([INTAKE([ADJ("fire", 25)], [RC("hit_points", 20, 0, -25)])], 0, 0)),
    ("zero damage changes nothing", TGT, [[IN("fire", 0)], []], ([INTAKE([ADJ("fire", 0)], []), INTAKE([], [])], 20, 0)),
    ("buffers are spent first", {"id": "target", "resources": {"temporary_hit_points": {"current": 5}}}, [[IN("fire", 8)]],
     ([INTAKE([ADJ("fire", 8)], [RC("temporary_hit_points", 5, 0, -5), RC("hit_points", 20, 17, -3)])], 17, 0)),
    ("a buffer that covers everything", {"id": "target", "resources": {"temporary_hit_points": {"current": 5}}}, [[IN("fire", 5)], [IN("cold", 1)]],
     ([INTAKE([ADJ("fire", 5)], [RC("temporary_hit_points", 5, 0, -5)]), INTAKE([ADJ("cold", 1)], [RC("hit_points", 20, 19, -1)])], 19, 0)),
    ("an empty buffer is skipped", TGT, [[IN("fire", 2)]], ([INTAKE([ADJ("fire", 2)], [RC("hit_points", 20, 18, -2)])], 18, 0)),
    ("calls accumulate", {"id": "target", "resources": {"hit_points": {"current": 10}}}, [[IN("fire", 3)], [IN("fire", 4)]],
     ([INTAKE([ADJ("fire", 3)], [RC("hit_points", 10, 7, -3)]), INTAKE([ADJ("fire", 4)], [RC("hit_points", 7, 3, -4)])], 3, 0)),
    ("modifiers on all damage taken", {"id": "target", "modifiers": [M("aura", "add", "-5", target="#damage_taken")]},
     [[IN("fire", 28), IN("cold", 3)]], ([INTAKE([ADJ("fire", 28, 23), ADJ("cold", 3, 0)], [RC("hit_points", 20, 0, -23)])], 0, 0)),
    ("modifiers on one damage type", {"id": "target", "modifiers": [M("ward", "divide", "2", target="damage_taken.fire"), M("immune", "multiply", "0", target="damage_taken.poison")]},
     [[IN("fire", 7), IN("poison", 9), IN("cold", 2)]],
     ([INTAKE([ADJ("fire", 7, 3), ADJ("poison", 9, 0), ADJ("cold", 2)], [RC("hit_points", 20, 15, -5)])], 15, 0)),
    ("dealt-damage modifiers do not apply", {"id": "target", "modifiers": [M("hot", "add", "5", target="damage.fire")]}, [[IN("fire", 2)]],
     ([INTAKE([ADJ("fire", 2)], [RC("hit_points", 20, 18, -2)])], 18, 0)),
    ("modifier values use stats", {"id": "target", "modifiers": [M("soak", "add", "-ability.str_mod", target="#damage_taken")]}, [[IN("fire", 5)]],
     ([INTAKE([ADJ("fire", 5, 3)], [RC("hit_points", 20, 17, -3)])], 17, 0)),
    ("tag modifiers are ignored", {"id": "target", "modifiers": [M("t", "tag", "brave", target="#damage_taken")]}, [[IN("fire", 2)]],
     ([INTAKE([ADJ("fire", 2)], [RC("hit_points", 20, 18, -2)])], 18, 0)),
    ("dice in a damage-taken modifier", {"id": "target", "modifiers": [M("d", "add", "-1d4", target="#damage_taken")]}, [[IN("fire", 2)]], ("dice_not_allowed", 1, "d")),
    ("tags describe the damage", TGT, [{"instances": [IN("fire", 2)], "tags": ["critical_hit", "magic"]}],
     ([INTAKE([ADJ("fire", 2)], [RC("hit_points", 20, 18, -2)])], 18, 0)),
    ("condition modifiers apply to damage taken", {"id": "target", "conditions": ["warded"]},
     [[IN("fire", 3)]], ([INTAKE([ADJ("fire", 3, 2)], [RC("hit_points", 20, 18, -2)])], 18, 0)),
    ("tags that are not names", TGT, [{"instances": [IN("fire", 1)], "tags": ["Bad"]}], ("invalid_definition", None, "target")),
    ("negative amount", TGT, [[IN("fire", -1)]], ("invalid_amount", None, None)),
    ("amount not an integer", TGT, [[IN("fire", 1.5)]], ("invalid_amount", None, None)),
    ("type not a name", TGT, [[IN("Fire", 1)]], ("invalid_amount", None, None)),
    ("type with a dot", TGT, [[IN("fire.magic", 1)]], ("invalid_amount", None, None)),
    ("unknown instance field", TGT, [[{"type": "fire", "amount": 1, "source": "x"}]], ("invalid_amount", None, None)),
    ("resolution errors are reported", {"id": "target", "modifiers": [M("bad", "add", "x", target="proficiency")]}, [[IN("fire", 1)]], ("unknown_variable", 0, "bad")),
]


def take_damage_vectors() -> dict[str, Any]:
    cases = []
    no_damage = {k: v for k, v in COMBAT_TEMPLATE.items() if k != "damage"}
    for name, unit, calls, expected in TAKE_CASES:
        case: dict[str, Any] = {"name": name, "unit": unit, "calls": calls}

        def run(unit: dict = unit, calls: list = calls) -> tuple[list, int, int]:
            u = units.Unit(COMBAT_TEMPLATE, unit)
            results = [u.take_damage(call["instances"], call.get("tags")) if isinstance(call, dict) else u.take_damage(call) for call in calls]
            res = u.resolve()["resources"]
            return results, res["hit_points"]["current"], res["temporary_hit_points"]["current"]

        if isinstance(expected, tuple) and isinstance(expected[0], str):
            case["error"] = expect_error(run, expected, name)
        else:
            got = run()
            assert got == expected, f"{name}: reference gives {got}, expected {expected}"
            case["result"] = {"results": expected[0], "hit_points": expected[1], "temporary_hit_points": expected[2]}
        cases.append(case)
    case = {"name": "a template without a damage entry", "template": no_damage, "unit": TGT, "calls": [[IN("fire", 1)]]}
    case["error"] = expect_error(lambda: units.Unit(no_damage, TGT).take_damage([IN("fire", 1)]), ("invalid_definition", None, "target"), case["name"])
    cases.append(case)
    return {
        "description": (
            "Create a unit from the template below (or the case's own template), then call take_damage with "
            "each entry of calls: a list of instances, or {instances, tags}. Results give each intake result and the unit's current hit_points "
            "and temporary_hit_points afterwards. See spec/units.md."
        ),
        "template": COMBAT_TEMPLATE,
        "cases": cases,
    }


# ---------------------------------------------------------------------------
# rulesets/srd52/* (spec/srd52.md)
# ---------------------------------------------------------------------------

ABBRS = ("str", "dex", "con", "int", "wis", "cha")


def mods(*values: int) -> dict[str, int]:
    return {f"ability.{a}_mod": v for a, v in zip(ABBRS, values)}


def saves(*values: int) -> dict[str, int]:
    return {f"save.{a}": v for a, v in zip(ABBRS, values)}


def LV(level: int) -> dict[str, Any]:
    return {"id": "hero", "stats": {"level": {"base": level}}}


SRD_TEMPLATE_CASES: list[tuple[str, dict, dict]] = [
    # name, unit data, expected values of some stats (hand-written from the SRD's tables)
    ("ability modifiers follow the table",
     {"id": "hero", "stats": {f"ability.{a}": {"base": v} for a, v in zip(ABBRS, (1, 2, 3, 10, 11, 30))}},
     mods(-5, -4, -4, 0, 0, 10)),
    ("odd scores round down", {"id": "hero", "stats": {"ability.str": {"base": 15}, "ability.dex": {"base": 9}}},
     {"ability.str_mod": 2, "ability.dex_mod": -1}),
    *[(f"proficiency bonus at level {level}", LV(level), {"proficiency_bonus": pb})
      for level, pb in ((1, 2), (4, 2), (5, 3), (8, 3), (9, 4), (12, 4), (13, 5), (16, 5), (17, 6), (20, 6))],
    ("saving throw proficiency adds the proficiency bonus",
     {"id": "hero", "stats": {"level": {"base": 5}, "ability.dex": {"base": 16}, "proficiency.save.dex": {"base": 1}}},
     {"save.dex": 6, "save.str": 0}),
    ("skills use their ability", {"id": "hero", "stats": {f"ability.{a}": {"base": v} for a, v in zip(ABBRS, (12, 14, 10, 8, 16, 6))}},
     {"skill.athletics": 1, "skill.acrobatics": 2, "skill.arcana": -1, "skill.insight": 3, "skill.persuasion": -2,
      "skill.sleight_of_hand": 2, "skill.animal_handling": 3}),
    ("skill proficiency and Expertise",
     {"id": "hero", "stats": {"level": {"base": 9}, "ability.wis": {"base": 14}, "ability.dex": {"base": 15},
                              "proficiency.skill.perception": {"base": 1}, "proficiency.skill.stealth": {"base": 2}}},
     {"skill.perception": 6, "skill.stealth": 10}),
    ("Armor Class and Initiative from Dexterity", {"id": "hero", "stats": {"ability.dex": {"base": 14}}},
     {"armor_class": 12, "initiative": 2}),
]

SRD_UNIT_CASES: list[tuple[str, dict, list[str]]] = [
    # ready-made unit, expected stat values (from its SRD 5.2.1 stat block), action names
    ("giant_rat", {**mods(-2, 3, 0, -4, 0, -3), **saves(-2, 5, 0, -4, 0, -3), "skill.perception": 2, "armor_class": 13,
                   "initiative": 3, "hit_point_maximum": 7, "proficiency_bonus": 2, "xp": 25}, ["bite", "unarmed_strike"]),
    ("guard", {**mods(1, 1, 1, 0, 0, 0), **saves(1, 1, 1, 0, 0, 0), "skill.perception": 2, "armor_class": 16,
               "initiative": 1, "hit_point_maximum": 11, "proficiency_bonus": 2, "xp": 25}, ["spear", "spear_thrown", "unarmed_strike"]),
    ("goblin_warrior", {**mods(-1, 2, 0, 0, -1, -1), **saves(-1, 2, 0, 0, -1, -1), "skill.stealth": 6, "armor_class": 15,
                        "initiative": 2, "hit_point_maximum": 10, "proficiency_bonus": 2, "xp": 50}, ["scimitar", "shortbow", "unarmed_strike"]),
    ("zombie", {**mods(1, -2, 3, -4, -2, -3), **saves(1, -2, 3, -4, 0, -3), "armor_class": 8, "initiative": -2,
                "hit_point_maximum": 15, "proficiency_bonus": 2, "xp": 50}, ["slam", "unarmed_strike"]),
    ("skeleton", {**mods(0, 3, 2, -2, -1, -3), **saves(0, 3, 2, -2, -1, -3), "armor_class": 14, "initiative": 3,
                  "hit_point_maximum": 13, "proficiency_bonus": 2, "xp": 50}, ["shortbow", "shortsword", "unarmed_strike"]),
    ("giant_centipede", {**mods(-3, 2, 1, -5, -2, -4), **saves(-3, 2, 1, -5, -2, -4), "armor_class": 14, "initiative": 2,
                         "hit_point_maximum": 9, "proficiency_bonus": 2, "xp": 50}, ["bite", "unarmed_strike"]),
    ("ice_mephit", {**mods(-2, 1, 0, -1, 0, 1), **saves(-2, 1, 0, -1, 0, 1), "skill.perception": 2, "skill.stealth": 3,
                    "armor_class": 11, "initiative": 1, "hit_point_maximum": 21, "proficiency_bonus": 2, "xp": 100},
     ["claw", "frost_breath", "unarmed_strike"]),
]
# Save DCs printed in each stat block: (unit, action) -> DC
SRD_SAVE_DCS = {("ice_mephit", "frost_breath"): 10}
# Attack and damage bonuses printed in each stat block: (unit, action) -> (attack bonus, damage bonus of the first part)
SRD_ATTACK_BONUSES = {
    ("giant_rat", "bite"): (5, 3), ("guard", "spear"): (3, 1), ("guard", "spear_thrown"): (3, 1),
    ("goblin_warrior", "scimitar"): (4, 2), ("goblin_warrior", "shortbow"): (4, 2), ("zombie", "slam"): (3, 1),
    ("skeleton", "shortsword"): (5, 3), ("skeleton", "shortbow"): (5, 3),
    ("giant_centipede", "bite"): (4, 2), ("ice_mephit", "claw"): (3, 1),
}


def dice_free_part(text: str, variables: dict[str, int]) -> int:
    """The value of a sum of terms with its dice left out (total minus dice subtotals)."""
    result = ref.evaluate(text, 0, variables)
    return result["total"] - sum(d["subtotal"] for d in result["dice"])


def srd_template_vectors() -> dict[str, Any]:
    cases = []
    for name, unit, expected in SRD_TEMPLATE_CASES:
        values = srd.unit(unit).variables()
        got = {k: values[k] for k in expected}
        assert got == expected, f"{name}: reference gives {got}, expected {expected}"
        cases.append({"name": name, "unit": unit, "result": {"variables": expected}})
    template = srd.composed()["template"]
    hero = srd.unit({"id": "hero"}).resolve()["resources"]
    assert hero == {"hit_points": {"current": 1, "minimum": 0, "maximum": 1},
                    "temporary_hit_points": {"current": 0, "minimum": 0, "maximum": MAX_SAFE}}
    return {
        "description": (
            "Compose srd52 from the default registry and create a unit from the data. Results give the "
            "resolved values of the listed stats (other stats are not compared). The composed template is "
            "given for reference. See spec/srd52.md."
        ),
        "template": template,
        "cases": cases,
    }


def srd_unit_vectors() -> dict[str, Any]:
    cases = []
    for name, expected, actions in SRD_UNIT_CASES:
        u = srd.ready_made(name, name)
        values = u.variables()
        got = {k: values[k] for k in expected}
        assert got == expected, f"{name}: reference gives {got}, expected {expected}"
        assert sorted(u.all_actions()) == actions
        assert u.resolve()["resources"]["hit_points"]["current"] == expected["hit_point_maximum"]
        cases.append({"name": name, "result": {"variables": expected, "actions": actions}})
    for (name, action), (attack, damage) in SRD_ATTACK_BONUSES.items():
        u = srd.ready_made(name, name)
        definition = u.all_actions()[action]
        assert dice_free_part(definition["check"]["roll"], u.variables()) == attack, (name, action)
        assert dice_free_part(definition["damage"][0]["roll"], u.variables()) == damage, (name, action)
    for (name, action), dc in SRD_SAVE_DCS.items():
        u = srd.ready_made(name, name)
        assert ref.evaluate(u.all_actions()[action]["save"]["dc"], 0, u.variables())["total"] == dc, (name, action)
    return {
        "description": (
            "Compose srd52 from the default registry and create each ready-made unit (named by the case) with "
            "its name as id. Results give the resolved values of the listed stats (other stats are not "
            "compared) and the unit's action names in name order. See spec/srd52.md."
        ),
        "cases": cases,
    }


HERO = {"id": "hero", "stats": {"ability.dex": {"base": 14}, "proficiency.skill.stealth": {"base": 1}}}
ADV = M("adv", "tag", "advantage", target="#ability_check")
ADV2 = M("adv2", "tag", "advantage", target="check.skill.stealth")
DIS = M("dis", "tag", "disadvantage", target="#dexterity")
SRD_CHECK_CASES: list[tuple[str, dict, int]] = [
    # name, check call (on HERO), seed; results from the reference, checked below
    ("a skill check", {"name": "check.skill.stealth", "target_number": 15}, 42),
    ("advantage keeps the higher of two d20s", {"name": "check.skill.stealth", "target_number": 15, "modifiers": [ADV]}, 42),
    ("disadvantage keeps the lower", {"name": "check.skill.stealth", "target_number": 15, "modifiers": [DIS]}, 42),
    ("advantage and disadvantage cancel", {"name": "check.skill.stealth", "target_number": 15, "modifiers": [ADV, DIS]}, 42),
    ("several sources of advantage count once", {"name": "check.skill.stealth", "modifiers": [ADV, ADV2]}, 42),
    ("any disadvantage cancels any number of advantages", {"name": "check.skill.stealth", "modifiers": [ADV, ADV2, DIS]}, 42),
    ("advantage on a saving throw", {"name": "check.save.dex", "modifiers": [M("adv", "tag", "advantage", target="#saving_throw")]}, 7),
    ("advantage leaves added dice alone", {"name": "check.skill.stealth", "modifiers": [M("bless", "add", "1d4", target="#ability_check"), ADV]}, 42),
    ("advantage without a d20 changes nothing", {"name": "check.skill.stealth", "modifiers": [M("ten", "set", "10 + skill.stealth", target="check.skill.stealth"), ADV]}, 42),
    ("a natural 20 on an ability check is not a critical hit", {"name": "check.dex", "target_number": 25}, 5),
    ("a natural 1 on a saving throw is not an automatic failure", {"name": "check.save.dex", "target_number": 3}, 3),
    ("initiative", {"name": "check.initiative"}, 42),
]
SRD_CONDITION_CHECK_CASES: list[tuple[str, list[str], dict, int]] = [
    # name, conditions added to HERO, check call, seed; results from the reference, checked below
    ("poisoned: disadvantage on ability checks", ["poisoned"], {"name": "check.skill.stealth", "target_number": 15}, 42),
    ("poisoned and advantage cancel", ["poisoned"], {"name": "check.skill.stealth", "target_number": 15, "modifiers": [ADV]}, 42),
    ("poisoned leaves saving throws alone", ["poisoned"], {"name": "check.save.dex"}, 42),
    ("frightened: disadvantage on ability checks", ["frightened"], {"name": "check.dex"}, 42),
    ("restrained: disadvantage on dexterity saves", ["restrained"], {"name": "check.save.dex"}, 42),
    ("restrained leaves strength saves alone", ["restrained"], {"name": "check.save.str"}, 42),
    ("paralyzed: strength saves fail automatically", ["paralyzed"], {"name": "check.save.str", "target_number": 1}, 5),
    ("automatic failure needs a target number", ["stunned"], {"name": "check.save.dex"}, 42),
    ("unconscious includes automatic failure", ["unconscious"], {"name": "check.save.dex", "target_number": 2}, 42),
    ("automatic failure leaves other saves alone", ["petrified"], {"name": "check.save.con", "target_number": 2}, 42),
    ("invisible: advantage on initiative", ["invisible"], {"name": "check.initiative"}, 42),
    ("incapacitated: disadvantage on initiative", ["incapacitated"], {"name": "check.initiative"}, 42),
    ("invisible and stunned cancel on initiative", ["invisible", "stunned"], {"name": "check.initiative"}, 42),
]


def srd_check_vectors() -> dict[str, Any]:
    cases = []
    for name, call, seed in SRD_CHECK_CASES:
        result = srd.unit(HERO).check(call["name"], seed, call.get("target_number"), call.get("modifiers"))
        assert result["roll"]["expression"] == result["expression"]
        cases.append({"name": name, "unit": HERO, "check": call, "seed": seed, "result": result})
    for name, conditions, call, seed in SRD_CONDITION_CHECK_CASES:
        unit = {**HERO, "conditions": conditions}
        result = srd.unit(unit).check(call["name"], seed, call.get("target_number"), call.get("modifiers"))
        cases.append({"name": name, "unit": unit, "check": call, "seed": seed, "result": result})
    by = {c["name"]: c["result"] for c in cases}
    pois = by["poisoned: disadvantage on ability checks"]
    assert (pois["expression"], pois["total"], pois["success"], pois["tags"]) == ("((2d20kl1 + skill.stealth))", 13, False, ["disadvantage"])
    assert pois["applied"] == ["poisoned.ability_check"]  # only the matching condition modifier
    assert by["poisoned and advantage cancel"]["expression"] == "(1d20 + skill.stealth)"
    assert by["poisoned leaves saving throws alone"]["expression"] == "(1d20 + save.dex)"
    assert by["frightened: disadvantage on ability checks"]["expression"] == "((2d20kl1 + ability.dex_mod))"
    assert by["restrained: disadvantage on dexterity saves"]["expression"] == "((2d20kl1 + save.dex))"
    assert by["restrained leaves strength saves alone"]["expression"] == "(1d20 + save.str)"
    para = by["paralyzed: strength saves fail automatically"]
    assert (para["roll"]["dice"][0]["rolls"][0]["value"], para["success"], para["tags"]) == (20, False, ["automatic_failure"])
    assert by["automatic failure needs a target number"]["success"] is None
    assert by["unconscious includes automatic failure"]["success"] is False
    assert by["automatic failure leaves other saves alone"]["success"] is True
    assert by["invisible: advantage on initiative"]["expression"] == "((2d20kh1 + initiative))"
    assert by["incapacitated: disadvantage on initiative"]["expression"] == "((2d20kl1 + initiative))"
    assert by["invisible and stunned cancel on initiative"]["expression"] == "(1d20 + initiative)"
    plain = by["a skill check"]
    assert (plain["total"], plain["success"], plain["tags"]) == (19, True, [])  # d20 15 + dex 2 + proficiency 2
    adv = by["advantage keeps the higher of two d20s"]
    assert adv["expression"] == "((2d20kh1 + skill.stealth))" and adv["total"] == 19 and adv["tags"] == ["advantage"]
    dis = by["disadvantage keeps the lower"]
    assert dis["expression"] == "((2d20kl1 + skill.stealth))" and dis["total"] == 13 and dis["success"] is False  # 9 + 4
    both = by["advantage and disadvantage cancel"]
    assert (both["expression"], both["total"], both["tags"]) == ("(1d20 + skill.stealth)", 19, [])
    assert by["several sources of advantage count once"]["expression"] == adv["expression"]
    assert by["any disadvantage cancels any number of advantages"]["tags"] == []
    assert by["advantage on a saving throw"]["expression"] == "((2d20kh1 + save.dex))"
    assert by["advantage leaves added dice alone"]["expression"] == "((2d20kh1 + skill.stealth)) + (1d4)"
    ten = by["advantage without a d20 changes nothing"]
    assert (ten["expression"], ten["total"], ten["tags"]) == ("(10 + skill.stealth)", 14, ["advantage"])
    nat20 = by["a natural 20 on an ability check is not a critical hit"]
    assert (nat20["total"], nat20["success"], nat20["tags"]) == (22, False, [])
    nat1 = by["a natural 1 on a saving throw is not an automatic failure"]
    assert (nat1["total"], nat1["success"], nat1["tags"]) == (3, True, [])
    return {
        "description": (
            "Compose srd52 from the default registry, create a unit from the data, and make the check "
            "({\"name\", \"target_number\"?, \"modifiers\"?}) through the unit's pipelines with a fresh "
            "Xoshiro128StarStar generator from seed. Results give the full check result. See spec/srd52.md."
        ),
        "cases": cases,
    }


SRD_CONDITION_NAMES = ["blinded", "charmed", "deafened", "frightened", "grappled", "incapacitated", "invisible", "paralyzed",
                       "petrified", "poisoned", "prone", "restrained", "stunned", "unconscious"]
SRD_CONDITION_CASES: list[tuple[str, dict, list, Any]] = [
    # name, unit ({"ready_made": name} or data), operations, expected results or None (checked below)
    *[(f"{c}: active conditions and effective tags", {"id": "hero"},
       [{"op": "add_condition", "name": c}, {"op": "active_conditions"}, {"op": "effective_tags"}], None) for c in SRD_CONDITION_NAMES],
    ("a zombie cannot be poisoned", {"ready_made": "zombie"}, [{"op": "add_condition", "name": "poisoned"}, {"op": "add_condition", "name": "prone"}], [False, True]),
    ("petrified blocks poisoned", {"id": "hero"},
     [{"op": "add_condition", "name": "petrified"}, {"op": "add_condition", "name": "poisoned"}, {"op": "effective_tags"}],
     [True, False, ["condition.incapacitated", "condition.petrified", "immunity.condition.poisoned", "resistance.all"]]),
    ("poisoned before petrified stays", {"id": "hero"},
     [{"op": "add_condition", "name": "poisoned"}, {"op": "add_condition", "name": "petrified"}, {"op": "active_conditions"}],
     [True, True, ["incapacitated", "petrified", "poisoned"]]),
    ("removing unconscious leaves nothing behind", {"id": "hero"},
     [{"op": "add_condition", "name": "unconscious"}, {"op": "remove_condition", "name": "prone"}, {"op": "remove_condition", "name": "unconscious"},
      {"op": "active_conditions"}], [True, False, True, []]),
    ("exhaustion is not defined in v0", {"ready_made": "skeleton"}, [{"op": "add_condition", "name": "exhaustion"}], ("unknown_condition", None, "exhaustion")),
]
SRD_CONDITION_TAGS = {"paralyzed": ["incapacitated"], "petrified": ["incapacitated"], "stunned": ["incapacitated"],
                      "unconscious": ["incapacitated", "prone"]}


def srd_condition_vectors() -> dict[str, Any]:
    cases = []
    for name, unit, operations, expected in SRD_CONDITION_CASES:
        case: dict[str, Any] = {"name": name, "unit": unit, "operations": operations}
        run = lambda unit=unit, operations=operations: units.run_operations(srd_actor(unit), operations)  # noqa: E731
        if isinstance(expected, tuple):
            case["error"] = expect_error(run, expected, name)
        else:
            results = run()
            if expected is not None:
                assert results == expected, f"{name}: reference gives {results}"
            case["result"] = {"results": results}
        cases.append(case)
    by = {c["name"]: c["result"]["results"] for c in cases if "result" in c}
    for c in SRD_CONDITION_NAMES:
        added, active, tags = by[f"{c}: active conditions and effective tags"]
        included = SRD_CONDITION_TAGS.get(c, [])
        assert added is True and active == sorted([c, *included]), c
        extra = ["immunity.condition.poisoned", "resistance.all"] if c == "petrified" else []
        assert tags == sorted([f"condition.{n}" for n in [c, *included]] + extra), c
    return {
        "description": (
            "Compose srd52 from the default registry. The unit is a ready-made unit ({\"ready_made\": name}, "
            "created with its name as id) or unit data. Run the operations as in units/conditions.json. Results give "
            "each operation's result. See spec/srd52.md (Conditions)."
        ),
        "cases": cases,
    }


WALL = {"id": "wall", "stats": {"armor_class": {"base": 30}, "hit_point_maximum": {"base": 100}}}
ADV_ATTACK = M("adv", "tag", "advantage", target="#attack_roll")
DIS_ATTACK = M("dis", "tag", "disadvantage", target="#attack_roll")


def R(name: str, *conditions: str) -> dict[str, Any]:
    return {"ready_made": name, "conditions": list(conditions)} if conditions else {"ready_made": name}


BURST_CASTER = {"id": "caster", "actions": {"burst": {"save": {"check": "check.save.dex", "dc": "5"}, "on_success": "half",
                                                      "damage": [{"type": "fire", "roll": "2d6"}]}}}


def LOW_ZOMBIE(hit_points: int) -> dict[str, Any]:
    """The ready-made zombie's data with hit points already reduced."""
    return {**srd.composed()["units"]["zombie"], "id": "zombie", "resources": {"hit_points": {"current": hit_points}}}


SRD_ACTION_CASES: list[tuple[str, dict, dict, dict, int]] = [
    # name, actor, target, call, seed; results from the reference, checked below
    ("a hit", R("goblin_warrior"), R("guard"), {"name": "scimitar"}, 42),
    ("a miss", R("goblin_warrior"), R("guard"), {"name": "scimitar"}, 0),
    ("a natural 20 always hits and is a critical hit", R("goblin_warrior"), WALL, {"name": "scimitar"}, 5),
    ("a natural 1 always misses", R("goblin_warrior"), R("zombie"), {"name": "scimitar", "modifiers": [M("huge", "add", "100", target="#attack_roll")]}, 3),
    ("advantage adds the conditional damage", R("goblin_warrior"), R("guard"), {"name": "scimitar", "modifiers": [ADV_ATTACK]}, 42),
    ("advantage can turn a natural 1 into a critical hit", R("goblin_warrior"), R("guard"), {"name": "scimitar", "modifiers": [ADV_ATTACK]}, 4),
    ("cancelled advantage adds no conditional damage", R("goblin_warrior"), R("guard"), {"name": "scimitar", "modifiers": [ADV_ATTACK, DIS_ATTACK]}, 42),
    ("vulnerability doubles damage", R("zombie"), R("skeleton"), {"name": "slam"}, 42),
    ("a bonus against undead", R("guard"), R("skeleton"), {"name": "spear", "modifiers": [M("blessed", "add", "2", target="#vs.undead")]}, 7),
    ("the same bonus without an undead target", R("guard"), R("goblin_warrior"), {"name": "spear", "modifiers": [M("blessed", "add", "2", target="#vs.undead")]}, 7),
    ("an unarmed strike", R("guard"), R("giant_rat"), {"name": "unarmed_strike"}, 42),
    ("a critical hit doubles added damage dice too", R("skeleton"), WALL, {"name": "shortsword", "modifiers": [M("smite", "add", "1d8", target="#weapon")]}, 5),
    ("frost breath: a failed save takes full damage", R("ice_mephit"), R("guard"), {"name": "frost_breath"}, 0),
    ("frost breath: a successful save takes half", R("ice_mephit"), R("guard"), {"name": "frost_breath"}, 42),
    ("frost breath against a cold-immune target", R("ice_mephit"), R("ice_mephit"), {"name": "frost_breath"}, 0),
    ("a claw of two damage types", R("ice_mephit"), R("guard"), {"name": "claw"}, 42),
    ("a giant centipede's bite poisons", R("giant_centipede"), R("guard"), {"name": "bite"}, 42),
    ("a bite that misses does not poison", R("giant_centipede"), R("guard"), {"name": "bite"}, 0),
    ("a zombie cannot be poisoned", R("giant_centipede"), R("zombie"), {"name": "bite"}, 42),
    ("a poisoned attacker has disadvantage", R("goblin_warrior", "poisoned"), R("guard"), {"name": "scimitar"}, 42),
    ("a prone target: melee attacks have advantage", R("goblin_warrior"), R("guard", "prone"), {"name": "scimitar"}, 42),
    ("a prone target: ranged attacks have disadvantage", R("goblin_warrior"), R("guard", "prone"), {"name": "shortbow"}, 42),
    ("a poisoned attacker and a prone target cancel", R("goblin_warrior", "poisoned"), R("guard", "prone"), {"name": "scimitar"}, 42),
    ("a blinded target", R("goblin_warrior"), R("guard", "blinded"), {"name": "shortbow"}, 42),
    ("an invisible target", R("goblin_warrior"), R("guard", "invisible"), {"name": "scimitar"}, 42),
    ("a restrained target", R("goblin_warrior"), R("guard", "restrained"), {"name": "shortbow"}, 42),
    ("a paralyzed target: a melee hit is a critical hit", R("goblin_warrior"), R("guard", "paralyzed"), {"name": "scimitar"}, 42),
    ("a paralyzed target: a melee miss is not a critical hit", R("goblin_warrior"), {**WALL, "conditions": ["paralyzed"]}, {"name": "scimitar"}, 42),
    ("a paralyzed target: a ranged hit is not", R("goblin_warrior"), R("guard", "paralyzed"), {"name": "shortbow"}, 42),
    ("an unconscious target: ranged advantage and disadvantage cancel", R("goblin_warrior"), R("guard", "unconscious"), {"name": "shortbow"}, 42),
    ("a paralyzed target still rolls constitution saves", R("ice_mephit"), R("giant_rat", "paralyzed"), {"name": "frost_breath"}, 5),
    ("a paralyzed target fails dexterity saves, even on a 20", BURST_CASTER, R("giant_rat", "paralyzed"), {"name": "burst"}, 5),
    ("the same dexterity save without the condition", BURST_CASTER, R("giant_rat"), {"name": "burst"}, 5),
    ("undead fortitude after an attack", R("skeleton"), LOW_ZOMBIE(2), {"name": "shortsword"}, 42),
    ("a critical hit skips undead fortitude", R("skeleton"), LOW_ZOMBIE(2), {"name": "shortsword"}, 5),
]


def srd_actor(data: dict[str, Any]) -> Any:
    if "ready_made" not in data:
        return srd.unit(data)
    u = srd.ready_made(data["ready_made"], data["ready_made"])
    for condition in data.get("conditions", []):
        u.add_condition(condition)
    return u


def srd_action_vectors() -> dict[str, Any]:
    cases = []
    for name, actor, target, call, seed in SRD_ACTION_CASES:
        a, t = srd_actor(actor), srd_actor(target)
        result = a.act(call["name"], t, seed, call.get("modifiers"))
        result = {**result, "target_resources": t.resolve()["resources"]}
        halved = "save" in a.all_actions()[call["name"]] and result["check"]["success"] is True
        if result["intake"] is not None:
            assert [i["amount"] for i in result["intake"]["instances"]] == [
                p["amount"] // 2 if halved else p["amount"] for p in result["damage"]["parts"]]
        cases.append({"name": name, "actor": actor, "target": target, "act": call, "seed": seed, "result": result})
    by = {c["name"]: c["result"] for c in cases}
    hit = by["a hit"]
    assert (hit["check"]["total"], hit["check"]["target_number"], hit["check"]["success"], hit["check"]["tags"]) == (19, 16, True, [])
    assert [p["type"] for p in hit["damage"]["parts"]] == ["slashing"]
    assert by["a miss"]["check"]["success"] is False and by["a miss"]["damage"] is None
    crit = by["a natural 20 always hits and is a critical hit"]
    assert crit["check"]["total"] == 24 and crit["check"]["success"] is True and crit["check"]["margin"] == -6
    assert crit["check"]["tags"] == ["critical_hit"] and crit["damage"]["parts"][0]["expression"] == "(2d6 + ability.dex_mod)"
    miss = by["a natural 1 always misses"]
    assert (miss["check"]["total"], miss["check"]["success"], miss["check"]["tags"], miss["damage"]) == (105, False, ["automatic_miss"], None)
    adv = by["advantage adds the conditional damage"]
    assert [p["type"] for p in adv["damage"]["parts"]] == ["slashing", "slashing"] and adv["damage"]["tags"] == ["advantage"]
    turn = by["advantage can turn a natural 1 into a critical hit"]
    assert [r["value"] for r in turn["check"]["roll"]["dice"][0]["rolls"]] == [1, 20]
    assert turn["check"]["tags"] == ["advantage", "critical_hit"]
    assert [p["expression"] for p in turn["damage"]["parts"]] == ["(2d6 + ability.dex_mod)", "2d4"]
    cancelled = by["cancelled advantage adds no conditional damage"]
    assert len(cancelled["damage"]["parts"]) == 1 and cancelled["check"]["tags"] == []
    vuln = by["vulnerability doubles damage"]
    assert vuln["intake"]["instances"][0]["adjusted"] == 2 * vuln["damage"]["total"]
    assert vuln["target_resources"]["hit_points"]["current"] == max(0, 13 - 2 * vuln["damage"]["total"])
    undead, other = by["a bonus against undead"], by["the same bonus without an undead target"]
    assert undead["check"]["applied"] == ["blessed"] and undead["check"]["success"] is True
    assert other["check"]["applied"] == [] and other["check"]["success"] is False
    assert by["an unarmed strike"]["damage"]["total"] == 2  # 1 + Strength modifier 1
    smite = by["a critical hit doubles added damage dice too"]["damage"]["parts"][0]
    assert smite["expression"] == "((2d6 + ability.dex_mod) + 2d8)"
    # Saves: the Guard rolls 1d20 + 1 against DC 10; seed 0 rolls 6, seed 42 rolls 15.
    full, half = by["frost breath: a failed save takes full damage"], by["frost breath: a successful save takes half"]
    assert (full["check"]["name"], full["check"]["total"], full["check"]["target_number"], full["check"]["success"]) == ("check.save.con", 7, 10, False)
    assert full["intake"]["instances"][0]["amount"] == full["damage"]["total"]
    assert (half["check"]["total"], half["check"]["success"]) == (16, True)
    assert half["intake"]["instances"][0]["amount"] == half["damage"]["total"] // 2
    assert half["target_resources"]["hit_points"]["current"] == 11 - half["damage"]["total"] // 2
    immune = by["frost breath against a cold-immune target"]
    assert immune["intake"]["instances"][0]["adjusted"] == 0 and immune["target_resources"]["hit_points"]["current"] == 21
    claw = by["a claw of two damage types"]
    assert [p["type"] for p in claw["damage"]["parts"]] == ["slashing", "cold"] and claw["check"]["total"] == 18
    bite = by["a giant centipede's bite poisons"]
    assert bite["check"]["success"] is True and bite["conditions"] == ["poisoned"]
    assert by["a bite that misses does not poison"]["conditions"] == []
    zombie = by["a zombie cannot be poisoned"]
    assert zombie["check"]["success"] is True and zombie["conditions"] == []
    assert by["a poisoned attacker has disadvantage"]["check"]["tags"] == ["disadvantage"]
    assert by["a prone target: melee attacks have advantage"]["check"]["tags"] == ["advantage"]
    assert by["a prone target: ranged attacks have disadvantage"]["check"]["tags"] == ["disadvantage"]
    assert by["a poisoned attacker and a prone target cancel"]["check"]["tags"] == []
    assert by["a blinded target"]["check"]["tags"] == ["advantage"]
    assert by["an invisible target"]["check"]["tags"] == ["disadvantage"]
    assert by["a restrained target"]["check"]["tags"] == ["advantage"]
    para = by["a paralyzed target: a melee hit is a critical hit"]
    assert para["check"]["success"] is True and para["check"]["tags"] == ["advantage", "critical_hit", "critical_on_hit"]
    assert para["damage"]["parts"][0]["expression"] == "(2d6 + ability.dex_mod)"
    para_miss = by["a paralyzed target: a melee miss is not a critical hit"]["check"]
    assert para_miss["success"] is False and para_miss["tags"] == ["advantage", "critical_on_hit"]
    ranged = by["a paralyzed target: a ranged hit is not"]
    assert ranged["check"]["success"] is True and ranged["check"]["tags"] == ["advantage"]
    assert by["an unconscious target: ranged advantage and disadvantage cancel"]["check"]["tags"] == []
    rat = by["a paralyzed target still rolls constitution saves"]["check"]
    assert (rat["name"], rat["total"], rat["success"], rat["tags"]) == ("check.save.con", 20, True, [])  # 20 + 0 vs DC 10
    burst = by["a paralyzed target fails dexterity saves, even on a 20"]
    assert (burst["check"]["total"], burst["check"]["success"], burst["check"]["tags"]) == (25, False, ["automatic_failure"])
    assert burst["intake"]["instances"][0]["amount"] == burst["damage"]["total"]  # full damage
    free = by["the same dexterity save without the condition"]
    assert free["check"]["success"] is True and free["intake"]["instances"][0]["amount"] == free["damage"]["total"] // 2
    fort = by["undead fortitude after an attack"]
    assert fort["check"]["success"] is True and len(fort["intake"]["checks"]) == 1
    assert fort["intake"]["checks"][0]["name"] == "check.save.con"
    assert fort["intake"]["checks"][0]["target_number"] == 5 + fort["intake"]["total"]
    saved = fort["intake"]["checks"][0]["success"]
    assert fort["target_resources"]["hit_points"]["current"] == (1 if saved else 0)
    assert fort["intake"]["tags"] == (["undead_fortitude"] if saved else [])
    crit_fort = by["a critical hit skips undead fortitude"]
    assert "critical_hit" in crit_fort["check"]["tags"] and crit_fort["intake"]["checks"] == []
    assert crit_fort["target_resources"]["hit_points"]["current"] == 0
    return {
        "description": (
            "Compose srd52 from the default registry. The actor and target are each a ready-made unit "
            "({\"ready_made\": name, \"conditions\"?: [names]}, created with its name as id, then given each listed "
            "condition with add_condition) or unit data. Call actor.act(name, target, "
            "modifiers?) with a fresh Xoshiro128StarStar generator from seed. Results give the action result "
            "and target_resources, the target's resolved resources afterwards. See spec/srd52.md."
        ),
        "cases": cases,
    }


def T52(tags: list[str], **fields: Any) -> dict[str, Any]:
    return {"id": "target", "tags": tags, "stats": {"hit_point_maximum": {"base": 40}}, **fields}


SRD_DAMAGE_CASES: list[tuple[str, dict, list, list, int, int]] = [
    # name, target, instances, expected adjusted amounts, hit points after, temporary hit points after
    ("the SRD's worked example", T52(["resistance.all", "vulnerability.fire"], modifiers=[M("aura", "add", "-5", target="#damage_taken")]),
     [IN("fire", 28)], [22], 18, 0),
    ("immunity", R("zombie"), [IN("poison", 10)], [0], 15, 0),
    ("immunity is to one type", R("zombie"), [IN("poison", 10), IN("slashing", 4)], [0, 4], 11, 0),
    ("vulnerability", R("skeleton"), [IN("bludgeoning", 5)], [10], 3, 0),
    ("resistance rounds down", T52(["resistance.fire"]), [IN("fire", 7)], [3], 37, 0),
    ("resistance then vulnerability", T52(["resistance.cold", "vulnerability.cold"]), [IN("cold", 7)], [6], 34, 0),
    ("resistance to all damage", T52(["resistance.all"]), [IN("fire", 5), IN("psychic", 9)], [2, 4], 34, 0),
    ("immunity wins over vulnerability", T52(["immunity.fire", "vulnerability.fire"]), [IN("fire", 9)], [0], 40, 0),
    ("defenses apply before temporary hit points", T52(["resistance.fire"], resources={"temporary_hit_points": {"current": 5}}),
     [IN("fire", 12)], [6], 39, 0),
    ("temporary hit points are lost first", T52([], resources={"temporary_hit_points": {"current": 8}}), [IN("acid", 5)], [5], 40, 3),
    ("petrified: resistance to all damage", T52([], conditions=["petrified"]), [IN("fire", 9), IN("slashing", 4)], [4, 2], 34, 0),
]
SRD_FORTITUDE_CASES: list[tuple[str, dict, list, list, int, int, list]] = [
    # name, target, instances, tags, seed, hit points after, number of checks
    ("undead fortitude: a successful save leaves 1 hit point", R("zombie"), [IN("slashing", 15)], [], 5, 1, 1),
    ("undead fortitude: a failed save", R("zombie"), [IN("slashing", 15)], [], 42, 0, 1),
    ("undead fortitude: not against radiant damage", R("zombie"), [IN("slashing", 10), IN("radiant", 5)], [], 5, 0, 0),
    ("undead fortitude: not against a critical hit", R("zombie"), [IN("slashing", 15)], ["critical_hit"], 5, 0, 0),
    ("undead fortitude: only when dropping to 0", R("zombie"), [IN("slashing", 14)], [], 5, 1, 0),
    ("undead fortitude: not for a zombie already at 0", LOW_ZOMBIE(0), [IN("slashing", 3)], [], 5, 0, 0),
    ("undead fortitude: radiant damage that was fully resisted counts as none",
     {**LOW_ZOMBIE(15), "tags": ["immunity.radiant", "immunity.poison", "size.medium", "trait.undead_fortitude", "undead"]},
     [IN("slashing", 15), IN("radiant", 5)], [], 5, 1, 1),
]


def srd_damage_vectors() -> dict[str, Any]:
    cases = []
    for name, target, instances, adjusted, hp, thp in SRD_DAMAGE_CASES:
        u = srd_actor(target)
        result = u.take_damage(instances)
        res = u.resolve()["resources"]
        got = ([i["adjusted"] for i in result["instances"]], res["hit_points"]["current"], res["temporary_hit_points"]["current"])
        assert got == (adjusted, hp, thp), f"{name}: reference gives {got}, expected {(adjusted, hp, thp)}"
        cases.append({"name": name, "target": target, "instances": instances,
                      "result": {"intake": result, "hit_points": hp, "temporary_hit_points": thp}})
    for name, target, instances, tags, seed, hp, checks in SRD_FORTITUDE_CASES:
        u = srd_actor(target)
        result = u.take_damage(instances, tags, ref.Xoshiro128StarStar(seed))
        res = u.resolve()["resources"]
        assert (res["hit_points"]["current"], len(result["checks"])) == (hp, checks), f"{name}: {res['hit_points']}, {result['checks']}"
        if checks:
            check = result["checks"][0]
            assert (check["name"], check["target_number"]) == ("check.save.con", 5 + result["total"]), name
            assert check["success"] == (hp == 1) and result["tags"] == (["undead_fortitude"] if hp == 1 else []), name
            hp_change = next(c for c in result["changes"] if c["resource"] == "hit_points")
            assert hp_change["after"] == hp and hp_change["applied"] == hp - hp_change["before"], name
        cases.append({"name": name, "target": target, "instances": instances, "tags": tags, "seed": seed,
                      "result": {"intake": result, "hit_points": hp, "temporary_hit_points": res["temporary_hit_points"]["current"]}})
    return {
        "description": (
            "Compose srd52 from the default registry. The target is a ready-made unit ({\"ready_made\": name}, "
            "created with its name as id, then given its listed conditions) or unit data. Call "
            "target.take_damage(instances, tags?, rng?), with a fresh Xoshiro128StarStar generator from seed when "
            "seed is given. Results give the intake result and the current hit_points and temporary_hit_points "
            "afterwards. See spec/srd52.md."
        ),
        "cases": cases,
    }


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# characters/srd52.json
# ---------------------------------------------------------------------------


def PC(classes: str, scores: tuple[int, ...], **fields: Any) -> dict[str, Any]:
    """A character: PC("Paladin 3 / Rogue 4", (16, 10, 14, 8, 12, 15), ...)."""
    parts = []
    for text in classes.split(" / "):
        text, _, subclass = text.partition(":")
        name, level = text.split()
        parts.append({"class": name, "subclass": subclass, "level": int(level)})
    return {"classes": parts, "abilities": dict(zip(ABBRS, scores)), **fields}


def ATK(name: str, mode: str, bonus: int, damage: str, kind: str, two_handed: str | None = None) -> dict[str, Any]:
    return {"name": name, "mode": mode, "attack_bonus": bonus, "damage": damage, "damage_type": kind, "two_handed_damage": two_handed}


def FIST(bonus: int, damage: str) -> dict[str, Any]:
    return ATK("Unarmed Strike", "melee", bonus, damage, "bludgeoning")


def SL(*totals: int, **used: int) -> dict[str, Any]:
    return {str(i): {"total": n, "used": used.get(f"u{i}", 0)} for i, n in enumerate(totals, 1)}


ALL_ARMOR = ["light", "medium", "heavy", "shield"]
WARRIOR = {"armor_training": ALL_ARMOR, "weapon_proficiencies": ["simple", "martial"]}
MONK_WEAPONS = ["simple", "Martial weapons that have the Light property"]
ROGUE_WEAPONS = ["simple", "Martial weapons that have the Finesse or Light property"]

CHARACTER_CASES: list[tuple[str, dict, dict]] = [
    # name, character, the numbers the case is about (worked out by hand from the SRD 5.2.1)
    ("heavy armor, a Shield, and a Versatile weapon in one hand",
     PC("Fighter 1", (16, 14, 14, 8, 10, 12), saves=["str", "con"], skills={"athletics": 1, "perception": 1},
        equipped=["Chain Mail", "Shield", "Longsword", "Javelin"], **WARRIOR),
     {"level": 1, "proficiency_bonus": 2, "armor_class": 18, "initiative": 2, "passive_perception": 12,
      "saves": {"str": 5, "dex": 2, "con": 4, "int": -1, "wis": 0, "cha": 1},
      "hit_dice": [{"die": 10, "total": 1, "left": 1}], "spell_slots": {}, "pact_slots": None, "spellcasting": [],
      "attacks": [ATK("Longsword", "melee", 5, "1d8+3", "slashing"), ATK("Javelin", "melee", 5, "1d6+3", "piercing"),
                  ATK("Javelin", "thrown", 5, "1d6+3", "piercing"), FIST(5, "4")]}),
    ("a Versatile weapon in two hands, and a bow with low Dexterity",
     PC("Fighter 5", (18, 8, 14, 10, 10, 10), equipped=["Plate Armor", "Longsword", "Greatsword", "Longbow"], **WARRIOR),
     {"armor_class": 18, "initiative": -1,
      "attacks": [ATK("Longsword", "melee", 7, "1d8+4", "slashing", "1d10+4"), ATK("Greatsword", "melee", 7, "2d6+4", "slashing"),
                  ATK("Longbow", "ranged", 2, "1d8-1", "piercing"), FIST(7, "5")]}),
    ("no armor, and an Unarmed Strike that deals 0 damage",
     PC("Wizard 1", (8, 14, 12, 16, 10, 10), saves=["int", "wis"], weapon_proficiencies=["simple"], equipped=["Dagger", "Quarterstaff"]),
     {"armor_class": 12, "spell_slots": SL(2), "spellcasting": [{"class": "Wizard", "ability": "int", "save_dc": 13, "attack_bonus": 5}],
      "attacks": [ATK("Dagger", "melee", 4, "1d4+2", "piercing"), ATK("Dagger", "thrown", 4, "1d4+2", "piercing"),
                  ATK("Quarterstaff", "melee", 1, "1d6-1", "bludgeoning", "1d8-1"), FIST(1, "0")]}),
    ("an Unarmed Strike never deals less than 0 damage",
     PC("Wizard 1", (6, 10, 10, 15, 10, 10)), {"armor_class": 10, "attacks": [FIST(0, "0")]}),
    ("a Shield without training gives no AC, but still takes a hand",
     PC("Wizard 1", (12, 14, 12, 16, 10, 10), weapon_proficiencies=["simple"], equipped=["Shield", "Quarterstaff"]),
     {"armor_class": 12, "attacks": [ATK("Quarterstaff", "melee", 3, "1d6+1", "bludgeoning"), FIST(3, "2")]}),
    ("armor without training still gives its AC",
     PC("Wizard 1", (10, 14, 12, 16, 10, 10), equipped=["Scale Mail"]), {"armor_class": 16}),
    ("Light armor, Expertise, and weapons known by a property",
     PC("Rogue 5", (12, 18, 12, 10, 14, 10), saves=["dex", "int"], skills={"stealth": 2, "perception": 2, "acrobatics": 1},
        armor_training=["light"], weapon_proficiencies=ROGUE_WEAPONS,
        equipped=["Studded Leather Armor", "Rapier", "Shortsword", "Greatsword", "Shortbow"]),
     {"proficiency_bonus": 3, "armor_class": 16, "passive_perception": 18,
      "attacks": [ATK("Rapier", "melee", 7, "1d8+4", "piercing"), ATK("Shortsword", "melee", 7, "1d6+4", "piercing"),
                  ATK("Greatsword", "melee", 1, "2d6+1", "slashing"), ATK("Shortbow", "ranged", 7, "1d6+4", "piercing"), FIST(4, "2")]}),
    ("Medium armor adds at most 2 from Dexterity",
     PC("Cleric 3", (14, 16, 12, 10, 16, 10), armor_training=["light", "medium", "shield"], weapon_proficiencies=["simple"],
        equipped=["Scale Mail", "Shield", "Mace"], spell_slots_used={"1": 3}),
     {"armor_class": 18, "initiative": 3, "spell_slots": SL(4, 2, u1=3),
      "attacks": [ATK("Mace", "melee", 4, "1d6+2", "bludgeoning"), FIST(4, "3")]}),
    ("Medium armor takes all of a low Dexterity",
     PC("Cleric 1", (14, 8, 12, 10, 16, 10), armor_training=["light", "medium", "shield"], equipped=["Hide Armor"]), {"armor_class": 11}),
    ("a Barbarian's Unarmored Defense, with a Shield",
     PC("Barbarian 5", (18, 14, 16, 8, 10, 10), equipped=["Shield", "Handaxe"], **WARRIOR),
     {"armor_class": 17, "attacks": [ATK("Handaxe", "melee", 7, "1d6+4", "slashing"), ATK("Handaxe", "thrown", 7, "1d6+4", "slashing"), FIST(7, "5")]}),
    ("Unarmored Defense isn't used if it's worse",
     PC("Barbarian 1", (16, 14, 8, 10, 10, 10), equipped=["Greataxe"], **WARRIOR),
     {"armor_class": 12, "attacks": [ATK("Greataxe", "melee", 5, "1d12+3", "slashing"), FIST(5, "4")]}),
    ("Unarmored Defense stops in armor",
     PC("Barbarian 1", (16, 14, 18, 10, 10, 10), equipped=["Leather Armor"], **WARRIOR), {"armor_class": 13}),
    ("Martial Arts at level 1",
     PC("Monk 1", (10, 16, 12, 10, 15, 10), weapon_proficiencies=MONK_WEAPONS, equipped=["Quarterstaff", "Dagger", "Longsword", "Shortbow"]),
     {"armor_class": 15,
      "attacks": [ATK("Quarterstaff", "melee", 5, "1d6+3", "bludgeoning", "1d8+3"), ATK("Dagger", "melee", 5, "1d6+3", "piercing"),
                  ATK("Dagger", "thrown", 5, "1d6+3", "piercing"), ATK("Longsword", "melee", 0, "1d8", "slashing", "1d10"),
                  ATK("Shortbow", "ranged", 5, "1d6+3", "piercing"), FIST(5, "1d6+3")]}),
    ("Martial Arts' die grows past a weapon's",
     PC("Monk 5", (10, 18, 12, 10, 16, 10), weapon_proficiencies=MONK_WEAPONS, equipped=["Spear", "Scimitar"]),
     {"armor_class": 17,
      "attacks": [ATK("Spear", "melee", 7, "1d8+4", "piercing"), ATK("Spear", "thrown", 7, "1d8+4", "piercing"),
                  ATK("Scimitar", "melee", 7, "1d8+4", "slashing"), FIST(7, "1d8+4")]}),
    ("Martial Arts with more Strength than Dexterity, by Monk level",
     PC("Monk 11 / Fighter 6", (18, 14, 12, 10, 16, 10), equipped=["Mace"], **WARRIOR),
     {"proficiency_bonus": 6, "attacks": [ATK("Mace", "melee", 10, "1d10+4", "bludgeoning"), FIST(10, "1d10+4")]}),
    ("Martial Arts at level 17", PC("Monk 17", (10, 20, 12, 10, 18, 10)), {"armor_class": 19, "attacks": [FIST(11, "1d12+5")]}),
    ("a Shield stops a Monk's Unarmored Defense and Martial Arts",
     PC("Monk 5", (10, 18, 12, 10, 16, 10), armor_training=["shield"], weapon_proficiencies=MONK_WEAPONS, equipped=["Shield", "Spear", "Dagger"]),
     {"armor_class": 16,
      "attacks": [ATK("Spear", "melee", 3, "1d6", "piercing"), ATK("Spear", "thrown", 3, "1d6", "piercing"),
                  ATK("Dagger", "melee", 7, "1d4+4", "piercing"), ATK("Dagger", "thrown", 7, "1d4+4", "piercing"), FIST(3, "1")]}),
    ("armor stops a Monk's Unarmored Defense and Martial Arts",
     PC("Monk 5", (10, 18, 12, 10, 16, 10), weapon_proficiencies=MONK_WEAPONS, equipped=["Leather Armor", "Quarterstaff"]),
     {"armor_class": 15, "attacks": [ATK("Quarterstaff", "melee", 3, "1d6", "bludgeoning", "1d8"), FIST(3, "1")]}),
    ("Draconic Resilience", PC("Sorcerer 3:Draconic Sorcery", (8, 14, 14, 10, 10, 16)), {"armor_class": 15, "spell_slots": SL(4, 2)}),
    ("Draconic Resilience needs its subclass", PC("Sorcerer 3", (8, 14, 14, 10, 10, 16)), {"armor_class": 12}),
    ("Finesse takes the higher of Strength and Dexterity, and damage without dice",
     PC("Fighter 3", (16, 12, 14, 10, 10, 10), equipped=["Dart", "Rapier", "Blowgun"], **WARRIOR),
     {"attacks": [ATK("Dart", "ranged", 5, "1d4+3", "piercing"), ATK("Rapier", "melee", 5, "1d8+3", "piercing"),
                  ATK("Blowgun", "ranged", 3, "2", "piercing"), FIST(5, "4")]}),
    ("a weapon known by its name",
     PC("Wizard 4", (16, 10, 14, 16, 10, 10), weapon_proficiencies=["simple", "Longsword"], equipped=["Longsword", "Greatsword"]),
     {"attacks": [ATK("Longsword", "melee", 5, "1d8+3", "slashing", "1d10+3"), ATK("Greatsword", "melee", 3, "2d6+3", "slashing"), FIST(5, "4")]}),
    ("bonuses for what isn't covered",
     PC("Fighter 1", (16, 14, 14, 8, 10, 12), equipped=["Chain Mail"], armor_class_bonus=1, initiative_bonus=3, **WARRIOR),
     {"armor_class": 17, "initiative": 5}),
    ("half casters round up one by one, and Hit Point Dice add up",
     PC("Paladin 3 / Ranger 3 / Rogue 4", (16, 13, 14, 8, 13, 15), hit_dice_used={"10": 9, "8": 1}, **WARRIOR),
     {"level": 10, "proficiency_bonus": 4, "spell_slots": SL(4, 3), "pact_slots": None,
      "hit_dice": [{"die": 10, "total": 6, "left": 0}, {"die": 8, "total": 4, "left": 3}],
      "spellcasting": [{"class": "Paladin", "ability": "cha", "save_dc": 14, "attack_bonus": 6},
                       {"class": "Ranger", "ability": "wis", "save_dc": 13, "attack_bonus": 5}]}),
    ("a half caster has slots from level 1", PC("Paladin 1", (16, 10, 14, 8, 12, 15)), {"spell_slots": SL(2)}),
    ("Pact Magic stays apart from other slots",
     PC("Warlock 5 / Bard 4", (8, 14, 12, 10, 10, 18), spell_slots_used={"1": 2, "2": 9}, pact_slots_used=1),
     {"spell_slots": SL(4, 3, u1=2, u2=3), "pact_slots": {"level": 3, "total": 2, "used": 1},
      "spellcasting": [{"class": "Warlock", "ability": "cha", "save_dc": 16, "attack_bonus": 8},
                       {"class": "Bard", "ability": "cha", "save_dc": 16, "attack_bonus": 8}]}),
    ("a level 20 caster", PC("Wizard 20", (8, 14, 14, 20, 12, 10)),
     {"proficiency_bonus": 6, "spell_slots": SL(4, 3, 3, 3, 3, 2, 2, 1, 1),
      "spellcasting": [{"class": "Wizard", "ability": "int", "save_dc": 19, "attack_bonus": 11}]}),
]


def character_vectors() -> dict[str, Any]:
    cases = []
    for name, character, expected in CHARACTER_CASES:
        result = characters.numbers(character)
        got = {k: result[k] for k in expected}
        assert got == expected, f"{name}: reference gives {got}, expected {expected}"
        cases.append({"name": name, "character": character, "result": result})
    return {
        "description": (
            "Work out the numbers on a fifth edition character sheet from the character's choices. Classes "
            "and equipment are named as in the SRD 5.2.1 and have its numbers. See spec/characters.md."
        ),
        "cases": cases,
    }


FILES = {
    "rng/xoshiro128starstar.json": xoshiro_vectors,
    "rng/int-between.json": int_between_vectors,
    "dice/parse.json": parse_vectors,
    "dice/evaluate.json": evaluate_vectors,
    "dice/transforms.json": transform_vectors,
    "engine/modifiers.json": modifier_vectors,
    "engine/stats.json": stat_vectors,
    "engine/resources.json": resource_vectors,
    "engine/checks.json": check_vectors,
    "engine/damage.json": damage_vectors,
    "units/resolve.json": resolve_vectors,
    "units/operations.json": operation_vectors,
    "units/checks.json": unit_check_vectors,
    "units/actions.json": action_vectors,
    "units/damage.json": take_damage_vectors,
    "units/conditions.json": condition_vectors,
    "rulesets/compose.json": compose_vectors,
    "rulesets/config.json": config_vectors,
    "rulesets/bundled.json": bundled_vectors,
    "rulesets/srd52/template.json": srd_template_vectors,
    "rulesets/srd52/units.json": srd_unit_vectors,
    "rulesets/srd52/checks.json": srd_check_vectors,
    "rulesets/srd52/actions.json": srd_action_vectors,
    "rulesets/srd52/damage.json": srd_damage_vectors,
    "rulesets/srd52/conditions.json": srd_condition_vectors,
    "characters/srd52.json": character_vectors,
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
