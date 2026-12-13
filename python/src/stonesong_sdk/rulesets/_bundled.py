"""The rulesets bundled with the package (copied from ``rulesets/`` by
``tools/bundle_rulesets.py``) and their hook installers."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from stonesong_sdk.rulesets import srd52
from stonesong_sdk.rulesets.documents import Installer

#: Hook installers of bundled rulesets, by id. ``core`` has none.
INSTALLERS: dict[str, Installer] = {"srd52": srd52.install}


def bundled_documents() -> list[dict[str, Any]]:
    """The bundled ruleset documents, in id order."""
    data = resources.files("stonesong_sdk.rulesets").joinpath("data")
    folders = sorted((entry for entry in data.iterdir() if entry.is_dir()), key=lambda entry: entry.name)
    return [json.loads(folder.joinpath("ruleset.json").read_text(encoding="utf-8")) for folder in folders]
