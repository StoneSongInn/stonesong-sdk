#!/usr/bin/env python3
"""Prepare a release: set the version everywhere and date the changelog.

Usage:
    python3 tools/release.py 0.2.0            # date defaults to today (UTC)
    python3 tools/release.py 0.2.0 --date 2027-01-31

Sets ``VERSION`` and every mirror that ``tools/check_policy.py`` checks, then
renames the changelog's "Unreleased" section to ``[X.Y.Z] - DATE``, opens a new
empty "Unreleased" section, and updates the comparison links at the end of the
changelog. Tagging happens after the release pull request is merged (see
``.claude/skills/release/SKILL.md``). Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/StoneSongInn/stonesong-sdk"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

# (file, pattern whose group 1 is the version), matching tools/check_policy.py.
MIRRORS = (
    ("VERSION", r"^()\S+()$"),
    ("python/pyproject.toml", r'^(version = ")[^"]+(")'),
    ("python/src/stonesong_sdk/__init__.py", r'^(__version__ = ")[^"]+(")'),
    ("go/stonesongsdk.go", r'^(const Version = ")[^"]+(")'),
    ("js/package.json", r'^(  "version": ")[^"]+(")'),
    ("js/src/index.js", r'^(export const VERSION = ")[^"]+(")'),
)


def set_version(version: str) -> None:
    for name, pattern in MIRRORS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        updated, count = re.subn(pattern, rf"\g<1>{version}\g<2>", text, count=1, flags=re.MULTILINE)
        if count != 1:
            sys.exit(f"{name}: version line not found")
        path.write_text(updated, encoding="utf-8")


def date_changelog(version: str, date: str) -> None:
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    if f"## [{version}]" in text:
        sys.exit(f"CHANGELOG.md: {version} is already released")
    match = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[|^\[|\Z)", text, re.MULTILINE | re.DOTALL)
    if not match or not match.group(1).strip():
        sys.exit("CHANGELOG.md: the Unreleased section is missing or empty")
    text = text[: match.start()] + f"## [Unreleased]\n\n## [{version}] - {date}\n" + match.group(1).rstrip() + "\n\n" + text[match.end():]
    text = re.sub(r"^\[[^\]]+\]: .*\n?", "", text, flags=re.MULTILINE).rstrip() + "\n\n"
    versions = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", text, re.MULTILINE)  # newest first
    text += f"[Unreleased]: {REPOSITORY}/compare/v{version}...HEAD\n"
    for newer, older in zip(versions, versions[1:] + [None]):
        target = f"compare/v{older}...v{newer}" if older else f"releases/tag/v{newer}"
        text += f"[{newer}]: {REPOSITORY}/{target}\n"
    path.write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("version", help="X.Y.Z")
    parser.add_argument("--date", default=datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    args = parser.parse_args()
    if not SEMVER.match(args.version):
        sys.exit(f"not a version: {args.version!r}")
    datetime.date.fromisoformat(args.date)
    date_changelog(args.version, args.date)
    set_version(args.version)
    print(f"Prepared {args.version} ({args.date}). Next: make all, then open the release pull request.")


if __name__ == "__main__":
    main()
