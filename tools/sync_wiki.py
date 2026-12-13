#!/usr/bin/env python3
"""Publish the repository's ``wiki/`` folder to the GitHub wiki.

The ``wiki/`` folder is the source of truth for the GitHub wiki. This script
clones the wiki repository into a temporary directory, replaces its contents
with ``wiki/``, and shows what would change. With ``--push`` it commits and
pushes the result.

Usage:
    python3 tools/sync_wiki.py           # dry run: show the diff
    python3 tools/sync_wiki.py --push    # publish

Pushing refuses to run when ``wiki/`` has uncommitted changes, so the published
wiki always corresponds to a commit in this repository. Uses only the Python
standard library (see ADR-0002).
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "wiki"


def git(*args: str, cwd: pathlib.Path = ROOT, capture: bool = True) -> str:
    """Run a git command and return its standard output."""
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE if capture else None,
    )
    return result.stdout.strip() if capture else ""


def wiki_remote() -> str:
    origin = git("remote", "get-url", "origin")
    base = origin.removesuffix("/").removesuffix(".git")
    return f"{base}.wiki.git"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--push", action="store_true", help="commit and push the changes")
    args = parser.parse_args()

    if not SOURCE.is_dir():
        print(f"error: {SOURCE} does not exist", file=sys.stderr)
        return 1

    dirty = git("status", "--porcelain", "--", "wiki")
    if args.push and dirty:
        print("error: wiki/ has uncommitted changes; commit them first:", file=sys.stderr)
        print(dirty, file=sys.stderr)
        return 1

    revision = git("rev-parse", "--short", "HEAD")
    with tempfile.TemporaryDirectory(prefix="stonesong-sdk-wiki-") as tmp:
        clone = pathlib.Path(tmp) / "wiki"
        git("clone", "--quiet", "--depth", "1", wiki_remote(), str(clone))

        for path in clone.iterdir():
            if path.name == ".git":
                continue
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        shutil.copytree(SOURCE, clone, dirs_exist_ok=True)

        git("add", "--all", cwd=clone)
        if not git("status", "--porcelain", cwd=clone):
            print("Wiki is up to date.")
            return 0

        git("--no-pager", "diff", "--cached", "--stat", cwd=clone, capture=False)
        if not args.push:
            git("--no-pager", "diff", "--cached", cwd=clone, capture=False)
            print("\nDry run only. Re-run with --push to publish.")
            return 0

        git("commit", "--quiet", "-m", f"docs(wiki): sync from {revision}", cwd=clone)
        git("push", "--quiet", "origin", "HEAD", cwd=clone, capture=False)
        print(f"Published wiki from {revision}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
