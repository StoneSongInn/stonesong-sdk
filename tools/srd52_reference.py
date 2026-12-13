"""Reference implementation of the srd52 ruleset's hooks (spec/srd52.md).

Used only by gen_vectors.py. Hooks attach to the reference pipelines in
engine_reference.py and units_reference.py, after the default behavior of
their stage (order 100).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import engine_reference as eng
import spec_reference as ref
import units_reference as units

ROOT = Path(__file__).resolve().parent.parent


def check_modify(state: dict[str, Any]) -> None:
    """Hook 1, Advantage and Disadvantage."""
    tags = state["tags"]
    if "advantage" in tags and "disadvantage" in tags:
        tags -= {"advantage", "disadvantage"}
        return
    mode = "kh1" if "advantage" in tags else "kl1" if "disadvantage" in tags else None
    if mode is None:
        return
    tree = ref.parse(state["base"])
    dice = [n for n in eng.walk(tree) if n.kind == "dice"]
    for index, node in enumerate(dice):
        if node.value == (1, 20, None):
            state["base"] = eng.replace_dice(state["base"], index, f"2d20{mode}")
            return


def check_evaluate(state: dict[str, Any]) -> None:
    """Hook 2, Rolling 20 or 1 (attack rolls only)."""
    if "attack_roll" not in state["request_tags"]:
        return
    term = next((d for d in state["roll"]["dice"] if d["sides"] == 20), None)
    if term is None:
        return
    natural = next(r["value"] for r in term["rolls"] if r["kept"])
    if natural == 20:
        state["tags"].add("critical_hit")
        if state["target_number"] is not None:
            state["success"] = True
    elif natural == 1:
        state["tags"].add("automatic_miss")
        if state["target_number"] is not None:
            state["success"] = False


def damage_modify(tags: set[str], parts: list[dict[str, Any]]) -> None:
    """Hook 3, Critical Hits: roll every damage die twice."""
    if "critical_hit" in tags:
        for part in parts:
            part["expression"] = eng.scale_dice(part["expression"], 2)


def intake_adjust(unit: units.Unit, instances: list[dict[str, Any]]) -> None:
    """Hook 4, Immunity, then Resistance (halve, round down), then Vulnerability (double)."""
    tags = set(unit.tags)
    for instance in instances:
        t = instance["type"]
        if f"immunity.{t}" in tags:
            instance["adjusted"] = 0
            continue
        if tags & {f"resistance.{t}", "resistance.all"}:
            instance["adjusted"] //= 2
        if tags & {f"vulnerability.{t}", "vulnerability.all"}:
            instance["adjusted"] *= 2


HOOKS = {"check": {"modify": check_modify, "evaluate": check_evaluate}, "damage": {"modify": damage_modify}, "intake": intake_adjust}


def documents() -> list[dict[str, Any]]:
    return [json.loads((ROOT / "rulesets" / rid / "ruleset.json").read_text(encoding="utf-8")) for rid in ("core", "srd52")]


def composed() -> dict[str, Any]:
    return units.compose(documents(), "srd52", [])


def unit(data: dict[str, Any]) -> units.Unit:
    return units.Unit(composed()["template"], data, HOOKS)


def ready_made(name: str, id: str) -> units.Unit:
    return unit({**composed()["units"][name], "id": id})
