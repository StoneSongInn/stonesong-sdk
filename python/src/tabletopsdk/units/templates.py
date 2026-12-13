"""Unit templates: definitions shared by units. See ``spec/units.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from tabletopsdk.dice import Expression
from tabletopsdk.engine import Comparator, Stat, StatBlock
from tabletopsdk.engine._common import is_name, parse, require_no_dice
from tabletopsdk.errors import ErrorCode, SpecError

__all__ = ["ActionDefinition", "ActionPart", "CheckDefinition", "DamageEntry", "ResourceDefinition", "UnitTemplate"]

_TEMPLATE_FIELDS = frozenset({"stats", "resources", "checks", "actions", "damage"})
_RESOURCE_FIELDS = frozenset({"maximum", "minimum", "initial"})
_CHECK_FIELDS = frozenset({"roll", "tags", "comparator"})
_ACTION_FIELDS = frozenset({"check", "against", "damage"})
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


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    """Something a unit does to a target: a check, optionally against a stat of
    the target, then damage parts when it succeeds. See "Actions" in
    ``spec/units.md``."""

    name: str
    check: CheckDefinition
    against: str | None = None
    damage: tuple[ActionPart, ...] = ()

    @classmethod
    def from_dict(cls, name: str, data: Mapping[str, Any]) -> ActionDefinition:
        """Create a definition from its serialized form.

        Raises:
            SpecError: ``invalid_definition`` or a parse error, with the
                action's name as subject.
        """
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if not is_name(name) or not isinstance(data, Mapping) or set(data) - _ACTION_FIELDS or "check" not in data:
            raise invalid
        against, parts = data.get("against"), data.get("damage", [])
        if (against is not None and not is_name(against)) or not isinstance(parts, list):
            raise invalid
        for part in parts:
            if not isinstance(part, Mapping) or set(part) - _PART_FIELDS or not is_damage_type(part.get("type")):
                raise invalid
            tags, when = part.get("tags", []), part.get("when")
            if not isinstance(part.get("roll"), str) or not isinstance(tags, list) or not valid_tags(tags):
                raise invalid
            if when is not None and not is_name(when):
                raise invalid
        check = CheckDefinition.from_dict(name, data["check"])
        damage = tuple(
            ActionPart(part["type"], parse(part["roll"], name, invalid), frozenset(part.get("tags", [])), part.get("when"))
            for part in parts
        )
        return cls(name, check, against, damage)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"check": self.check.to_dict()}
        if self.against is not None:
            out["against"] = self.against
        out["damage"] = [part.to_dict() for part in self.damage]
        return out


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

        >>> from tabletopsdk.units import UnitTemplate
        >>> template = UnitTemplate.from_dict({
        ...     "stats": {"level": {"base": 1}},
        ...     "resources": {"hit_points": {"maximum": "8 + level * 5"}},
        ...     "checks": {"initiative": {"roll": "1d20"}},
        ... })
        >>> sorted(template.resources)
        ['hit_points']
    """

    __slots__ = ("_actions", "_checks", "_damage", "_resources", "_stats")

    def __init__(
        self,
        stats: Iterable[Stat] = (),
        resources: Iterable[ResourceDefinition] = (),
        checks: Iterable[CheckDefinition] = (),
        actions: Iterable[ActionDefinition] = (),
        damage: DamageEntry | None = None,
        *,
        partial: bool = False,
    ) -> None:
        self._stats = _by_name(stats)
        self._resources = _by_name(resources)
        self._checks = _by_name(checks)
        self._actions = _by_name(actions)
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
        stats, resources, checks, actions = (data.get(field, {}) for field in ("stats", "resources", "checks", "actions"))
        damage = data.get("damage")
        if not all(isinstance(part, Mapping) for part in (stats, resources, checks, actions)):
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
        entry = None
        if damage is not None:
            buffers = damage.get("buffers", [])
            if set(damage) - _DAMAGE_FIELDS or not isinstance(buffers, list) or not isinstance(damage.get("resource"), str):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject="damage")
            entry = DamageEntry(damage["resource"], tuple(buffers))
        return cls(block.stats.values(), resource_list, check_list, action_list, entry, partial=partial)

    def to_dict(self) -> dict[str, Any]:
        """The normalized form defined in ``spec/units.md``."""
        return {
            "stats": {name: stat.to_dict() for name, stat in self._stats.items()},
            "resources": {name: r.to_dict() for name, r in self._resources.items()},
            "checks": {name: c.to_dict() for name, c in self._checks.items()},
            "actions": {name: a.to_dict() for name, a in self._actions.items()},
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
    def damage(self) -> DamageEntry | None:
        """Where damage goes, or ``None`` if units of this template cannot take damage."""
        return self._damage

    def __repr__(self) -> str:
        return f"UnitTemplate(stats={list(self._stats)}, resources={list(self._resources)}, checks={list(self._checks)})"


def _by_name(items: Iterable[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items:
        if item.name in out:
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=item.name)
        out[item.name] = item
    return {name: out[name] for name in sorted(out)}
