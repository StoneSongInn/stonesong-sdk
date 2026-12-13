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
import spec_reference as ref
from spec_reference import MAX_SAFE, SpecError

RULESET_ID = re.compile(r"[a-z][a-z0-9_]*")
TEMPLATE_FIELDS = {"stats", "resources", "checks", "actions", "conditions", "damage"}
RESOURCE_DEF_FIELDS = {"maximum", "minimum", "initial"}
ACTION_FIELDS = {"check", "against", "save", "on_success", "damage", "conditions"}
CONDITION_FIELDS = {"modifiers", "incoming", "tags", "includes", "blocked_by"}
ACTION_PART_FIELDS = {"type", "roll", "tags", "when"}
CHECK_DEF_FIELDS = {"roll", "tags", "comparator"}
UNIT_FIELDS = {"id", "name", "tags", "stats", "resources", "actions", "modifiers", "conditions"}
RESOURCE_ENTRY_FIELDS = {"current", "maximum", "minimum"}
DOCUMENT_FIELDS = {"id", "name", "version", "license", "extends", "units", *TEMPLATE_FIELDS}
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


def make_template(data: Any, complete: bool = True) -> dict[str, Any]:
    """Validate a template; return its normalized form. A ruleset document's
    entries are not complete: its damage entry may name inherited resources."""
    if not isinstance(data, dict) or set(data) - TEMPLATE_FIELDS:
        raise SpecError("invalid_definition")
    stats = data.get("stats", {})
    resources = data.get("resources", {})
    checks = data.get("checks", {})
    actions = data.get("actions", {})
    conditions = data.get("conditions", {})
    damage = data.get("damage")
    if not all(isinstance(x, dict) for x in (stats, resources, checks, actions, conditions)):
        raise SpecError("invalid_definition")
    if damage is not None and not isinstance(damage, dict):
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
        for field in ("maximum", "minimum", "initial"):
            if field in spec:
                dice_free(spec[field], name)
        out_resources[name] = {"maximum": spec["maximum"], "minimum": spec.get("minimum", "0")}
        if "initial" in spec:
            out_resources[name]["initial"] = spec["initial"]

    out_checks = {name: make_check_definition(name, checks[name]) for name in sorted(checks)}
    out_actions = make_actions(actions)
    out_conditions = make_conditions(conditions, complete)

    out_damage = None
    if damage is not None:
        bad = SpecError("invalid_definition", None, "damage")
        buffers = damage.get("buffers", [])
        if set(damage) - {"resource", "buffers"} or not isinstance(buffers, list):
            raise bad
        names = [damage.get("resource"), *buffers]
        if not all(eng.is_name(n) and (n in out_resources or not complete) for n in names):
            raise bad
        out_damage = {"resource": damage["resource"], "buffers": list(buffers)}

    return {
        "stats": {name: normal_stat(stats[name]) for name in sorted(stats)},
        "resources": out_resources,
        "checks": out_checks,
        "actions": out_actions,
        "conditions": out_conditions,
        "damage": out_damage,
    }


def make_check_definition(name: Any, spec: Any, subject: str | None = None) -> dict[str, Any]:
    subject = name if subject is None else subject
    bad = SpecError("invalid_definition", None, subject)
    if not eng.is_name(name) or not isinstance(spec, dict) or set(spec) - CHECK_DEF_FIELDS:
        raise bad
    if not isinstance(spec.get("roll"), str) or not is_tags(spec.get("tags", [])):
        raise bad
    if spec.get("comparator", "at_least") not in eng.COMPARATORS:
        raise bad
    eng.parse_with_subject(spec["roll"], subject)
    return {"roll": spec["roll"], "tags": sorted(set(spec.get("tags", []))), "comparator": spec.get("comparator", "at_least")}


def make_actions(actions: dict[str, Any]) -> dict[str, Any]:
    """Validate action definitions in name order; return normalized forms."""
    out = {}
    for name in sorted(actions):
        spec = actions[name]
        bad = SpecError("invalid_definition", None, name)
        if not eng.is_name(name) or not isinstance(spec, dict) or set(spec) - ACTION_FIELDS:
            raise bad
        if ("check" in spec) == ("save" in spec):
            raise bad
        against = spec.get("against")
        save = spec.get("save")
        parts = spec.get("damage", [])
        conditions = spec.get("conditions", [])
        if against is not None and (save is not None or not eng.is_name(against)):
            raise bad
        if "on_success" in spec and (save is None or spec["on_success"] not in ("none", "half")):
            raise bad
        if "save" in spec and (not isinstance(save, dict) or set(save) != {"check", "dc"}
                                 or not eng.is_name(save["check"]) or not isinstance(save["dc"], str)):
            raise bad
        if not isinstance(parts, list) or not is_tags(conditions):
            raise bad
        for part in parts:
            if not isinstance(part, dict) or set(part) - ACTION_PART_FIELDS or not eng.is_damage_type(part.get("type")):
                raise bad
            if not isinstance(part.get("roll"), str) or not is_tags(part.get("tags", [])):
                raise bad
            if part.get("when") is not None and not eng.is_name(part["when"]):
                raise bad
        normal: dict[str, Any] = {}
        if save is None:
            normal["check"] = make_check_definition(name, spec["check"])
            if against is not None:
                normal["against"] = against
        else:
            dice_free(save["dc"], name)
            normal["save"] = {"check": save["check"], "dc": save["dc"]}
            normal["on_success"] = spec.get("on_success", "none")
        for part in parts:
            eng.parse_with_subject(part["roll"], name)
        normal["damage"] = []
        for p in parts:
            part = {"type": p["type"], "roll": p["roll"], "tags": sorted(set(p.get("tags", [])))}
            if p.get("when") is not None:
                part["when"] = p["when"]
            normal["damage"].append(part)
        if conditions:
            normal["conditions"] = sorted(set(conditions))
        out[name] = normal
    return out


def make_conditions(conditions: dict[str, Any], complete: bool = True) -> dict[str, Any]:
    """Validate condition definitions in name order, then includes; return normalized forms."""
    out = {}
    for name in sorted(conditions):
        spec = conditions[name]
        bad = SpecError("invalid_definition", None, name)
        if not eng.is_name(name) or not isinstance(spec, dict) or set(spec) - CONDITION_FIELDS:
            raise bad
        if not all(isinstance(spec.get(f, []), list) for f in ("modifiers", "incoming")):
            raise bad
        if not all(is_tags(spec.get(f, [])) for f in ("tags", "includes", "blocked_by")):
            raise bad
        normal: dict[str, Any] = {}
        for field in ("modifiers", "incoming"):
            normal[field] = [eng.modifier_json(m) for m in spec.get(field, [])]
        for field in ("tags", "includes", "blocked_by"):
            normal[field] = sorted(set(spec.get(field, [])))
        out[name] = normal
    for name in out:
        for included in out[name]["includes"]:
            if included not in out and complete:
                raise SpecError("unknown_condition", None, included)
    if complete:
        for name in out:
            if reaches(out, name, name, set()):
                raise SpecError("circular_dependency", None, name)
    return out


def reaches(conditions: dict[str, Any], start: str, goal: str, seen: set[str]) -> bool:
    for included in conditions[start]["includes"]:
        if included == goal:
            return True
        if included not in seen:
            seen.add(included)
            if reaches(conditions, included, goal, seen):
                return True
    return False


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------


class Unit:
    """A unit: validated on creation, mutable, resolved before every operation."""

    def __init__(self, template: dict[str, Any], data: Any, hooks: dict | None = None) -> None:
        self.hooks = hooks or {}
        self.template = make_template(template)
        raw_id = data.get("id") if isinstance(data, dict) else None
        bad = SpecError("invalid_definition", None, raw_id if isinstance(raw_id, str) else None)
        if not isinstance(data, dict) or set(data) - UNIT_FIELDS or not eng.is_name(raw_id):
            raise bad
        name = data.get("name", "")
        tags = data.get("tags", [])
        stats = data.get("stats", {})
        resources = data.get("resources", {})
        actions = data.get("actions", {})
        modifiers = data.get("modifiers", [])
        conditions = data.get("conditions", [])
        if not isinstance(name, str) or not is_tags(tags) or not isinstance(stats, dict) or not is_tags(conditions):
            raise bad
        if not isinstance(resources, dict) or not isinstance(actions, dict) or not isinstance(modifiers, list):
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

        own_actions = make_actions(actions)
        for m in modifiers:
            eng.make_modifier(m)
        for c in conditions:
            if c not in self.template["conditions"]:
                raise SpecError("unknown_condition", None, c)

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
        self.actions = own_actions
        self.conditions = list(dict.fromkeys(conditions))

    # -- Conditions -------------------------------------------------------

    def active_conditions(self) -> list[str]:
        active: set[str] = set()
        pending = list(self.conditions)
        while pending:
            name = pending.pop()
            if name not in active:
                active.add(name)
                pending.extend(self.template["conditions"][name]["includes"])
        return sorted(active)

    def effective_tags(self) -> list[str]:
        tags = set(self.tags)
        for name in self.active_conditions():
            tags.add(f"condition.{name}")
            tags.update(self.template["conditions"][name]["tags"])
        return sorted(tags)

    def effective_modifiers(self) -> list[dict[str, Any]]:
        out = list(self.modifiers)
        for name in self.active_conditions():
            out.extend(self.template["conditions"][name]["modifiers"])
        return out

    def incoming_modifiers(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for name in self.active_conditions():
            out.extend(self.template["conditions"][name]["incoming"])
        return out

    def add_condition(self, name: str) -> bool:
        definition = self.template["conditions"].get(name)
        if definition is None:
            raise SpecError("unknown_condition", None, name)
        if name in self.conditions or set(definition["blocked_by"]) & set(self.effective_tags()):
            return False
        self.conditions.append(name)
        return True

    def remove_condition(self, name: str) -> bool:
        if name in self.conditions:
            self.conditions.remove(name)
            return True
        return False

    def resource_names(self) -> list[str]:
        return sorted(set(self.template["resources"]) | set(self.entries))

    def bounds_text(self, res: str) -> tuple[str, str]:
        definition = self.template["resources"].get(res, {})
        entry = self.entries.get(res, {})
        return entry.get("minimum", definition.get("minimum", "0")), entry.get("maximum", definition.get("maximum"))

    def resolve(self) -> dict[str, Any]:
        merged = {**self.template["stats"], **self.stats}
        stats = eng.resolve_stats({"stats": merged}, self.effective_modifiers())["stats"]
        values = {n: s["value"] for n, s in stats.items()}
        bounds = {}
        for res in self.resource_names():
            minimum_text, maximum_text = self.bounds_text(res)
            minimum = eng.evaluate_dice_free(eng.parse_with_subject(minimum_text, res), values, res)
            maximum = eng.evaluate_dice_free(eng.parse_with_subject(maximum_text, res), values, res)
            if minimum > maximum or maximum - minimum > MAX_SAFE:
                raise SpecError("invalid_definition", None, res)
            initial = maximum
            initial_text = self.template["resources"].get(res, {}).get("initial")
            if self.current[res] is None and initial_text is not None:
                initial = eng.evaluate_dice_free(eng.parse_with_subject(initial_text, res), values, res)
            bounds[res] = (minimum, maximum, initial)
        resources = {}
        for res, (minimum, maximum, initial) in bounds.items():
            current = self.current[res]
            current = initial if current is None else current
            current = max(minimum, min(current, maximum))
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
        return self.check_rng(name, ref.Xoshiro128StarStar(seed), target_number, modifiers, variables)

    def check_rng(self, name: str, rng: Any, target_number: Any = None, modifiers: list | None = None,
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
            "modifiers": self.effective_modifiers() + list(modifiers or []),
            "variables": {**values, **(variables or {})},
        }
        if target_number is not None:
            request["target_number"] = target_number
        return eng.resolve_check_rng(request, rng, self.hooks.get("check"))

    def all_actions(self) -> dict[str, Any]:
        return {**self.template["actions"], **self.actions}

    def act(self, name: str, target: "Unit", seed: int, modifiers: list | None = None,
            variables: dict | None = None) -> dict[str, Any]:
        action = self.all_actions().get(name)
        if action is None:
            raise SpecError("unknown_action", None, name)
        rng = ref.Xoshiro128StarStar(seed)
        values = self.variables()
        target_values = target.variables()
        for condition in action.get("conditions", []):
            if condition not in target.template["conditions"]:
                raise SpecError("unknown_condition", None, condition)
        merged = {**values, **(variables or {})}
        call_modifiers = list(modifiers or [])
        if "save" in action:
            dc = eng.evaluate_dice_free(eng.parse_with_subject(action["save"]["dc"], name), merged, name)
            check_name = action["save"]["check"]
            definition = target.template["checks"].get(check_name)
            if definition is None:
                raise SpecError("unknown_check", None, check_name)
            request: dict[str, Any] = {
                "name": check_name,
                "roll": definition["roll"],
                "tags": sorted(set(definition["tags"]) | {f"vs.{t}" for t in self.effective_tags()}),
                "comparator": definition["comparator"],
                "modifiers": target.effective_modifiers() + call_modifiers,
                "variables": target_values,
                "target_number": dc,
            }
            check = eng.resolve_check_rng(request, rng, target.hooks.get("check"))
            lands = check["success"] is False
            halve = check["success"] is True and action["on_success"] == "half"
        else:
            target_number = None
            if "against" in action:
                if action["against"] not in target_values:
                    raise SpecError("unknown_variable", None, name)
                target_number = target_values[action["against"]]
            definition = action["check"]
            request = {
                "name": name,
                "roll": definition["roll"],
                "tags": sorted(set(definition["tags"]) | {f"vs.{t}" for t in target.effective_tags()}),
                "comparator": definition["comparator"],
                "modifiers": self.effective_modifiers() + target.incoming_modifiers() + call_modifiers,
                "variables": merged,
            }
            if target_number is not None:
                request["target_number"] = target_number
            check = eng.resolve_check_rng(request, rng, self.hooks.get("check"))
            lands = check["success"] is not False
            halve = False
        damage = intake = None
        parts = [p for p in action["damage"] if p.get("when") is None or p["when"] in check["tags"]]
        if parts and (lands or halve):
            damage = eng.resolve_damage({
                "name": name,
                "tags": check["tags"],
                "parts": [{"type": p["type"], "roll": p["roll"], "tags": p["tags"]} for p in parts],
                "modifiers": self.effective_modifiers() + call_modifiers,
                "variables": merged,
            }, rng, self.hooks.get("damage"))
            instances = [{"type": p["type"], "amount": p["amount"] // 2 if halve else p["amount"]} for p in damage["parts"]]
            intake = target.take_damage(instances, damage["tags"], rng)
        added = []
        if lands:
            for condition in action.get("conditions", []):
                if target.add_condition(condition):
                    added.append(condition)
        return {"check": check, "damage": damage, "intake": intake, "conditions": added}

    def take_damage(self, instances: Any, tags: Any = None, rng: Any = None) -> dict[str, Any]:
        config = self.template["damage"]
        if config is None:
            raise SpecError("invalid_definition", None, self.id)
        tags = [] if tags is None else tags
        if not is_tags(tags):
            raise SpecError("invalid_definition", None, self.id)
        if not isinstance(instances, list) or not all(
            isinstance(i, dict) and set(i) == {"type", "amount"} and eng.is_damage_type(i["type"])
            and eng.is_safe(i["amount"]) and i["amount"] >= 0 for i in instances
        ):
            raise SpecError("invalid_amount")
        state = self.resolve()
        values = {n: s["value"] for n, s in state["stats"].items()}
        modifiers = eng.numeric([eng.make_modifier(m) for m in self.effective_modifiers()])
        adjusted_list = []
        for instance in instances:
            matching = [m for m in modifiers if eng.matches(m, f"damage_taken.{instance['type']}", ["damage_taken"])]
            for m in matching:
                pos = eng.first_dice_position(m["node"])
                if pos is not None:
                    raise SpecError("dice_not_allowed", pos, m["id"])
            effective, _ = eng.select(matching)
            adjusted = max(0, eng.apply_dice_free(instance["amount"], effective, values))
            adjusted_list.append({"type": instance["type"], "amount": instance["amount"], "adjusted": adjusted})
        if "intake" in self.hooks:
            self.hooks["intake"](self, adjusted_list)
        total = sum(i["adjusted"] for i in adjusted_list)
        if total > MAX_SAFE:
            raise SpecError("overflow", None, self.id)
        remaining = total
        changes = []
        for res in [*config["buffers"], config["resource"]]:
            if remaining == 0:
                break
            r = state["resources"][res]
            is_buffer = res != config["resource"]
            take = min(remaining, r["current"] - r["minimum"]) if is_buffer else remaining
            if take == 0:
                continue
            after = max(r["minimum"], r["current"] - take)
            changes.append({"resource": res, "before": r["current"], "after": after, "requested": -take, "applied": after - r["current"]})
            r["current"] = after
            self.current[res] = after
            remaining -= take
        intake = {"instances": adjusted_list, "total": total, "changes": changes, "tags": set(), "checks": [],
                  "request_tags": sorted(set(tags)), "rng": rng}
        if "intake_apply" in self.hooks:
            self.hooks["intake_apply"](self, intake)
        return {"instances": adjusted_list, "total": total, "changes": changes, "tags": sorted(intake["tags"]),
                "checks": intake["checks"]}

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
            "actions": self.actions,
            "modifiers": [eng.modifier_json(m) for m in self.modifiers],
            "conditions": list(self.conditions),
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
        elif kind == "add_condition":
            results.append(unit.add_condition(op["name"]))
        elif kind == "remove_condition":
            results.append(unit.remove_condition(op["name"]))
        elif kind == "active_conditions":
            results.append(unit.active_conditions())
        elif kind == "effective_tags":
            results.append(unit.effective_tags())
        elif kind == "check":
            results.append(unit.check(op["check"], op["seed"], op.get("target_number")))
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
    units = doc.get("units", {})
    if not isinstance(units, dict) or not all(eng.is_name(k) and isinstance(v, dict) and "id" not in v for k, v in units.items()):
        raise bad
    template = make_template({f: doc[f] for f in TEMPLATE_FIELDS if f in doc}, complete=False)
    return {"id": raw_id, "extends": parent, "template": template, "units": units}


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
    merged: dict[str, dict[str, Any]] = {f: {} for f in ("stats", "resources", "checks", "actions", "conditions")}
    damage = None
    units: dict[str, Any] = {}
    for rid in components:
        for field in merged:
            merged[field].update(registry[rid]["template"][field])
        damage = registry[rid]["template"]["damage"] or damage
        units.update(registry[rid]["units"])
    template: dict[str, Any] = {f: {n: merged[f][n] for n in sorted(merged[f])} for f in merged}
    template["damage"] = damage
    template = make_template(template)
    return {"components": components, "template": template, "units": {k: units[k] for k in sorted(units)}}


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
