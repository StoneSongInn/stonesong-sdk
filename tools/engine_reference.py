"""Reference implementation of spec/engine.md (default pipeline only).

A test oracle for ``tools/gen_vectors.py``, transcribing the specification
directly. Builds on ``spec_reference`` (expressions and RNG). Uses only the
Python standard library (see ADR-0002).
"""

from __future__ import annotations

from typing import Any

import spec_reference as ref
from spec_reference import MAX_SAFE, SpecError

OPERATIONS = ("set", "add", "multiply", "divide", "minimum", "maximum", "tag")
PHASE = {op: i for i, op in enumerate(OPERATIONS[:-1])} | {"tag": -1}
NUMERIC = ("set", "add")  # operations whose check values may contain dice
COMPARATORS = ("at_least", "greater_than", "at_most", "less_than", "equal")


def is_name(value: object) -> bool:
    return isinstance(value, str) and ref.IDENT_RE.fullmatch(value) is not None


def is_safe(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and -MAX_SAFE <= value <= MAX_SAFE


def walk(node: ref.Node):
    """Yield nodes depth-first, left to right (evaluation order)."""
    yield node
    for child in node.children:
        yield from walk(child)


def first_dice_position(node: ref.Node) -> int | None:
    return next((n.position for n in walk(node) if n.kind == "dice"), None)


def variable_names(node: ref.Node) -> set[str]:
    return {n.value for n in walk(node) if n.kind == "var"}


def parse_with_subject(text: str, subject: str | None) -> ref.Node:
    try:
        return ref.parse(text)
    except SpecError as error:
        raise error.with_subject(subject) from None


def evaluate_dice_free(node: ref.Node, variables: dict[str, int], subject: str) -> int:
    try:
        return ref.Evaluator(ref.Xoshiro128StarStar(0), variables).eval(node)
    except SpecError as error:
        raise error.with_subject(subject) from None


# ---------------------------------------------------------------------------
# Modifiers
# ---------------------------------------------------------------------------

MODIFIER_FIELDS = {"id", "source", "target", "operation", "value", "priority", "group"}


def make_modifier(data: dict[str, Any]) -> dict[str, Any]:
    raw_id = data.get("id")
    subject = raw_id if isinstance(raw_id, str) else None
    def bad() -> SpecError:
        return SpecError("invalid_modifier", None, subject)
    if not isinstance(data, dict) or set(data) - MODIFIER_FIELDS:
        raise bad()
    if not is_name(raw_id):
        raise bad()
    target = data.get("target")
    if not isinstance(target, str) or not is_name(target.removeprefix("#")):
        raise bad()
    if data.get("operation") not in OPERATIONS:
        raise bad()
    source = data.get("source", "")
    if not isinstance(source, str):
        raise bad()
    priority = data.get("priority", 0)
    if not is_safe(priority):
        raise bad()
    group = data.get("group")
    if group is not None and not is_name(group):
        raise bad()
    value = data.get("value")
    if not isinstance(value, str):
        raise bad()
    if data["operation"] == "tag":
        if not is_name(value):
            raise bad()
        node = None
    else:
        node = parse_with_subject(value, raw_id)
    return {
        "id": raw_id, "source": source, "target": target, "operation": data["operation"],
        "value": value, "node": node, "priority": priority, "group": group,
    }


def modifier_json(data: dict[str, Any]) -> dict[str, Any]:
    """The serialized form of a valid modifier, with every field present."""
    m = make_modifier(data)
    return {k: m[k] for k in ("id", "source", "target", "operation", "value", "priority", "group")}


def is_damage_type(value: Any) -> bool:
    """A damage type is a name without dots."""
    return is_name(value) and "." not in value


def numeric(modifiers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop tag modifiers, which values and stats ignore."""
    return [m for m in modifiers if m["operation"] != "tag"]


def roll(expression: str, rng: ref.Xoshiro128StarStar, variables: dict[str, int]) -> dict[str, Any]:
    """Evaluate expression with a shared generator; return a RollResult."""
    evaluator = ref.Evaluator(rng, dict(variables))
    total = evaluator.eval(ref.parse(expression))
    return {"expression": expression, "total": total, "dice": evaluator.dice}


def matches(modifier: dict[str, Any], name: str, tags: list[str]) -> bool:
    target = modifier["target"]
    return target == name if not target.startswith("#") else target[1:] in tags


def select(modifiers: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply groups and set-selection. Returns (effective in phase order, suppressed in listed order)."""
    suppressed_ids: set[int] = set()

    def winner(candidates: list[int]) -> int:
        # highest priority, then first listed
        return min(candidates, key=lambda i: (-modifiers[i]["priority"], i))

    groups: dict[str, list[int]] = {}
    for i, m in enumerate(modifiers):
        if m["group"] is not None:
            groups.setdefault(m["group"], []).append(i)
    for members in groups.values():
        keep = winner(members)
        suppressed_ids.update(i for i in members if i != keep)
    sets = [i for i, m in enumerate(modifiers) if m["operation"] == "set" and i not in suppressed_ids]
    if sets:
        keep = winner(sets)
        suppressed_ids.update(i for i in sets if i != keep)
    effective = [i for i in range(len(modifiers)) if i not in suppressed_ids]
    effective.sort(key=lambda i: (PHASE[modifiers[i]["operation"]], i))
    return [modifiers[i] for i in effective], [modifiers[i] for i in sorted(suppressed_ids)]


def apply_phase(value: int, modifier: dict[str, Any], amount: int) -> int:
    op = modifier["operation"]
    if op == "add":
        result = value + amount
    elif op == "multiply":
        result = value * amount
    elif op == "divide":
        if amount <= 0:
            raise SpecError("invalid_modifier", None, modifier["id"])
        result = value // amount
    elif op == "minimum":
        result = max(value, amount)
    elif op == "maximum":
        result = min(value, amount)
    else:
        raise AssertionError(op)
    if not -MAX_SAFE <= result <= MAX_SAFE:
        raise SpecError("overflow", None, modifier["id"])
    return result


def apply_dice_free(base: int, effective: list[dict[str, Any]], variables: dict[str, int]) -> int:
    """Apply effective modifiers (phase order) to base; set replaces base."""
    value = base
    for m in effective:
        amount = evaluate_dice_free(m["node"], variables, m["id"])
        value = amount if m["operation"] == "set" else apply_phase(value, m, amount)
    return value


def modifiers_case(target: dict[str, Any], base: int, modifier_data: list[dict], variables: dict[str, int]) -> dict:
    modifiers = numeric([make_modifier(d) for d in modifier_data])
    matching = [m for m in modifiers if matches(m, target["name"], target.get("tags", []))]
    for m in matching:
        pos = first_dice_position(m["node"])
        if pos is not None:
            raise SpecError("dice_not_allowed", pos, m["id"])
    effective, suppressed = select(matching)
    value = apply_dice_free(base, effective, variables)
    return {"value": value, "applied": [m["id"] for m in effective], "suppressed": [m["id"] for m in suppressed]}


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

STAT_FIELDS = {"base", "formula", "tags"}


def make_stat_block(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(data, dict) or set(data) != {"stats"} or not isinstance(data["stats"], dict):
        raise SpecError("invalid_definition")
    stats: dict[str, dict[str, Any]] = {}
    for name in sorted(data["stats"]):
        spec = data["stats"][name]
        bad = SpecError("invalid_definition", None, name)
        if not is_name(name) or not isinstance(spec, dict) or set(spec) - STAT_FIELDS:
            raise bad
        if ("base" in spec) == ("formula" in spec):
            raise bad
        tags = spec.get("tags", [])
        if not isinstance(tags, list) or not all(is_name(t) for t in tags):
            raise bad
        if "base" in spec:
            if not is_safe(spec["base"]):
                raise bad
            stats[name] = {"base": spec["base"], "node": None, "tags": list(tags)}
        else:
            if not isinstance(spec["formula"], str):
                raise bad
            node = parse_with_subject(spec["formula"], name)
            pos = first_dice_position(node)
            if pos is not None:
                raise SpecError("dice_not_allowed", pos, name)
            stats[name] = {"base": None, "node": node, "tags": list(tags)}
    return stats


def resolve_stats(block_data: dict[str, Any], modifier_data: list[dict]) -> dict[str, Any]:
    stats = make_stat_block(block_data)
    modifiers = numeric([make_modifier(d) for d in modifier_data])
    names = sorted(stats)
    matching = {n: [m for m in modifiers if matches(m, n, stats[n]["tags"])] for n in names}

    # 1. Dice in modifiers.
    for n in names:
        for m in matching[n]:
            pos = first_dice_position(m["node"])
            if pos is not None:
                raise SpecError("dice_not_allowed", pos, m["id"])

    # 2. Cycles.
    deps: dict[str, set[str]] = {}
    for n in names:
        used: set[str] = set()
        if stats[n]["node"] is not None:
            used |= variable_names(stats[n]["node"])
        for m in matching[n]:
            used |= variable_names(m["node"])
        deps[n] = {u for u in used if u in stats}
    on_cycle = sorted(n for n in names if reaches(n, n, deps))
    if on_cycle:
        raise SpecError("circular_dependency", None, on_cycle[0])

    # 3. Evaluation.
    results: dict[str, dict[str, Any]] = {}

    def resolve(n: str) -> int:
        if n in results:
            return results[n]["value"]
        for d in sorted(deps[n]):
            resolve(d)
        variables = {d: results[d]["value"] for d in deps[n]}
        stat = stats[n]
        base = stat["base"] if stat["node"] is None else evaluate_dice_free(stat["node"], variables, n)
        effective, suppressed = select(matching[n])
        value = apply_dice_free(base, effective, variables)
        results[n] = {"value": value, "applied": [m["id"] for m in effective], "suppressed": [m["id"] for m in suppressed]}
        return value

    for n in names:
        resolve(n)
    return {"stats": {n: results[n] for n in names}}


def reaches(start: str, goal: str, deps: dict[str, set[str]]) -> bool:
    seen: set[str] = set()
    stack = list(deps[start])
    while stack:
        n = stack.pop()
        if n == goal:
            return True
        if n not in seen:
            seen.add(n)
            stack.extend(deps[n])
    return False


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


def resource_case(data: dict[str, Any], operations: list[dict[str, int]]) -> dict[str, Any]:
    if not isinstance(data, dict) or set(data) - {"current", "minimum", "maximum"} or "maximum" not in data:
        raise SpecError("invalid_definition")
    minimum = data.get("minimum", 0)
    maximum = data["maximum"]
    current = data.get("current", maximum)
    if not all(is_safe(v) for v in (minimum, maximum, current)) or minimum > maximum or maximum - minimum > MAX_SAFE:
        raise SpecError("invalid_definition")
    current = max(minimum, min(current, maximum))
    initial = current
    changes = []
    for op in operations:
        (kind, amount), = op.items()
        if not is_safe(amount):
            raise SpecError("invalid_amount")
        requested = amount if kind == "change" else amount - current
        if not -MAX_SAFE <= requested <= MAX_SAFE:
            raise SpecError("overflow")
        after = max(minimum, min(current + requested, maximum))
        changes.append({"before": current, "after": after, "requested": requested, "applied": after - current})
        current = after
    return {"initial": initial, "changes": changes}


# ---------------------------------------------------------------------------
# Checks (default pipeline)
# ---------------------------------------------------------------------------

CHECK_FIELDS = {"name", "tags", "roll", "target_number", "comparator", "modifiers", "variables"}


def resolve_check(data: dict[str, Any], seed: int) -> dict[str, Any]:
    return resolve_check_rng(data, ref.Xoshiro128StarStar(seed))


def modify_part(name: str, tags: list[str], modifiers: list[dict[str, Any]], roll_text: str,
                added_tags: set[str]) -> tuple[list, list, str]:
    """Shared modify stage of checks and damage parts: dice checks, selection,
    tags from tag modifiers, and the base expression."""
    matching = [m for m in modifiers if matches(m, name, tags)]
    for m in matching:
        if m["operation"] not in NUMERIC and m["node"] is not None:
            pos = first_dice_position(m["node"])
            if pos is not None:
                raise SpecError("dice_not_allowed", pos, m["id"])
    effective, suppressed = select(matching)
    added_tags.update(m["value"] for m in effective if m["operation"] == "tag")
    set_mod = next((m for m in effective if m["operation"] == "set"), None)
    return effective, suppressed, set_mod["value"] if set_mod else roll_text


def combined(base: str, effective: list[dict[str, Any]]) -> str:
    return f"({base})" + "".join(f" + ({m['value']})" for m in effective if m["operation"] == "add")


def after_roll(total: int, effective: list[dict[str, Any]], variables: dict[str, int]) -> int:
    for m in effective:
        if m["operation"] not in NUMERIC and m["operation"] != "tag":
            total = apply_phase(total, m, evaluate_dice_free(m["node"], variables, m["id"]))
    return total


def resolve_check_rng(data: dict[str, Any], rng: ref.Xoshiro128StarStar, hooks: dict | None = None) -> dict[str, Any]:
    """hooks maps "modify" and "evaluate" to functions of the state, run after the defaults."""
    hooks = hooks or {}
    # Validation (request creation).
    name = data.get("name")
    subject = name if is_name(name) else None
    bad = SpecError("invalid_definition", None, subject)
    if subject is None or set(data) - CHECK_FIELDS:
        raise bad
    tags = data.get("tags", [])
    if not isinstance(tags, list) or not all(is_name(t) for t in tags):
        raise bad
    if not isinstance(data.get("roll"), str):
        raise bad
    target_number = data.get("target_number")
    if target_number is not None and not is_safe(target_number):
        raise bad
    comparator = data.get("comparator", "at_least")
    if comparator not in COMPARATORS:
        raise bad
    parse_with_subject(data["roll"], name)
    modifiers = [make_modifier(d) for d in data.get("modifiers", [])]
    variables = data.get("variables", {})
    if not isinstance(variables, dict) or not all(is_safe(v) for v in variables.values()):
        raise SpecError("invalid_variable", None, name)

    # modify
    added: set[str] = set()
    effective, suppressed, base = modify_part(name, tags, modifiers, data["roll"], added)
    state = {"tags": added, "request_tags": set(tags), "base": base, "target_number": target_number}
    if "modify" in hooks:
        hooks["modify"](state)
    base = state["base"]

    # roll
    expression = combined(base, effective)
    try:
        result = roll(expression, rng, variables)
    except SpecError as error:
        raise error.with_subject(name) from None

    # evaluate
    total = after_roll(result["total"], effective, variables)
    success = margin = None
    if target_number is not None:
        success = {
            "at_least": total >= target_number,
            "greater_than": total > target_number,
            "at_most": total <= target_number,
            "less_than": total < target_number,
            "equal": total == target_number,
        }[comparator]
        margin = total - target_number
        if not -MAX_SAFE <= margin <= MAX_SAFE:
            raise SpecError("overflow", None, name)
    state.update(roll=result, success=success)
    if "evaluate" in hooks:
        hooks["evaluate"](state)
    success = state["success"]

    # finalize
    return {
        "name": name,
        "expression": expression,
        "roll": result,
        "total": total,
        "target_number": target_number,
        "comparator": comparator,
        "success": success,
        "margin": margin,
        "applied": [m["id"] for m in effective],
        "suppressed": [m["id"] for m in suppressed],
        "tags": sorted(added),
    }


# ---------------------------------------------------------------------------
# Damage (default damage pipeline)
# ---------------------------------------------------------------------------

DAMAGE_FIELDS = {"name", "tags", "parts", "modifiers", "variables"}
PART_FIELDS = {"type", "roll", "tags"}


def resolve_damage(data: dict[str, Any], rng: ref.Xoshiro128StarStar, hooks: dict | None = None) -> dict[str, Any]:
    """hooks maps "modify" to a function of (tags, part states), run after the default."""
    hooks = hooks or {}
    name = data.get("name")
    subject = name if is_name(name) else None
    bad = SpecError("invalid_definition", None, subject)
    if subject is None or set(data) - DAMAGE_FIELDS:
        raise bad
    tags = data.get("tags", [])
    if not isinstance(tags, list) or not all(is_name(t) for t in tags):
        raise bad
    parts = data.get("parts")
    if not isinstance(parts, list) or not parts:
        raise bad
    for part in parts:
        if not isinstance(part, dict) or set(part) - PART_FIELDS or not is_damage_type(part.get("type")):
            raise bad
        if not isinstance(part.get("roll"), str):
            raise bad
        part_tags = part.get("tags", [])
        if not isinstance(part_tags, list) or not all(is_name(t) for t in part_tags):
            raise bad
    for part in parts:
        parse_with_subject(part["roll"], name)
    modifiers = [make_modifier(d) for d in data.get("modifiers", [])]
    variables = data.get("variables", {})
    if not isinstance(variables, dict) or not all(is_safe(v) for v in variables.values()):
        raise SpecError("invalid_variable", None, name)

    # modify: per part, base and combined expressions
    added: set[str] = set(tags)
    states = []
    for part in parts:
        part_tags = sorted(set(tags) | set(part.get("tags", [])))
        effective, suppressed, base = modify_part(f"damage.{part['type']}", part_tags, modifiers, part["roll"], added)
        states.append({"part": part, "effective": effective, "suppressed": suppressed, "expression": combined(base, effective)})

    if "modify" in hooks:
        hooks["modify"](added, states)

    # roll: in part order, one generator
    for state in states:
        try:
            state["roll"] = roll(state["expression"], rng, variables)
        except SpecError as error:
            raise error.with_subject(name) from None

    # evaluate
    for state in states:
        state["amount"] = max(0, after_roll(state["roll"]["total"], state["effective"], variables))
    total = sum(state["amount"] for state in states)
    if total > MAX_SAFE:
        raise SpecError("overflow", None, name)

    return {
        "name": name,
        "parts": [
            {
                "type": st["part"]["type"],
                "expression": st["expression"],
                "roll": st["roll"],
                "amount": st["amount"],
                "applied": [m["id"] for m in st["effective"]],
                "suppressed": [m["id"] for m in st["suppressed"]],
            }
            for st in states
        ],
        "total": total,
        "tags": sorted(added),
    }


# ---------------------------------------------------------------------------
# Dice transforms (spec/expressions.md)
# ---------------------------------------------------------------------------


def transform_dice(text: str, fn) -> str:  # noqa: ANN001
    tree = ref.parse(text)
    for node in walk(tree):
        if node.kind == "dice":
            node.value = fn(node.value)
    out = ref.canonical(tree)
    ref.parse(out)
    return out


def scale_dice(text: str, factor: int) -> str:
    if not isinstance(factor, int) or isinstance(factor, bool) or factor < 1:
        raise SpecError("invalid_range")
    return transform_dice(text, lambda v: (v[0] * factor, v[1], v[2]))


def replace_dice(text: str, index: int, term: str) -> str:
    tree = ref.parse(text)
    dice = [n for n in walk(tree) if n.kind == "dice"]
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(dice):
        raise SpecError("invalid_range")
    try:
        replacement = ref.parse(term)
    except SpecError:
        raise SpecError("invalid_range") from None
    if replacement.kind != "dice":
        raise SpecError("invalid_range")
    dice[index].value = replacement.value
    out = ref.canonical(tree)
    ref.parse(out)
    return out
