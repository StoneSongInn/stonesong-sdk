"""Ruleset documents, compositions, and registries. See ``spec/rulesets.md``."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from stonesong_sdk.engine._common import is_name
from stonesong_sdk.errors import ErrorCode, SpecError
from stonesong_sdk.rulesets.config import Config
from stonesong_sdk.units import Pipelines, Unit, UnitTemplate

__all__ = ["Installer", "Registry", "Ruleset", "RulesetDefinition", "is_ruleset_id"]

#: Adds a ruleset's hooks to a unit's pipelines.
Installer = Callable[[Pipelines], None]

_ID = re.compile(r"[a-z][a-z0-9_]*")
_TEMPLATE_FIELDS = ("stats", "resources", "checks", "actions", "conditions", "damage")
_MAP_FIELDS = ("stats", "resources", "checks", "actions", "conditions")
_FIELDS = frozenset({"id", "name", "version", "license", "extends", "units", *_TEMPLATE_FIELDS})


def is_ruleset_id(value: object) -> bool:
    """Whether value is a valid ruleset id."""
    return isinstance(value, str) and _ID.fullmatch(value) is not None


class RulesetDefinition:
    """A validated ruleset document plus its optional hook installer. Immutable.

    Raises:
        SpecError: ``invalid_definition`` (subject: the ruleset's id), or a
            template error with its own subject.
    """

    __slots__ = ("_extends", "_id", "_install", "_license", "_name", "_template", "_units", "_version")

    def __init__(self, document: Mapping[str, Any], install: Installer | None = None) -> None:
        raw_id = document.get("id") if isinstance(document, Mapping) else None
        invalid = SpecError(ErrorCode.INVALID_DEFINITION, subject=raw_id if isinstance(raw_id, str) else None)
        if not isinstance(document, Mapping) or set(document) - _FIELDS or not is_ruleset_id(raw_id):
            raise invalid
        if not all(isinstance(document.get(field), str) for field in ("name", "version", "license")):
            raise invalid
        extends = document.get("extends")
        if extends is not None and not is_ruleset_id(extends):
            raise invalid
        units = document.get("units", {})
        if not isinstance(units, Mapping) or not all(
            is_name(key) and isinstance(value, Mapping) and "id" not in value for key, value in units.items()
        ):
            raise invalid
        if install is not None and not callable(install):
            raise TypeError("install must be callable")
        self._template = UnitTemplate.from_dict(
            {f: document[f] for f in _TEMPLATE_FIELDS if f in document}, partial=True
        )
        self._units: dict[str, dict[str, Any]] = {key: dict(units[key]) for key in sorted(units)}
        self._id: str = raw_id
        self._name: str = document["name"]
        self._version: str = document["version"]
        self._license: str = document["license"]
        self._extends: str | None = extends
        self._install = install

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def version(self) -> str:
        return self._version

    @property
    def license(self) -> str:
        """SPDX identifier of the content's license."""
        return self._license

    @property
    def extends(self) -> str | None:
        return self._extends

    @property
    def template(self) -> UnitTemplate:
        return self._template

    @property
    def install(self) -> Installer | None:
        return self._install

    @property
    def units(self) -> Mapping[str, Mapping[str, Any]]:
        """Ready-made unit data by name, in name order (not yet validated)."""
        return dict(self._units)

    def to_dict(self) -> dict[str, Any]:
        """The document, with the template in normalized form."""
        return {
            "id": self._id, "name": self._name, "version": self._version, "license": self._license,
            "extends": self._extends, **self._template.to_dict(), "units": dict(self._units),
        }

    def __repr__(self) -> str:
        return f"RulesetDefinition(id={self._id!r})"


class Ruleset:
    """A composition of rulesets in use: merged template, pipelines, and ready-made units.

        >>> from stonesong_sdk.rulesets import default_registry
        >>> ruleset = default_registry().compose("core")
        >>> ruleset.components
        ('core',)
    """

    __slots__ = ("_components", "_installers", "_template", "_units")

    def __init__(self, components: Iterable[RulesetDefinition]) -> None:
        definitions = list(components)
        merged: dict[str, Any] = {field: {} for field in _MAP_FIELDS}
        merged["damage"] = None
        units: dict[str, dict[str, Any]] = {}
        for definition in definitions:
            data = definition.template.to_dict()
            for field in _MAP_FIELDS:
                merged[field].update(data[field])
            merged["damage"] = data["damage"] or merged["damage"]
            units.update(definition.units)
        self._components = tuple(d.id for d in definitions)
        self._template = UnitTemplate.from_dict(merged)
        self._installers = [d.install for d in definitions if d.install is not None]
        self._units = {key: units[key] for key in sorted(units)}

    @property
    def components(self) -> tuple[str, ...]:
        """The component ruleset ids, in composition order."""
        return self._components

    @property
    def template(self) -> UnitTemplate:
        """The merged unit template."""
        return self._template

    @property
    def units(self) -> Mapping[str, Mapping[str, Any]]:
        """Ready-made unit data by name, in name order."""
        return dict(self._units)

    def pipelines(self) -> Pipelines:
        """New pipelines with every component's hooks, in composition order."""
        pipelines = Pipelines()
        for install in self._installers:
            install(pipelines)
        return pipelines

    def create_unit(self, data: Mapping[str, Any]) -> Unit:
        """Create a unit from serialized data with this ruleset's template and new pipelines."""
        return Unit.from_dict(data, self._template, self.pipelines())

    def unit(self, name: str, id: str) -> Unit:
        """Create a unit with the given id from the ready-made unit called name.

        Raises:
            SpecError: ``unknown_unit`` (subject: name), or a unit validation error.
        """
        data = self._units.get(name)
        if data is None:
            raise SpecError(ErrorCode.UNKNOWN_UNIT, subject=name)
        return self.create_unit({**data, "id": id})

    def __repr__(self) -> str:
        return f"Ruleset(components={self._components!r})"


class Registry:
    """Ruleset definitions by id. Mutable; see :func:`default_registry` for the
    bundled rulesets."""

    __slots__ = ("_definitions",)

    def __init__(self) -> None:
        self._definitions: dict[str, RulesetDefinition] = {}

    def register(self, document: Mapping[str, Any] | RulesetDefinition, install: Installer | None = None) -> RulesetDefinition:
        """Validate and add a ruleset.

        Raises:
            SpecError: A document error, or ``invalid_definition`` if the id is
                already registered.
        """
        definition = document if isinstance(document, RulesetDefinition) else RulesetDefinition(document, install)
        if definition.id in self._definitions:
            raise SpecError(ErrorCode.INVALID_DEFINITION, subject=definition.id)
        self._definitions[definition.id] = definition
        return definition

    def get(self, id: str) -> RulesetDefinition | None:
        return self._definitions.get(id)

    def ids(self) -> list[str]:
        """Registered ids, in registration order."""
        return list(self._definitions)

    def __contains__(self, id: object) -> bool:
        return id in self._definitions

    def compose(self, base: str, overlays: Iterable[str] = ()) -> Ruleset:
        """Compose base with overlays.

        Raises:
            SpecError: ``unknown_ruleset`` or ``circular_dependency``.
        """
        order: list[str] = []
        for start in [base, *overlays]:
            for rid in self._chain(start):
                if rid not in order:
                    order.append(rid)
        return Ruleset(self._definitions[rid] for rid in order)

    def load(self, config: Config | Mapping[str, Any]) -> Ruleset:
        """Compose the ruleset a configuration selects."""
        config = config if isinstance(config, Config) else Config.from_dict(config)
        return self.compose(config.ruleset, config.overlays)

    def _chain(self, start: str) -> list[str]:
        seen: list[str] = []
        current: str | None = start
        while current is not None:
            definition = self._definitions.get(current)
            if definition is None:
                raise SpecError(ErrorCode.UNKNOWN_RULESET, subject=current)
            if current in seen:
                raise SpecError(ErrorCode.CIRCULAR_DEPENDENCY, subject=current)
            seen.append(current)
            current = definition.extends
        return seen[::-1]
