"""Unit templates: definitions shared by units. See ``spec/units.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from stonesong_sdk.dice import Expression
from stonesong_sdk.engine import Comparator, Modifier, Stat, StatBlock
from stonesong_sdk.engine._common import is_name, parse, require_no_dice
from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = [
    "ActionDefinition",
    "ActionPart",
    "CheckDefinition",
    "ConditionDefinition",
    "DamageEntry",
    "OnSuccess",
    "ResourceDefinition",
    "ActionSave",
    "UnitTemplate",
]

_TEMPLATE_FIELDS = frozenset({"stats", "resources", "checks", "actions", "conditions", "damage"})
_RESOURCE_FIELDS = frozenset({"maximum", "minimum", "initial"})
_CHECK_FIELDS = frozenset({"roll", "tags", "comparator"})
_ACTION_FIELDS = frozenset({"check", "against", "save", "on_success", "damage", "conditions"})
_CONDITION_FIELDS = frozenset({"modifiers", "incoming", "tags", "includes", "blocked_by"})

_PART_FIELDS = frozenset({"type", "roll", "tags", "when"})
_DAMAGE_FIELDS = frozenset({"resource", "buffers"})
_TAG_CONTAINERS = (list, tuple, set, frozenset)


def bound(text: object, subject: str) -> Expression:
    """Parse a dice-free resource bound."""
    expression = parse(text, subject, SpecError(ErrorCode.INVALID_DEFINITION, subject=subject))
    require_no_dice(expression, subject)
    return expression


def valid_tags(tags: object) -> bool:
    return isinstance(tags, _TAG_CONTAINERS) and all(is_name(tag) for tag in tags)


def is_damage_type(value: object) -> bool:
    """A damage type is a name without dots."""
    return is_name(value) and "." not in value  # type: ignore[operator]


@dataclass(frozen=True, slots=True, init=False)
class ResourceDefinition:
    """A resource every unit of a template has, with bounds that are dice-free
    formulas over the unit's stats.

    Raises:
        SpecError: ``invalid_definition``, a parse error, or
            ``dice_not_allowed``, with the resource's name as subject.
    """

    name: str
    maximum: Expression
    minimum: Expression
    initial: Expression | None

    def __init__(self, name: str, maximum: str, minimum: str = "0", initial: str | None = None) -> None:
        if not is_name(name) or not isinstance(maximum, str) or not isinstance(minimum, str):
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if initial is not None and not isinstance(initial, str):
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "maximum", bound(maximum, name))
        object.__setattr__(self, "minimum", bound(minimum, name))
        object.__setattr__(self, "initial", None if initial is None else bound(initial, name))

    def to_dict(self) -> dict[str, str]:
        out = {"maximum": self.maximum.text, "minimum": self.minimum.text}
        if self.initial is not None:
            out["initial"] = self.initial.text
        return out


@dataclass(frozen=True, slots=True, init=False)
class CheckDefinition:
    """A named check: its roll, tags, and comparator.

    Raises:
        SpecError: ``invalid_definition`` or the parse error of ``roll``, with
            the check's name as subject.
    """

    name: str
    roll: Expression
    tags: frozenset[str]
    comparator: Comparator

    def __init__(self, name: str, roll: str, *, tags: Iterable[str] = (), comparator: Comparator = Comparator.AT_LEAST) -> None:
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if not is_name(name) or not isinstance(roll, str) or not valid_tags(tags) or comparator not in list(Comparator):
            raise invalid
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "roll", parse(roll, name, invalid))
        object.__setattr__(self, "tags", frozenset(tags))
        object.__setattr__(self, "comparator", Comparator(comparator))

    def to_dict(self) -> dict[str, Any]:
        return {"roll": self.roll.text, "tags": sorted(self.tags), "comparator": self.comparator.value}


    @classmethod
    def from_dict(cls, name: str, data: Mapping[str, Any], subject: str | None = None) -> CheckDefinition:
        """Create a definition from its serialized form; errors have subject (default name)."""
        subject = name if subject is None else subject
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=subject)
        if not is_name(name) or not isinstance(data, Mapping) or set(data) - _CHECK_FIELDS:
            raise invalid
        tags = data.get("tags", [])
        roll = data.get("roll")
        comparator = data.get("comparator", Comparator.AT_LEAST)
        if not isinstance(tags, list) or not valid_tags(tags) or not isinstance(roll, str) or comparator not in list(Comparator):
            raise invalid
        try:
            return cls(name, roll, tags=tags, comparator=comparator)
        except SpecError as error:
            raise error.with_subject(subject) from None


@dataclass(frozen=True, slots=True)
class ActionPart:
    """A damage part an action deals, optionally only when the check result has the tag ``when``."""

    type: str
    roll: Expression
    tags: frozenset[str] = frozenset()
    when: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": self.type, "roll": self.roll.text, "tags": sorted(self.tags)}
        if self.when is not None:
            out["when"] = self.when
        return out


class OnSuccess(StrEnum):
    """What a save action does when the target's save succeeds."""

    NONE = "none"
    HALF = "half"


@dataclass(frozen=True, slots=True)
class ActionSave:
    """The roll a save action asks of its target: the target's check ``check``
    against a target number from ``dc``, a dice-free formula over the actor's stats."""

    check: str
    dc: Expression

    def to_dict(self) -> dict[str, Any]:
        return {"check": self.check, "dc": self.dc.text}


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    """Something a unit does to a target: a check the actor makes (optionally
    against a stat of the target) or a save the target makes, then damage parts
    and conditions when the action lands. See "Actions" in ``spec/units.md``."""

    name: str
    check: CheckDefinition | None
    against: str | None = None
    damage: tuple[ActionPart, ...] = ()
    save: ActionSave | None = None
    on_success: OnSuccess | None = None
    conditions: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, name: str, data: Mapping[str, Any]) -> ActionDefinition:
        """Create a definition from its serialized form.

        Raises:
            SpecError: ``invalid_definition``, a parse error, or
                ``dice_not_allowed`` (in ``dc``), with the action's name as subject.
        """
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if not is_name(name) or not isinstance(data, Mapping) or set(data) - _ACTION_FIELDS:
            raise invalid
        if ("check" in data) == ("save" in data):
            raise invalid
        against, save, parts = data.get("against"), data.get("save"), data.get("damage", [])
        conditions = data.get("conditions", [])
        if against is not None and (save is not None or not is_name(against)):
            raise invalid
        if "on_success" in data and (save is None or data["on_success"] not in list(OnSuccess)):
            raise invalid
        if "save" in data and (
            not isinstance(save, Mapping) or set(save) != {"check", "dc"} or not is_name(save["check"]) or not isinstance(save["dc"], str)
        ):
            raise invalid
        if not isinstance(parts, list) or not isinstance(conditions, list) or not valid_tags(conditions):
            raise invalid
        for part in parts:
            if not isinstance(part, Mapping) or set(part) - _PART_FIELDS or not is_damage_type(part.get("type")):
                raise invalid
            tags, when = part.get("tags", []), part.get("when")
            if not isinstance(part.get("roll"), str) or not isinstance(tags, list) or not valid_tags(tags):
                raise invalid
            if when is not None and not is_name(when):
                raise invalid
        check = None
        save_definition = None
        if save is None:
            check = CheckDefinition.from_dict(name, data["check"])
        else:
            dc = parse(save["dc"], name, invalid)
            require_no_dice(dc, name)
            save_definition = ActionSave(save["check"], dc)
        damage = tuple(
            ActionPart(part["type"], parse(part["roll"], name, invalid), frozenset(part.get("tags", [])), part.get("when"))
            for part in parts
        )
        on_success = None if save is None else OnSuccess(data.get("on_success", OnSuccess.NONE))
        return cls(name, check, against, damage, save_definition, on_success, tuple(sorted(set(conditions))))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.save is None:
            assert self.check is not None
            out["check"] = self.check.to_dict()
            if self.against is not None:
                out["against"] = self.against
        else:
            out["save"] = self.save.to_dict()
            out["on_success"] = (self.on_success or OnSuccess.NONE).value
        out["damage"] = [part.to_dict() for part in self.damage]
        if self.conditions:
            out["conditions"] = list(self.conditions)
        return out


@dataclass(frozen=True, slots=True)
class ConditionDefinition:
    """A named state a unit can be in: modifiers on the unit (``modifiers``) and
    on attacks against it (``incoming``), effective tags, included conditions,
    and tags that block it. See "Conditions" in ``spec/units.md``."""

    name: str
    modifiers: tuple[Modifier, ...] = ()
    incoming: tuple[Modifier, ...] = ()
    tags: frozenset[str] = frozenset()
    includes: frozenset[str] = frozenset()
    blocked_by: frozenset[str] = frozenset()

    @classmethod
    def from_dict(cls, name: str, data: Mapping[str, Any]) -> ConditionDefinition:
        """Create a definition from its serialized form.

        Raises:
            SpecError: ``invalid_definition`` (subject: the condition), or a
                modifier's error.
        """
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if not is_name(name) or not isinstance(data, Mapping) or set(data) - _CONDITION_FIELDS:
            raise invalid
        if not all(isinstance(data.get(field, []), list) for field in ("modifiers", "incoming", "tags", "includes", "blocked_by")):
            raise invalid
        if not all(valid_tags(data.get(field, [])) for field in ("tags", "includes", "blocked_by")):
            raise invalid
        modifiers = tuple(Modifier.from_dict(m) for m in data.get("modifiers", []))
        incoming = tuple(Modifier.from_dict(m) for m in data.get("incoming", []))
        return cls(
            name, modifiers, incoming,
            frozenset(data.get("tags", [])), frozenset(data.get("includes", [])), frozenset(data.get("blocked_by", [])),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "modifiers": [m.to_dict() for m in self.modifiers],
            "incoming": [m.to_dict() for m in self.incoming],
            "tags": sorted(self.tags),
            "includes": sorted(self.includes),
            "blocked_by": sorted(self.blocked_by),
        }


@dataclass(frozen=True, slots=True)
class DamageEntry:
    """Where damage goes: buffer resources first, in order, then ``resource``."""

    resource: str
    buffers: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"resource": self.resource, "buffers": list(self.buffers)}


class UnitTemplate:
    """Default stats, resource definitions, and check definitions shared by units.

    Immutable. Formulas may name stats that only units define; whether every
    variable exists is checked when a unit is resolved.

        >>> from stonesong_sdk.units import UnitTemplate
        >>> template = UnitTemplate.from_dict({
        ...     "stats": {"level": {"base": 1}},
        ...     "resources": {"hit_points": {"maximum": "8 + level * 5"}},
        ...     "checks": {"initiative": {"roll": "1d20"}},
        ... })
        >>> sorted(template.resources)
        ['hit_points']
    """

    __slots__ = ("_actions", "_checks", "_conditions", "_damage", "_resources", "_stats")

    def __init__(
        self,
        stats: Iterable[Stat] = (),
        resources: Iterable[ResourceDefinition] = (),
        checks: Iterable[CheckDefinition] = (),
        actions: Iterable[ActionDefinition] = (),
        damage: DamageEntry | None = None,
        *,
        conditions: Iterable[ConditionDefinition] = (),
        partial: bool = False,
    ) -> None:
        self._stats = _by_name(stats)
        self._resources = _by_name(resources)
        self._checks = _by_name(checks)
        self._actions = _by_name(actions)
        self._conditions = _by_name(conditions)
        if not partial:
            _check_includes(self._conditions)
        if damage is not None:
            names = [damage.resource, *damage.buffers]
            if not isinstance(damage, DamageEntry) or not all(
                is_name(n) and (partial or n in self._resources) for n in names
            ):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject="damage")
        self._damage = damage

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, partial: bool = False) -> UnitTemplate:
        """Create a template from its serialized form, validating in the order
        ``spec/units.md`` defines. ``partial`` is for a ruleset document's
        entries, whose damage entry may name inherited resources."""
        if not isinstance(data, Mapping) or set(data) - _TEMPLATE_FIELDS:
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        stats, resources, checks, actions, conditions = (
            data.get(field, {}) for field in ("stats", "resources", "checks", "actions", "conditions")
        )
        damage = data.get("damage")
        if not all(isinstance(part, Mapping) for part in (stats, resources, checks, actions, conditions)):
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        if damage is not None and not isinstance(damage, Mapping):
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        block = StatBlock.from_dict({"stats": stats})

        resource_list = []
        for name in sorted(resources):
            spec = resources[name]
            if not is_name(name) or not isinstance(spec, Mapping) or set(spec) - _RESOURCE_FIELDS or "maximum" not in spec:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
            resource_list.append(ResourceDefinition(name, spec["maximum"], spec.get("minimum", "0"), spec.get("initial")))

        check_list = [CheckDefinition.from_dict(name, checks[name]) for name in sorted(checks)]
        action_list = [ActionDefinition.from_dict(name, actions[name]) for name in sorted(actions)]
        condition_list = [ConditionDefinition.from_dict(name, conditions[name]) for name in sorted(conditions)]
        if not partial:
            _check_includes({c.name: c for c in condition_list})
        entry = None
        if damage is not None:
            buffers = damage.get("buffers", [])
            if set(damage) - _DAMAGE_FIELDS or not isinstance(buffers, list) or not isinstance(damage.get("resource"), str):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject="damage")
            entry = DamageEntry(damage["resource"], tuple(buffers))
        return cls(block.stats.values(), resource_list, check_list, action_list, entry, conditions=condition_list, partial=partial)

    def to_dict(self) -> dict[str, Any]:
        """The normalized form defined in ``spec/units.md``."""
        return {
            "stats": {name: stat.to_dict() for name, stat in self._stats.items()},
            "resources": {name: r.to_dict() for name, r in self._resources.items()},
            "checks": {name: c.to_dict() for name, c in self._checks.items()},
            "actions": {name: a.to_dict() for name, a in self._actions.items()},
            "conditions": {name: c.to_dict() for name, c in self._conditions.items()},
            "damage": None if self._damage is None else self._damage.to_dict(),
        }

    @property
    def stats(self) -> Mapping[str, Stat]:
        """Default stats, by name, in name order."""
        return dict(self._stats)

    @property
    def resources(self) -> Mapping[str, ResourceDefinition]:
        """Resource definitions, by name, in name order."""
        return dict(self._resources)

    @property
    def checks(self) -> Mapping[str, CheckDefinition]:
        """Check definitions, by name, in name order."""
        return dict(self._checks)

    @property
    def actions(self) -> Mapping[str, ActionDefinition]:
        """Action definitions, by name, in name order."""
        return dict(self._actions)

    @property
    def conditions(self) -> Mapping[str, ConditionDefinition]:
        """Condition definitions, by name, in name order."""
        return dict(self._conditions)

    @property
    def damage(self) -> DamageEntry | None:
        """Where damage goes, or ``None`` if units of this template cannot take damage."""
        return self._damage

    def __repr__(self) -> str:
        return f"UnitTemplate(stats={list(self._stats)}, resources={list(self._resources)}, checks={list(self._checks)})"


def _check_includes(conditions: Mapping[str, ConditionDefinition]) -> None:
    """Every include is defined (``unknown_condition``), then no condition
    reaches itself (``circular_dependency``, the first in name order)."""
    for condition in conditions.values():
        for included in sorted(condition.includes):
            if included not in conditions:
                raise SpecError(ErrorCode.UNKNOWN_CONDITION, subject=included)
    for name in sorted(conditions):
        pending, seen = list(conditions[name].includes), set()
        while pending:
            current = pending.pop()
            if current == name:
                raise SpecError(ErrorCode.CIRCULAR_DEPENDENCY, subject=name)
            if current not in seen:
                seen.add(current)
                pending.extend(conditions[current].includes)


def _by_name(items: Iterable[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items:
        if item.name in out:
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=item.name)
        out[item.name] = item
    return {name: out[name] for name in sorted(out)}
