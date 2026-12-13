"""Reference implementation of spec/units.md and spec/rulesets.md (default pipeline only).

A test oracle for ``tools/gen_vectors.py``, transcribing the specification
directly. Builds on ``engine_reference``. Uses only the Python standard library
(see ADR-0002).
"""

from __future__ import annotations

import json
import re
from typing import Any

import engine_reference as eng
from spec_reference import MAX_SAFE, SpecError

RULESET_ID = re.compile(r"[a-z][a-z0-9_]*")
TEMPLATE_FIELDS = {"stats", "resources", "checks"}
RESOURCE_DEF_FIELDS = {"maximum", "minimum"}
CHECK_DEF_FIELDS = {"roll", "tags", "comparator"}
UNIT_FIELDS = {"id", "name", "tags", "stats", "resources", "modifiers"}
RESOURCE_ENTRY_FIELDS = {"current", "maximum", "minimum"}
DOCUMENT_FIELDS = {"id", "name", "version", "license", "extends", *TEMPLATE_FIELDS}
CONFIG_FIELDS = {"ruleset", "overlays"}


def is_tags(value: object) -> bool:
    return isinstance(value, list) and all(eng.is_name(t) for t in value)


def dice_free(text: str, subject: str) -> None:
    node = eng.parse_with_subject(text, subject)
    position = eng.first_dice_position(node)
    if position is not None:
        raise SpecError("dice_not_allowed", position, subject)


def normal_stat(spec: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"base": spec["base"]} if "base" in spec else {"formula": spec["formula"]}
    if spec.get("tags"):
        out["tags"] = sorted(set(spec["tags"]))
    return out


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def make_template(data: Any) -> dict[str, Any]:
    """Validate a template; return its normalized form."""
    if not isinstance(data, dict) or set(data) - TEMPLATE_FIELDS:
        raise SpecError("invalid_definition")
    stats = data.get("stats", {})
    resources = data.get("resources", {})
    checks = data.get("checks", {})
    if not all(isinstance(x, dict) for x in (stats, resources, checks)):
        raise SpecError("invalid_definition")
    eng.make_stat_block({"stats": stats})

    out_resources = {}
    for name in sorted(resources):
        spec = resources[name]
        bad = SpecError("invalid_definition", None, name)
        if not eng.is_name(name) or not isinstance(spec, dict) or set(spec) - RESOURCE_DEF_FIELDS or "maximum" not in spec:
            raise bad
        if not all(isinstance(spec[f], str) for f in spec):
            raise bad
        for field in ("maximum", "minimum"):
            if field in spec:
                dice_free(spec[field], name)
        out_resources[name] = {"maximum": spec["maximum"], "minimum": spec.get("minimum", "0")}

    out_checks = {}
    for name in sorted(checks):
        spec = checks[name]
        bad = SpecError("invalid_definition", None, name)
        if not eng.is_name(name) or not isinstance(spec, dict) or set(spec) - CHECK_DEF_FIELDS:
            raise bad
        if not isinstance(spec.get("roll"), str) or not is_tags(spec.get("tags", [])):
            raise bad
        if spec.get("comparator", "at_least") not in eng.COMPARATORS:
            raise bad
        eng.parse_with_subject(spec["roll"], name)
        out_checks[name] = {
            "roll": spec["roll"],
            "tags": sorted(set(spec.get("tags", []))),
            "comparator": spec.get("comparator", "at_least"),
        }

    return {
        "stats": {name: normal_stat(stats[name]) for name in sorted(stats)},
        "resources": out_resources,
        "checks": out_checks,
    }


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------


class Unit:
    """A unit: validated on creation, mutable, resolved before every operation."""

    def __init__(self, template: dict[str, Any], data: Any) -> None:
        self.template = make_template(template)
        raw_id = data.get("id") if isinstance(data, dict) else None
        bad = SpecError("invalid_definition", None, raw_id if isinstance(raw_id, str) else None)
        if not isinstance(data, dict) or set(data) - UNIT_FIELDS or not eng.is_name(raw_id):
            raise bad
        name = data.get("name", "")
        tags = data.get("tags", [])
        stats = data.get("stats", {})
        resources = data.get("resources", {})
        modifiers = data.get("modifiers", [])
        if not isinstance(name, str) or not is_tags(tags) or not isinstance(stats, dict):
            raise bad
        if not isinstance(resources, dict) or not isinstance(modifiers, list):
            raise bad

        merged = {**self.template["stats"], **stats}
        eng.make_stat_block({"stats": merged})

        for res in sorted(resources):
            spec = resources[res]
            rbad = SpecError("invalid_definition", None, res)
            if not eng.is_name(res) or not isinstance(spec, dict) or set(spec) - RESOURCE_ENTRY_FIELDS:
                raise rbad
            if "current" in spec and not eng.is_safe(spec["current"]):
                raise rbad
            if res not in self.template["resources"] and "maximum" not in spec:
                raise rbad
            if not all(isinstance(spec[f], str) for f in ("maximum", "minimum") if f in spec):
                raise rbad
            for field in ("maximum", "minimum"):
                if field in spec:
                    dice_free(spec[field], res)

        for m in modifiers:
            eng.make_modifier(m)

        self.id = raw_id
        self.name = name
        self.tags = sorted(set(tags))
        self.stats = {n: normal_stat(stats[n]) for n in sorted(stats)}
        self.entries = {
            n: {f: resources[n][f] for f in ("maximum", "minimum") if f in resources[n]} for n in sorted(resources)
        }
        self.current: dict[str, int | None] = {
            n: resources.get(n, {}).get("current") for n in self.resource_names()
        }
        self.modifiers = [dict(m) for m in modifiers]

    def resource_names(self) -> list[str]:
        return sorted(set(self.template["resources"]) | set(self.entries))

    def bounds_text(self, res: str) -> tuple[str, str]:
        definition = self.template["resources"].get(res, {})
        entry = self.entries.get(res, {})
        return entry.get("minimum", definition.get("minimum", "0")), entry.get("maximum", definition.get("maximum"))

    def resolve(self) -> dict[str, Any]:
        merged = {**self.template["stats"], **self.stats}
        stats = eng.resolve_stats({"stats": merged}, self.modifiers)["stats"]
        values = {n: s["value"] for n, s in stats.items()}
        bounds = {}
        for res in self.resource_names():
            minimum_text, maximum_text = self.bounds_text(res)
            minimum = eng.evaluate_dice_free(eng.parse_with_subject(minimum_text, res), values, res)
            maximum = eng.evaluate_dice_free(eng.parse_with_subject(maximum_text, res), values, res)
            if minimum > maximum or maximum - minimum > MAX_SAFE:
                raise SpecError("invalid_definition", None, res)
            bounds[res] = (minimum, maximum)
        resources = {}
        for res, (minimum, maximum) in bounds.items():
            current = self.current[res]
            current = maximum if current is None else max(minimum, min(current, maximum))
            self.current[res] = current
            resources[res] = {"current": current, "minimum": minimum, "maximum": maximum}
        return {"stats": stats, "resources": resources}

    def variables(self) -> dict[str, int]:
        return {n: s["value"] for n, s in self.resolve()["stats"].items()}

    def resource_operation(self, kind: str, res: str, amount: Any) -> dict[str, int]:
        if res not in self.current:
            raise SpecError("unknown_resource", None, res)
        r = self.resolve()["resources"][res]
        result = eng.resource_case({"minimum": r["minimum"], "maximum": r["maximum"], "current": r["current"]}, [{kind: amount}])
        change = result["changes"][0]
        self.current[res] = change["after"]
        return change

    def check(self, name: str, seed: int, target_number: Any = None, modifiers: list | None = None,
              variables: dict | None = None) -> dict[str, Any]:
        definition = self.template["checks"].get(name)
        if definition is None:
            raise SpecError("unknown_check", None, name)
        values = self.variables()
        request: dict[str, Any] = {
            "name": name,
            "roll": definition["roll"],
            "tags": definition["tags"],
            "comparator": definition["comparator"],
            "modifiers": self.modifiers + list(modifiers or []),
            "variables": {**values, **(variables or {})},
        }
        if target_number is not None:
            request["target_number"] = target_number
        return eng.resolve_check(request, seed)

    def add_modifier(self, data: dict[str, Any]) -> None:
        eng.make_modifier(data)
        self.modifiers.append(dict(data))

    def remove_modifier(self, id: str) -> bool:
        for i, m in enumerate(self.modifiers):
            if m["id"] == id:
                del self.modifiers[i]
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        resources = {}
        for res in self.resource_names():
            entry = dict(self.entries.get(res, {}))
            if self.current[res] is not None:
                entry["current"] = self.current[res]
            if entry or res in self.entries:
                resources[res] = entry
        return {
            "id": self.id,
            "name": self.name,
            "tags": self.tags,
            "stats": self.stats,
            "resources": resources,
            "modifiers": [eng.modifier_json(m) for m in self.modifiers],
        }


def run_operations(unit: Unit, operations: list[dict[str, Any]]) -> list[Any]:
    results = []
    for op in operations:
        kind = op["op"]
        if kind == "resolve":
            results.append(unit.resolve())
        elif kind == "variables":
            results.append(unit.variables())
        elif kind in ("change_resource", "set_resource"):
            results.append(unit.resource_operation(kind.split("_")[0], op["resource"], op["amount"]))
        elif kind == "add_modifier":
            unit.add_modifier(op["modifier"])
            results.append(None)
        elif kind == "remove_modifier":
            results.append(unit.remove_modifier(op["id"]))
        else:  # pragma: no cover - generator bug
            raise AssertionError(kind)
    return results


# ---------------------------------------------------------------------------
# Rulesets
# ---------------------------------------------------------------------------


def is_ruleset_id(value: object) -> bool:
    return isinstance(value, str) and RULESET_ID.fullmatch(value) is not None


def validate_document(doc: Any) -> dict[str, Any]:
    raw_id = doc.get("id") if isinstance(doc, dict) else None
    bad = SpecError("invalid_definition", None, raw_id if isinstance(raw_id, str) else None)
    if not isinstance(doc, dict) or set(doc) - DOCUMENT_FIELDS:
        raise bad
    if not is_ruleset_id(raw_id) or not all(isinstance(doc.get(f), str) for f in ("name", "version", "license")):
        raise bad
    parent = doc.get("extends")
    if parent is not None and not is_ruleset_id(parent):
        raise bad
    template = make_template({f: doc[f] for f in TEMPLATE_FIELDS if f in doc})
    return {"id": raw_id, "extends": parent, "template": template}


def register(documents: list[Any]) -> dict[str, dict[str, Any]]:
    registry: dict[str, dict[str, Any]] = {}
    for doc in documents:
        definition = validate_document(doc)
        if definition["id"] in registry:
            raise SpecError("invalid_definition", None, definition["id"])
        registry[definition["id"]] = definition
    return registry


def compose(documents: list[Any], base: str, overlays: list[str]) -> dict[str, Any]:
    registry = register(documents)

    def chain(start: str) -> list[str]:
        seen: list[str] = []
        current: str | None = start
        while current is not None:
            if current not in registry:
                raise SpecError("unknown_ruleset", None, current)
            if current in seen:
                raise SpecError("circular_dependency", None, current)
            seen.append(current)
            current = registry[current]["extends"]
        return seen[::-1]

    components: list[str] = []
    for start in [base, *overlays]:
        for rid in chain(start):
            if rid not in components:
                components.append(rid)
    merged: dict[str, dict[str, Any]] = {f: {} for f in ("stats", "resources", "checks")}
    for rid in components:
        for field in merged:
            merged[field].update(registry[rid]["template"][field])
    template = {f: {n: merged[f][n] for n in sorted(merged[f])} for f in merged}
    return {"components": components, "template": template}


def validate_config(config: Any) -> dict[str, Any]:
    bad = SpecError("invalid_definition", None, "config")
    if not isinstance(config, dict) or set(config) - CONFIG_FIELDS or not is_ruleset_id(config.get("ruleset")):
        raise bad
    overlays = config.get("overlays", [])
    if not isinstance(overlays, list) or not all(is_ruleset_id(o) for o in overlays):
        raise bad
    return {"ruleset": config["ruleset"], "overlays": list(overlays)}


def resolve_config(explicit: Any = None, environment: str | None = None, file: str | None = None) -> dict[str, Any]:
    if explicit is not None:
        return validate_config(explicit)
    if environment:
        if not is_ruleset_id(environment):
            raise SpecError("invalid_definition", None, "config")
        return {"ruleset": environment, "overlays": []}
    if file is not None:
        try:
            parsed = json.loads(file)
        except json.JSONDecodeError:
            raise SpecError("invalid_definition", None, "config") from None
        return validate_config(parsed)
    return {"ruleset": "core", "overlays": []}
