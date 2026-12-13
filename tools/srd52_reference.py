"""Reference implementation of the srd52 ruleset's hooks (spec/srd52.md).

Used only by gen_vectors.py. Hooks attach to the reference pipelines in
engine_reference.py and units_reference.py, after the default behavior of
their stage, in the order spec/srd52.md lists.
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
    """Hooks 2, 5, and 6, in order (orders 100, 110, 120)."""
    natural_results(state)
    automatic_failure(state)
    automatic_critical(state)


def natural_results(state: dict[str, Any]) -> None:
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


def automatic_failure(state: dict[str, Any]) -> None:
    """Hook 5, Saving Throws Affected: automatic_failure fails a check with a target number."""
    if "automatic_failure" in state["tags"] and state["target_number"] is not None:
        state["success"] = False


def automatic_critical(state: dict[str, Any]) -> None:
    """Hook 6, Automatic Critical Hits: a successful attack roll with critical_on_hit."""
    if "attack_roll" in state["request_tags"] and state["success"] is True and "critical_on_hit" in state["tags"]:
        state["tags"].add("critical_hit")


def damage_modify(tags: set[str], parts: list[dict[str, Any]]) -> None:
    """Hook 3, Critical Hits: roll every damage die twice."""
    if "critical_hit" in tags:
        for part in parts:
            part["expression"] = eng.scale_dice(part["expression"], 2)


def intake_adjust(unit: units.Unit, instances: list[dict[str, Any]]) -> None:
    """Hook 4, Immunity, then Resistance (halve, round down), then Vulnerability (double)."""
    tags = set(unit.effective_tags())
    for instance in instances:
        t = instance["type"]
        if f"immunity.{t}" in tags:
            instance["adjusted"] = 0
            continue
        if tags & {f"resistance.{t}", "resistance.all"}:
            instance["adjusted"] //= 2
        if tags & {f"vulnerability.{t}", "vulnerability.all"}:
            instance["adjusted"] *= 2


def intake_apply(unit: units.Unit, intake: dict[str, Any]) -> None:
    """Hook 7, Undead Fortitude."""
    if "trait.undead_fortitude" not in unit.effective_tags():
        return
    change = next((c for c in intake["changes"] if c["resource"] == "hit_points"), None)
    if change is None or not (change["before"] > 0 and change["after"] == 0):
        return
    if any(i["type"] == "radiant" and i["adjusted"] > 0 for i in intake["instances"]):
        return
    if "critical_hit" in intake["request_tags"]:
        return
    check = unit.check_rng("check.save.con", intake["rng"], 5 + intake["total"])
    intake["checks"].append(check)
    if check["success"]:
        bounds = unit.resolve()["resources"]["hit_points"]
        after = max(bounds["minimum"], min(1, bounds["maximum"]))
        unit.current["hit_points"] = after
        change["after"] = after
        change["applied"] = after - change["before"]
        intake["tags"].add("undead_fortitude")


HOOKS = {
    "check": {"modify": check_modify, "evaluate": check_evaluate},
    "damage": {"modify": damage_modify},
    "intake": intake_adjust,
    "intake_apply": intake_apply,
}


def documents() -> list[dict[str, Any]]:
    return [json.loads((ROOT / "rulesets" / rid / "ruleset.json").read_text(encoding="utf-8")) for rid in ("core", "srd52")]


def composed() -> dict[str, Any]:
    return units.compose(documents(), "srd52", [])


def unit(data: dict[str, Any]) -> units.Unit:
    return units.Unit(composed()["template"], data, HOOKS)


def ready_made(name: str, id: str) -> units.Unit:
    return unit({**composed()["units"][name], "id": id})
