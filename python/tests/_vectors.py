"""Helpers for loading the shared conformance vectors in spec/conformance/."""

from __future__ import annotations

import json
import pathlib
from typing import Any

CONFORMANCE = pathlib.Path(__file__).resolve().parents[2] / "spec" / "conformance"


def load(relative: str) -> list[dict[str, Any]]:
    """Return the cases of the vector file at ``spec/conformance/<relative>``."""
    with (CONFORMANCE / relative).open(encoding="utf-8") as file:
        return json.load(file)["cases"]


def load_file(relative: str) -> dict[str, Any]:
    """Return the whole vector file at ``spec/conformance/<relative>``."""
    with (CONFORMANCE / relative).open(encoding="utf-8") as file:
        return json.load(file)
