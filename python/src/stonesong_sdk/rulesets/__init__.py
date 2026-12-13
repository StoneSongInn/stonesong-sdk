"""Rulesets (layer 4) and overlays (layer 5): documents, composition, the
registry, and configuration. See ``spec/rulesets.md``.

Example:
    >>> from stonesong_sdk.rulesets import load
    >>> ruleset = load({"ruleset": "core"})
    >>> unit = ruleset.create_unit({"id": "box", "stats": {"weight": {"base": 3}}})
    >>> unit.variables()
    {'weight': 3}
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from stonesong_sdk.rulesets._bundled import INSTALLERS, bundled_documents
from stonesong_sdk.rulesets.config import CONFIG_FILE, ENVIRONMENT_VARIABLE, Config, load_config, resolve_config
from stonesong_sdk.rulesets.documents import Installer, Registry, Ruleset, RulesetDefinition, is_ruleset_id

__all__ = [
    "CONFIG_FILE",
    "ENVIRONMENT_VARIABLE",
    "Config",
    "Installer",
    "Registry",
    "Ruleset",
    "RulesetDefinition",
    "default_registry",
    "is_ruleset_id",
    "load",
    "load_config",
    "resolve_config",
]


def default_registry() -> Registry:
    """A new registry holding the bundled rulesets and their hook installers."""
    registry = Registry()
    for document in bundled_documents():
        registry.register(document, INSTALLERS.get(document["id"]))
    return registry


def load(config: Config | Mapping[str, Any] | None = None) -> Ruleset:
    """Compose a ruleset from the default registry.

    With no configuration, it comes from ``STONESONG_SDK_RULESET``, then
    ``./stonesong-sdk.json``, then ``core`` (see :func:`load_config`).
    """
    return default_registry().load(load_config(config))
