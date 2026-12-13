"""Ruleset configuration. See "Configuration" in ``spec/rulesets.md``."""

from __future__ import annotations

import json
import os
import pathlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from stonesong_sdk.errors import ErrorCode, SpecError

__all__ = ["CONFIG_FILE", "Config", "ENVIRONMENT_VARIABLE", "load_config", "resolve_config"]

ENVIRONMENT_VARIABLE = "STONESONG_SDK_RULESET"
CONFIG_FILE = "stonesong-sdk.json"
_ID = re.compile(r"[a-z][a-z0-9_]*")


def _invalid() -> SpecError:
    return SpecError(ErrorCode.INVALID_DEFINITION, subject="config")


def _is_id(value: object) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


@dataclass(frozen=True, slots=True, init=False)
class Config:
    """Selects a composition: a base ruleset and overlays.

    Raises:
        SpecError: ``invalid_definition`` (subject: ``config``).
    """

    ruleset: str
    overlays: tuple[str, ...] = field(default=())

    def __init__(self, ruleset: str, overlays: Iterable[str] = ()) -> None:
        overlay_list = list(overlays) if isinstance(overlays, (list, tuple)) else None
        if not _is_id(ruleset) or overlay_list is None or not all(_is_id(o) for o in overlay_list):
            raise _invalid()
        object.__setattr__(self, "ruleset", ruleset)
        object.__setattr__(self, "overlays", tuple(overlay_list))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Config:
        if not isinstance(data, Mapping) or set(data) - {"ruleset", "overlays"} or "ruleset" not in data:
            raise _invalid()
        overlays = data.get("overlays", [])
        if not isinstance(overlays, list):
            raise _invalid()
        return cls(data["ruleset"], overlays)

    def to_dict(self) -> dict[str, Any]:
        return {"ruleset": self.ruleset, "overlays": list(self.overlays)}


DEFAULT = Config("core")


def resolve_config(
    explicit: Config | Mapping[str, Any] | None = None,
    environment: str | None = None,
    file: str | None = None,
) -> Config:
    """The effective configuration from the first source present.

    Args:
        explicit: A configuration passed explicitly.
        environment: The value of ``STONESONG_SDK_RULESET``; empty means unset.
        file: The text of ``stonesong-sdk.json``.

    Raises:
        SpecError: ``invalid_definition`` (subject: ``config``).
    """
    if explicit is not None:
        return explicit if isinstance(explicit, Config) else Config.from_dict(explicit)
    if environment:
        return Config(environment)
    if file is not None:
        try:
            data = json.loads(file)
        except ValueError:
            raise _invalid() from None
        return Config.from_dict(data)
    return DEFAULT


def load_config(
    explicit: Config | Mapping[str, Any] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    directory: str | os.PathLike[str] | None = None,
) -> Config:
    """Resolve the configuration, reading the environment and
    ``stonesong-sdk.json`` in directory (default: the current directory) only
    when needed."""
    if explicit is not None:
        return resolve_config(explicit)
    environment = (os.environ if environ is None else environ).get(ENVIRONMENT_VARIABLE)
    if environment:
        return resolve_config(environment=environment)
    path = pathlib.Path(directory if directory is not None else ".") / CONFIG_FILE
    return resolve_config(file=path.read_text(encoding="utf-8") if path.is_file() else None)
