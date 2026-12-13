"""Unit templates: definitions shared by units. See ``spec/units.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from tabletopsdk.dice import Expression
from tabletopsdk.engine import Comparator, Stat, StatBlock
from tabletopsdk.engine._common import is_name, parse, require_no_dice
from tabletopsdk.errors import ErrorCode, SpecError

__all__ = ["CheckDefinition", "ResourceDefinition", "UnitTemplate"]

_TEMPLATE_FIELDS = frozenset({"stats", "resources", "checks"})
_RESOURCE_FIELDS = frozenset({"maximum", "minimum"})
_CHECK_FIELDS = frozenset({"roll", "tags", "comparator"})
_TAG_CONTAINERS = (list, tuple, set, frozenset)


def bound(text: object, subject: str) -> Expression:
    """Parse a dice-free resource bound."""
    expression = parse(text, subject, SpecError(ErrorCode.INVALID_DEFINITION, subject=subject))
    require_no_dice(expression, subject)
    return expression


def valid_tags(tags: object) -> bool:
    return isinstance(tags, _TAG_CONTAINERS) and all(is_name(tag) for tag in tags)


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

    def __init__(self, name: str, maximum: str, minimum: str = "0") -> None:
        if not is_name(name) or not isinstance(maximum, str) or not isinstance(minimum, str):
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "maximum", bound(maximum, name))
        object.__setattr__(self, "minimum", bound(minimum, name))

    def to_dict(self) -> dict[str, str]:
        return {"maximum": self.maximum.text, "minimum": self.minimum.text}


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

    __slots__ = ("_checks", "_resources", "_stats")

    def __init__(
        self,
        stats: Iterable[Stat] = (),
        resources: Iterable[ResourceDefinition] = (),
        checks: Iterable[CheckDefinition] = (),
    ) -> None:
        self._stats = _by_name(stats)
        self._resources = _by_name(resources)
        self._checks = _by_name(checks)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> UnitTemplate:
        """Create a template from its serialized form, validating in the order
        ``spec/units.md`` defines."""
        if not isinstance(data, Mapping) or set(data) - _TEMPLATE_FIELDS:
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        stats, resources, checks = (data.get(field, {}) for field in ("stats", "resources", "checks"))
        if not all(isinstance(part, Mapping) for part in (stats, resources, checks)):
            raise SpecError(ErrorCode.INVALID_DEFINITION)
        block = StatBlock.from_dict({"stats": stats})

        resource_list = []
        for name in sorted(resources):
            spec = resources[name]
            if not is_name(name) or not isinstance(spec, Mapping) or set(spec) - _RESOURCE_FIELDS or "maximum" not in spec:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
            resource_list.append(ResourceDefinition(name, spec["maximum"], spec.get("minimum", "0")))

        check_list = []
        for name in sorted(checks):
            spec = checks[name]
            if not is_name(name) or not isinstance(spec, Mapping) or set(spec) - _CHECK_FIELDS:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
            tags = spec.get("tags", [])
            if not isinstance(tags, list):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=name)
            check_list.append(CheckDefinition(name, spec.get("roll"), tags=tags, comparator=spec.get("comparator", Comparator.AT_LEAST)))  # type: ignore[arg-type]
        return cls(block.stats.values(), resource_list, check_list)

    def to_dict(self) -> dict[str, Any]:
        """The normalized form defined in ``spec/units.md``."""
        return {
            "stats": {name: stat.to_dict() for name, stat in self._stats.items()},
            "resources": {name: r.to_dict() for name, r in self._resources.items()},
            "checks": {name: c.to_dict() for name, c in self._checks.items()},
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

    def __repr__(self) -> str:
        return f"UnitTemplate(stats={list(self._stats)}, resources={list(self._resources)}, checks={list(self._checks)})"


def _by_name(items: Iterable[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items:
        if item.name in out:
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=item.name)
        out[item.name] = item
    return {name: out[name] for name in sorted(out)}
