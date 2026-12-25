#!/usr/bin/env python3
"""Enforce stonesong-sdk repository policies.

Checks, each of which must pass in CI:

* ``versions``      every language reports the version in the root VERSION file
* ``manifests``     no dependencies declared and no lockfiles present
* ``python``        Python code imports only the standard library and itself
* ``go``            Go code imports only the standard library and this module
* ``js``            JS imports are relative or ``node:``; core modules are portable
* ``web``           HTML and CSS load nothing from remote origins; pages declare
                    a strict CSP and use no inline script, handlers, or styles
* ``workflows``     GitHub Actions are official or shared, SHA-pinned and least-privilege
* ``rulesets``      every ruleset folder carries an ATTRIBUTION.md (LEGAL.md)
* ``trademarks``    publisher trademarks appear only where LEGAL.md permits

Run ``python3 tools/check_policy.py`` from anywhere; exits non-zero on failure.
Uses only the Python standard library (see ADR-0002).
"""

from __future__ import annotations

import ast
import json
import pathlib
import re
import sys
import tomllib
from collections.abc import Callable, Iterator

ROOT = pathlib.Path(__file__).resolve().parents[1]
GO_MODULE = "github.com/StoneSongInn/stonesong-sdk/go"

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "build", "dist"}
LOCKFILES = {
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "Pipfile",
    "Pipfile.lock",
    "poetry.lock",
    "uv.lock",
    "go.sum",
}

Problems = list[str]


def walk(*suffixes: str, under: pathlib.Path = ROOT) -> Iterator[pathlib.Path]:
    """Yield files below ``under`` with one of ``suffixes``, skipping tool dirs."""
    if not under.exists():
        return
    for path in sorted(under.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.is_file() and (not suffixes or path.suffix in suffixes):
            yield path


def rel(path: pathlib.Path) -> str:
    return path.relative_to(ROOT).as_posix()


def check_versions() -> Problems:
    expected = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    found: dict[str, str | None] = {}

    pyproject = tomllib.loads((ROOT / "python/pyproject.toml").read_text(encoding="utf-8"))
    found["python/pyproject.toml"] = pyproject.get("project", {}).get("version")

    init = (ROOT / "python/src/stonesong_sdk/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', init, re.MULTILINE)
    found["python/src/stonesong_sdk/__init__.py"] = match and match.group(1)

    gosrc = (ROOT / "go/stonesongsdk.go").read_text(encoding="utf-8")
    match = re.search(r'^const Version = "([^"]+)"', gosrc, re.MULTILINE)
    found["go/stonesongsdk.go"] = match and match.group(1)

    package = json.loads((ROOT / "js/package.json").read_text(encoding="utf-8"))
    found["js/package.json"] = package.get("version")

    jssrc = (ROOT / "js/src/index.js").read_text(encoding="utf-8")
    match = re.search(r'^export const VERSION = "([^"]+)"', jssrc, re.MULTILINE)
    found["js/src/index.js"] = match and match.group(1)

    return [
        f"{where}: version {got!r} does not match VERSION {expected!r}"
        for where, got in found.items()
        if got != expected
    ]


def check_manifests() -> Problems:
    problems: Problems = []

    for path in walk():
        if path.name in LOCKFILES or re.fullmatch(r"requirements.*\.txt", path.name):
            problems.append(f"{rel(path)}: dependency manifest or lockfile is not allowed")

    for path in walk(".json"):
        if path.name != "package.json":
            continue
        package = json.loads(path.read_text(encoding="utf-8"))
        for key in (
            "dependencies",
            "devDependencies",
            "peerDependencies",
            "optionalDependencies",
            "bundleDependencies",
            "bundledDependencies",
        ):
            if package.get(key):
                problems.append(f"{rel(path)}: {key} must be empty")
        hooks = {"preinstall", "install", "postinstall", "prepare"}
        for name in hooks & set(package.get("scripts", {})):
            problems.append(f"{rel(path)}: install-time script {name!r} is not allowed")

    for path in walk(".toml"):
        if path.name != "pyproject.toml":
            continue
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        project = data.get("project", {})
        if project.get("dependencies"):
            problems.append(f"{rel(path)}: project.dependencies must be empty")
        if project.get("optional-dependencies"):
            problems.append(f"{rel(path)}: project.optional-dependencies must be empty")
        if data.get("dependency-groups"):
            problems.append(f"{rel(path)}: dependency-groups must be empty")

    for path in walk():
        if path.name != "go.mod":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            directive = line.split("//")[0].strip().split(" ")[0]
            if directive in {"require", "replace", "toolchain", "tool"}:
                problems.append(f"{rel(path)}:{number}: {directive!r} directive is not allowed")

    return problems


def check_python() -> Problems:
    local_tools = {path.stem for path in (ROOT / "tools").glob("*.py")}
    allowed = set(sys.stdlib_module_names) | {"stonesong_sdk", "tests", "__future__"} | local_tools
    problems: Problems = []
    for path in walk(".py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                if name.split(".")[0] not in allowed:
                    problems.append(f"{rel(path)}:{node.lineno}: third-party import {name!r}")
    return problems


GO_IMPORT_BLOCK = re.compile(r"^import\s*\((.*?)^\)", re.MULTILINE | re.DOTALL)
GO_IMPORT_LINE = re.compile(r'^import\s+(?:[\w.]+\s+)?"([^"]+)"', re.MULTILINE)
GO_QUOTED = re.compile(r'"([^"]+)"')


def check_go() -> Problems:
    problems: Problems = []
    for path in walk(".go"):
        source = path.read_text(encoding="utf-8")
        imports = GO_IMPORT_LINE.findall(source)
        for block in GO_IMPORT_BLOCK.findall(source):
            imports += GO_QUOTED.findall(block)
        for name in imports:
            is_stdlib = "." not in name.split("/")[0]
            is_self = name == GO_MODULE or name.startswith(GO_MODULE + "/")
            if not (is_stdlib or is_self):
                problems.append(f"{rel(path)}: third-party import {name!r}")
    return problems


JS_SPECIFIER = re.compile(
    r"""(?:\bimport\s*(?:[\w*{}\s,]+\s*from\s*)?|\bexport\s*[\w*{}\s,]+\s*from\s*|\bimport\s*\(\s*)["']([^"']+)["']"""
)
JS_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
JS_HOST_GLOBAL = re.compile(r"\b(document|window|process|require)\b")


def check_js() -> Problems:
    problems: Problems = []
    core = ROOT / "js/src"
    html = core / "html"
    for path in walk(".js", ".mjs", under=ROOT / "js"):
        code = JS_COMMENT.sub("", path.read_text(encoding="utf-8"))
        is_core = path.is_relative_to(core) and not path.is_relative_to(html)
        for spec in JS_SPECIFIER.findall(code):
            if spec.startswith(("./", "../")):
                continue
            if spec.startswith("node:") and not is_core:
                continue
            reason = "core modules must not import Node APIs" if spec.startswith("node:") else "only relative or node: imports are allowed"
            problems.append(f"{rel(path)}: import {spec!r}: {reason}")
        if is_core:
            for name in sorted(set(JS_HOST_GLOBAL.findall(code))):
                problems.append(f"{rel(path)}: core modules must not use host global {name!r}")
    return problems


REMOTE = r"""(?:https?:)?//"""
HTML_REMOTE = re.compile(rf"""<(script|link|img|iframe|source)\b[^>]*\b(?:src|href)\s*=\s*["']{REMOTE}""", re.IGNORECASE)
CSS_REMOTE = re.compile(rf"""(?:@import\s+|url\(\s*)["']?{REMOTE}""", re.IGNORECASE)
CSP_META = re.compile(r"""<meta\s+http-equiv=["']Content-Security-Policy["']\s+content=(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
INLINE_SCRIPT = re.compile(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>", re.IGNORECASE)
INLINE_ATTRIBUTE = re.compile(r"""<[a-z][^>]*\s(on[a-z]+|style)\s*=""", re.IGNORECASE)


def check_web() -> Problems:
    problems: Problems = []
    for path in walk(".html", ".css"):
        text = path.read_text(encoding="utf-8")
        pattern = HTML_REMOTE if path.suffix == ".html" else CSS_REMOTE
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            problems.append(f"{rel(path)}:{line}: remote resources are not allowed")
        if path.suffix != ".html":
            continue
        csp = CSP_META.search(text)
        if not csp:
            problems.append(f"{rel(path)}: missing Content-Security-Policy meta tag")
        elif "unsafe-" in csp.group(2) or not csp.group(2).startswith("default-src 'none'"):
            problems.append(f"{rel(path)}: the Content-Security-Policy must start from default-src 'none' and allow nothing unsafe")
        for pattern, what in ((INLINE_SCRIPT, "inline scripts"), (INLINE_ATTRIBUTE, "inline event handlers and style attributes")):
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                problems.append(f"{rel(path)}:{line}: {what} are not allowed (see web/README.md)")
    return problems


USES = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^\s'\"#]+)", re.MULTILINE)
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
# Official actions, and the shared workflows that run no third-party code (ADR-0011).
ALLOWED = re.compile(r"^(?:actions/|StoneSongInn/workflows/\.github/workflows/(?:automerge|make|milestone|release|standards|triage|wiki)\.yml@)")


def check_workflows() -> Problems:
    problems: Problems = []
    for path in walk(".yml", ".yaml", under=ROOT / ".github/workflows"):
        text = path.read_text(encoding="utf-8")
        if not re.search(r"^permissions:", text, re.MULTILINE):
            problems.append(f"{rel(path)}: missing top-level 'permissions:'")
        if "pull_request_target" in text:
            problems.append(f"{rel(path)}: 'pull_request_target' is not allowed")
        for action in USES.findall(text):
            if action.startswith("./"):
                continue
            if not PINNED.match(action):
                problems.append(f"{rel(path)}: action {action!r} must be pinned to a full commit SHA")
            if not ALLOWED.match(action):
                problems.append(f"{rel(path)}: action {action!r} is not allowed (ADR-0002, ADR-0011)")
    return problems


def check_rulesets() -> Problems:
    rulesets = ROOT / "rulesets"
    if not rulesets.is_dir():
        return []
    problems: Problems = []
    for folder in sorted(p for p in rulesets.iterdir() if p.is_dir()):
        if not (folder / "ATTRIBUTION.md").is_file():
            problems.append(f"{rel(folder)}: missing ATTRIBUTION.md (see LEGAL.md)")
        document = folder / "ruleset.json"
        try:
            data = json.loads(document.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            problems.append(f"{rel(document)}: missing or not valid JSON (see spec/rulesets.md)")
            continue
        if not isinstance(data, dict) or data.get("id") != folder.name:
            problems.append(f"{rel(document)}: id must equal the folder name")
        elif not isinstance(data.get("license"), str) or not data["license"]:
            problems.append(f"{rel(document)}: missing license (an SPDX identifier)")
    return problems


# Publisher names and trademarks may appear only in LEGAL.md and ATTRIBUTION.md
# files; see LEGAL.md. Patterns are assembled so this file does not match itself.
TRADEMARKS = re.compile(
    "|".join([r"D&(?:amp;)?D\b", "Dungeons" + r"\s*(?:&|and)\s*Dragons", "Wizards" + r"\s+of\s+the\s+Coast"]),
    re.IGNORECASE,
)
TRADEMARK_ALLOWED = {"LEGAL.md", "ATTRIBUTION.md"}


def check_trademarks() -> Problems:
    problems: Problems = []
    for path in walk():
        if path.name in TRADEMARK_ALLOWED or path.suffix in {".pdf", ".png", ".jpg", ".ico"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in TRADEMARKS.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            problems.append(f"{rel(path)}:{line}: trademark {match.group(0)!r} is only allowed in LEGAL.md or ATTRIBUTION.md")
    return problems


CHECKS: dict[str, Callable[[], Problems]] = {
    "versions": check_versions,
    "manifests": check_manifests,
    "python": check_python,
    "go": check_go,
    "js": check_js,
    "web": check_web,
    "workflows": check_workflows,
    "rulesets": check_rulesets,
    "trademarks": check_trademarks,
}


def main() -> int:
    failed = False
    for name, check in CHECKS.items():
        problems = check()
        print(f"{'FAIL' if problems else 'ok  '} {name}")
        for problem in problems:
            print(f"     {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
