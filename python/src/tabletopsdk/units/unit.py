"""Units: game entities with stats, resources, modifiers, and checks. See
``spec/units.md``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from tabletopsdk.dice import Expression
from tabletopsdk.engine import (
    CheckRequest,
    CheckResult,
    DamagePart,
    DamageRequest,
    DamageResult,
    Modifier,
    ModifierOutcome,
    Resource,
    ResourceChange,
    Stat,
    StatBlock,
)
from tabletopsdk.engine._common import evaluate_dice_free, is_name, is_safe_int
from tabletopsdk.errors import ErrorCode, SpecError
from tabletopsdk.rng import RandomSource, SystemRandom
from tabletopsdk.rng.source import MAX_SAFE_INTEGER
from tabletopsdk.units.intake import DamageInstance, IntakeResult, Pipelines
from tabletopsdk.units.templates import ActionDefinition, UnitTemplate, bound, valid_tags

__all__ = ["ActionResult", "ResourceEntry", "ResourceState", "Unit", "UnitResolution"]

_UNIT_FIELDS = frozenset({"id", "name", "tags", "stats", "resources", "actions", "modifiers"})
_ENTRY_FIELDS = frozenset({"current", "maximum", "minimum"})


@dataclass(frozen=True, slots=True, init=False)
class ResourceEntry:
    """A unit's own data for one resource: its amount and any bounds that
    replace the template's.

    Raises:
        SpecError: ``invalid_definition``, a parse error, or
            ``dice_not_allowed``, with the resource's name as subject.
    """

    name: str
    current: int | None
    maximum: Expression | None
    minimum: Expression | None

    def __init__(self, name: str, *, current: int | None = None, maximum: str | None = None, minimum: str | None = None) -> None:
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=name if isinstance(name, str) else None)
        if not is_name(name) or (current is not None and not is_safe_int(current)):
            raise invalid
        if not all(text is None or isinstance(text, str) for text in (maximum, minimum)):
            raise invalid
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "current", current)
        object.__setattr__(self, "maximum", None if maximum is None else bound(maximum, name))
        object.__setattr__(self, "minimum", None if minimum is None else bound(minimum, name))


@dataclass(frozen=True, slots=True)
class ResourceState:
    """A resource's resolved amount and bounds."""

    current: int
    minimum: int
    maximum: int

    def to_dict(self) -> dict[str, int]:
        return {"current": self.current, "minimum": self.minimum, "maximum": self.maximum}


@dataclass(frozen=True, slots=True)
class UnitResolution:
    """A unit's resolved stats and resources, each in name order."""

    stats: Mapping[str, ModifierOutcome]
    resources: Mapping[str, ResourceState]

    def to_dict(self) -> dict[str, Any]:
        return {
            "stats": {name: outcome.to_dict() for name, outcome in self.stats.items()},
            "resources": {name: state.to_dict() for name, state in self.resources.items()},
        }


@dataclass(frozen=True, slots=True)
class ActionResult:
    """The outcome of an action: its check, and the damage dealt and taken
    (both ``None`` when no damage was dealt)."""

    check: CheckResult
    damage: DamageResult | None
    intake: IntakeResult | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "check": self.check.to_dict(),
            "damage": None if self.damage is None else self.damage.to_dict(),
            "intake": None if self.intake is None else self.intake.to_dict(),
        }


class Unit:
    """A game entity made from a template and its own data. Mutable.

    Every operation resolves the unit first, so it sees current stats and
    resource bounds.

        >>> from tabletopsdk.units import Unit, UnitTemplate
        >>> template = UnitTemplate.from_dict({
        ...     "stats": {"level": {"base": 2}},
        ...     "resources": {"hit_points": {"maximum": "8 + level * 5"}},
        ... })
        >>> scout = Unit.from_dict({"id": "scout"}, template)
        >>> scout.change_resource("hit_points", -5).after
        13

    Args:
        id: Identifies the unit.
        template: Shared definitions; default an empty template.
        name: Display name.
        tags: Descriptive labels; they do not affect modifier matching.
        stats: Stats added to, or replacing by name, the template's.
        resources: The unit's resource entries.
        actions: Actions added to, or replacing by name, the template's.
        modifiers: Apply to the unit's stats, checks, actions, and damage.
        pipelines: Resolve the unit's checks, damage, and damage taken;
            default a new :class:`Pipelines`.

    Raises:
        SpecError: As ``spec/units.md`` defines for unit validation.
    """

    __slots__ = (
        "_actions", "_block", "_current", "_entries", "_id", "_modifiers", "_name", "_pipelines", "_stats", "_tags",
        "_template",
    )

    def __init__(
        self,
        id: str,
        *,
        template: UnitTemplate | None = None,
        name: str = "",
        tags: Iterable[str] = (),
        stats: Iterable[Stat] = (),
        resources: Iterable[ResourceEntry] = (),
        actions: Iterable[ActionDefinition] = (),
        modifiers: Iterable[Modifier] = (),
        pipelines: Pipelines | None = None,
    ) -> None:
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=id if isinstance(id, str) else None)
        if not is_name(id) or not isinstance(name, str) or not valid_tags(tags):
            raise invalid
        self._template = template if template is not None else UnitTemplate()
        own = StatBlock(stats).stats
        self._block = StatBlock({**self._template.stats, **own}.values())
        entries: dict[str, ResourceEntry] = {}
        for entry in sorted(resources, key=lambda e: e.name):
            if entry.name in entries or (entry.name not in self._template.resources and entry.maximum is None):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=entry.name)
            entries[entry.name] = entry
        self._id = id
        self._name = name
        self._tags = frozenset(tags)
        self._stats = own
        self._entries = entries
        self._actions = {a.name: a for a in sorted(actions, key=lambda a: a.name)}
        self._modifiers = list(modifiers)
        self._pipelines = pipelines if pipelines is not None else Pipelines()
        names = sorted(set(self._template.resources) | set(entries))
        self._current: dict[str, int | None] = {n: entries[n].current if n in entries else None for n in names}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], template: UnitTemplate | None = None, pipelines: Pipelines | None = None) -> Unit:
        """Create a unit from its serialized form, validating in the order
        ``spec/units.md`` defines."""
        template = template if template is not None else UnitTemplate()
        raw_id = data.get("id") if isinstance(data, Mapping) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=raw_id if isinstance(raw_id, str) else None)
        if not isinstance(data, Mapping) or set(data) - _UNIT_FIELDS or not is_name(raw_id):
            raise invalid
        name, tags = data.get("name", ""), data.get("tags", [])
        stats, resources, modifiers = data.get("stats", {}), data.get("resources", {}), data.get("modifiers", [])
        actions = data.get("actions", {})
        if not isinstance(name, str) or not isinstance(tags, list) or not valid_tags(tags) or not isinstance(stats, Mapping):
            raise invalid
        if not isinstance(resources, Mapping) or not isinstance(actions, Mapping) or not isinstance(modifiers, list):
            raise invalid
        own = StatBlock.from_dict({"stats": stats}).stats.values()
        entries = []
        for res in sorted(resources):
            spec = resources[res]
            if not is_name(res) or not isinstance(spec, Mapping) or set(spec) - _ENTRY_FIELDS:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=res)
            if "current" in spec and not is_safe_int(spec["current"]):
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=res)
            if res not in template.resources and "maximum" not in spec:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=res)
            entries.append(ResourceEntry(res, current=spec.get("current"), maximum=spec.get("maximum"), minimum=spec.get("minimum")))
        own_actions = [ActionDefinition.from_dict(action, actions[action]) for action in sorted(actions)]
        parsed_modifiers = [Modifier.from_dict(m) for m in modifiers]
        return cls(raw_id, template=template, name=name, tags=tags, stats=own, resources=entries,
                   actions=own_actions, modifiers=parsed_modifiers, pipelines=pipelines)

    # -- Properties ---------------------------------------------------------

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def tags(self) -> frozenset[str]:
        return self._tags

    @property
    def template(self) -> UnitTemplate:
        return self._template

    @property
    def pipelines(self) -> Pipelines:
        """The pipelines that resolve this unit's checks, damage, and damage
        taken; hooks may be added."""
        return self._pipelines

    @property
    def actions(self) -> Mapping[str, ActionDefinition]:
        """The unit's actions, the template's and its own, by name, in name order."""
        merged = {**self._template.actions, **self._actions}
        return {name: merged[name] for name in sorted(merged)}

    @property
    def modifiers(self) -> tuple[Modifier, ...]:
        return tuple(self._modifiers)

    # -- Operations ---------------------------------------------------------

    def resolve(self) -> UnitResolution:
        """Resolve stats, then resource bounds, then clamp resource amounts."""
        outcomes = self._block.resolve(self._modifiers)
        values = {name: outcome.value for name, outcome in outcomes.items()}
        bounds: dict[str, tuple[int, int, int]] = {}
        for res in self._current:
            minimum_expr, maximum_expr = self._bounds(res)
            minimum = evaluate_dice_free(minimum_expr, values, res)
            maximum = evaluate_dice_free(maximum_expr, values, res)
            if minimum > maximum or maximum - minimum > MAX_SAFE_INTEGER:
                raise SpecError(ErrorCode.INVALID_DEFINITION, subject=res)
            initial = maximum
            definition = self._template.resources.get(res)
            if self._current[res] is None and definition is not None and definition.initial is not None:
                initial = evaluate_dice_free(definition.initial, values, res)
            bounds[res] = (minimum, maximum, initial)
        states = {}
        for res, (minimum, maximum, initial) in bounds.items():
            current = self._current[res]
            current = max(minimum, min(initial if current is None else current, maximum))
            self._current[res] = current
            states[res] = ResourceState(current, minimum, maximum)
        return UnitResolution(outcomes, states)

    def variables(self) -> dict[str, int]:
        """The resolved stat values, by name."""
        return {name: outcome.value for name, outcome in self.resolve().stats.items()}

    def change_resource(self, name: str, amount: int) -> ResourceChange:
        """Add amount (negative to spend) to a resource, clamped to its bounds."""
        return self._resource(name).change(amount)

    def set_resource(self, name: str, amount: int) -> ResourceChange:
        """Set a resource's amount, clamped to its bounds."""
        return self._resource(name).set(amount)

    def check(
        self,
        name: str,
        *,
        target_number: int | None = None,
        modifiers: Iterable[Modifier] = (),
        variables: Mapping[str, int] | None = None,
        rng: RandomSource | None = None,
    ) -> CheckResult:
        """Make the template's check called name, through this unit's pipeline.

        The unit's stats are the check's variables; ``variables`` replace stats
        of the same name. The unit's modifiers come before ``modifiers``.
        """
        definition = self._template.checks.get(name)
        if definition is None:
            raise SpecError(ErrorCode.UNKNOWN_CHECK, subject=name)
        request = CheckRequest(
            name,
            definition.roll.text,
            tags=definition.tags,
            target_number=target_number,
            comparator=definition.comparator,
            modifiers=[*self._modifiers, *modifiers],
            variables={**self.variables(), **(variables or {})},
        )
        return self._pipelines.check.resolve(request, rng)

    def act(
        self,
        name: str,
        target: Unit,
        *,
        modifiers: Iterable[Modifier] = (),
        variables: Mapping[str, int] | None = None,
        rng: RandomSource | None = None,
    ) -> ActionResult:
        """Perform the action called name against target. See "Actions" in
        ``spec/units.md``.

        The check (and any damage) go through this unit's pipelines, with its
        stats as variables (``variables`` replace them) and its modifiers then
        ``modifiers``; the target takes the damage through its own.
        """
        action = self.actions.get(name)
        if action is None:
            raise SpecError(ErrorCode.UNKNOWN_ACTION, subject=name)
        rng = rng or SystemRandom()
        values = self.variables()
        target_values = target.variables()
        target_number = None
        if action.against is not None:
            if action.against not in target_values:
                raise SpecError(ErrorCode.UNKNOWN_VARIABLE, subject=name)
            target_number = target_values[action.against]
        all_modifiers = [*self._modifiers, *modifiers]
        merged = {**values, **(variables or {})}
        definition = action.check
        request = CheckRequest(
            name,
            definition.roll.text,
            tags=definition.tags | {f"vs.{tag}" for tag in target.tags},
            target_number=target_number,
            comparator=definition.comparator,
            modifiers=all_modifiers,
            variables=merged,
        )
        check = self._pipelines.check.resolve(request, rng)
        parts = [p for p in action.damage if p.when is None or p.when in check.tags]
        if not parts or check.success is False:
            return ActionResult(check, None, None)
        damage = self._pipelines.damage.resolve(
            DamageRequest(
                name,
                [DamagePart(p.type, p.roll.text, p.tags) for p in parts],
                tags=check.tags,
                modifiers=all_modifiers,
                variables=merged,
            ),
            rng,
        )
        intake = target.take_damage([DamageInstance(p.type, p.amount) for p in damage.parts])
        return ActionResult(check, damage, intake)

    def take_damage(self, instances: Iterable[DamageInstance | Mapping[str, Any]]) -> IntakeResult:
        """Take damage through this unit's intake pipeline. See "Taking damage"
        in ``spec/units.md``.

        Raises:
            SpecError: ``invalid_definition`` if the template has no damage
                entry; ``invalid_amount`` for an invalid instance.
        """
        if self._template.damage is None:
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=self._id)
        parsed = DamageInstance.parse_all(list(instances) if isinstance(instances, tuple) else instances)
        return self._pipelines.intake.resolve(self, self.resolve(), parsed)

    def add_modifier(self, modifier: Modifier) -> None:
        """Add a modifier after the existing ones."""
        if not isinstance(modifier, Modifier):
            raise TypeError("modifier must be a Modifier")
        self._modifiers.append(modifier)

    def remove_modifier(self, id: str) -> bool:
        """Remove the first modifier with id; return whether one was removed."""
        for index, modifier in enumerate(self._modifiers):
            if modifier.id == id:
                del self._modifiers[index]
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        """The unit's own data, as ``spec/units.md`` defines; does not resolve."""
        resources: dict[str, Any] = {}
        for res, current in self._current.items():
            entry = self._entries.get(res)
            data: dict[str, Any] = {}
            if entry is not None:
                data.update({k: e.text for k, e in (("maximum", entry.maximum), ("minimum", entry.minimum)) if e is not None})
            if current is not None:
                data["current"] = current
            if entry is not None or current is not None:
                resources[res] = data
        return {
            "id": self._id,
            "name": self._name,
            "tags": sorted(self._tags),
            "stats": {name: stat.to_dict() for name, stat in self._stats.items()},
            "resources": resources,
            "actions": {name: action.to_dict() for name, action in self._actions.items()},
            "modifiers": [modifier.to_dict() for modifier in self._modifiers],
        }

    def __repr__(self) -> str:
        return f"Unit(id={self._id!r}, name={self._name!r})"

    # -- Internals ----------------------------------------------------------

    def _bounds(self, res: str) -> tuple[Expression, Expression]:
        definition = self._template.resources.get(res)
        entry = self._entries.get(res)
        minimum = entry.minimum if entry is not None and entry.minimum is not None else None
        maximum = entry.maximum if entry is not None and entry.maximum is not None else None
        if minimum is None:
            minimum = definition.minimum if definition is not None else Expression.parse("0")
        if maximum is None:
            assert definition is not None, "validated on creation"
            maximum = definition.maximum
        return minimum, maximum

    def _resource(self, name: str) -> _TrackedResource:
        """Check the name, resolve, and wrap the resource's resolved state."""
        if name not in self._current:
            raise SpecError(ErrorCode.UNKNOWN_RESOURCE, subject=name)
        state = self.resolve().resources[name]
        return _TrackedResource(self, name, Resource(state.maximum, state.current, state.minimum))


class _TrackedResource:
    """An engine resource whose result is written back to the unit."""

    __slots__ = ("_name", "_resource", "_unit")

    def __init__(self, unit: Unit, name: str, resource: Resource) -> None:
        self._unit, self._name, self._resource = unit, name, resource

    def change(self, amount: int) -> ResourceChange:
        return self._record(self._resource.change(amount))

    def set(self, amount: int) -> ResourceChange:
        return self._record(self._resource.set(amount))

    def _record(self, change: ResourceChange) -> ResourceChange:
        self._unit._current[self._name] = change.after
        return change
