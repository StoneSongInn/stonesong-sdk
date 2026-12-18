#!/usr/bin/env python3
"""Build the JavaScript library as one classic script, for pages without modules.

Usage:
    python3 tools/build_js.py [OUT]   # default dist/stonesong-sdk.js

Pages that are a single HTML file, opened from disk, can't load ES modules, and
a security policy without 'unsafe-eval' rules out loaders that evaluate text.
This joins the core modules (js/src, without html/) into one script that
defines the global ``StoneSongSDK``: the same names as js/src/index.js.

Each module becomes a function, run once after the modules it imports, so
modules keep their own scope. Only the import and export forms that js/src
uses are understood; anything else stops the build, as do import cycles and
text that would end an inline <script>. The output depends only on the
sources. Standard library only (see ADR-0002).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "js" / "src"
ENTRY = "index.js"
GLOBAL = "StoneSongSDK"

FROM = r"""\s*from\s*["']([^"']+)["'];?[ \t]*\n"""
IMPORT_NAMED = re.compile(r"^import\s*\{([^}]*)\}" + FROM, re.MULTILINE)
IMPORT_DEFAULT = re.compile(r"^import\s+(\w+)" + FROM, re.MULTILINE)
IMPORT_ALL = re.compile(r"^import\s*\*\s*as\s+(\w+)" + FROM, re.MULTILINE)
EXPORT_FROM = re.compile(r"^export\s*\{([^}]*)\}" + FROM, re.MULTILINE)
EXPORT_ALL_AS = re.compile(r"^export\s*\*\s*as\s+(\w+)" + FROM, re.MULTILINE)
EXPORT_DECLARATION = re.compile(r"^export\s+((?:async\s+)?function\*?|class|const|let)\s+(\w+)", re.MULTILINE)
EXPORT_DEFAULT = re.compile(r"^export\s+default\s+", re.MULTILINE)
LEFT_OVER = re.compile(r"^\s*(import|export)\b(?!\()", re.MULTILINE)
CLOSES_SCRIPT = re.compile(r"</script|<!--|<script", re.IGNORECASE)


class BuildError(Exception):
    pass


def names(text: str) -> list[tuple[str, str]]:
    """'a, b as c' -> [("a", "a"), ("b", "c")]: (name there, name here)."""
    out = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        m = re.fullmatch(r"(\w+)(?:\s+as\s+(\w+))?", part)
        if not m:
            raise BuildError(f"can't read {part!r}")
        out.append((m[1], m[2] or m[1]))
    return out


class Module:
    def __init__(self, path: str):
        self.path = path  # relative to js/src, with "/"
        self.text = (SRC / path).read_text(encoding="utf-8")
        self.imports: list[str] = []
        self.code = ""
        self.exports: list[str] = []  # code that builds the exports object

    def resolve(self, specifier: str) -> str:
        if not specifier.startswith(("./", "../")):
            raise BuildError(f"{self.path}: import {specifier!r}: only relative imports are bundled")
        target = (SRC / self.path).parent.joinpath(specifier).resolve().relative_to(SRC.resolve()).as_posix()
        if target.startswith("html/"):
            raise BuildError(f"{self.path}: imports {target}, which isn't bundled")
        self.imports.append(target)
        return target

    def transform(self) -> None:
        text = self.text
        ref = lambda target: f"modules[{json.dumps(target)}]"  # noqa: E731

        def named(m: re.Match) -> str:
            pairs = ", ".join(a if a == b else f"{a}: {b}" for a, b in names(m[1]))
            return f"const {{ {pairs} }} = {ref(self.resolve(m[2]))};\n"

        text = IMPORT_NAMED.sub(named, text)
        text = IMPORT_ALL.sub(lambda m: f"const {m[1]} = {ref(self.resolve(m[2]))};\n", text)
        text = IMPORT_DEFAULT.sub(lambda m: f"const {m[1]} = {ref(self.resolve(m[2]))}.default;\n", text)

        def export_from(m: re.Match) -> str:
            target = ref(self.resolve(m[2]))
            self.exports += [f"{b}: {target}.{a}" for a, b in names(m[1])]
            return ""

        def export_all_as(m: re.Match) -> str:
            self.exports.append(f"{m[1]}: {ref(self.resolve(m[2]))}")
            return ""

        text = EXPORT_FROM.sub(export_from, text)
        text = EXPORT_ALL_AS.sub(export_all_as, text)
        text = EXPORT_DECLARATION.sub(lambda m: (self.exports.append(m[2]), f"{m[1]} {m[2]}")[1], text)
        if EXPORT_DEFAULT.search(text):
            text = EXPORT_DEFAULT.sub("const __default = ", text, count=1)
            self.exports.append("default: __default")
        if m := LEFT_OVER.search(text):
            line = text.count("\n", 0, m.start()) + 1
            raise BuildError(f"{self.path}:{line}: an {m[1]} the build doesn't understand")
        self.code = text


def order(modules: dict[str, Module]) -> list[Module]:
    """Each module after those it imports; an import cycle is an error."""
    done: list[Module] = []
    state: dict[str, str] = {}

    def visit(path: str, chain: list[str]) -> None:
        if state.get(path) == "done":
            return
        if state.get(path) == "busy":
            raise BuildError("import cycle: " + " -> ".join(chain + [path]))
        state[path] = "busy"
        for target in sorted(set(modules[path].imports)):
            visit(target, chain + [path])
        state[path] = "done"
        done.append(modules[path])

    visit(ENTRY, [])
    return done


def build() -> str:
    modules: dict[str, Module] = {}
    pending = [ENTRY]
    while pending:
        path = pending.pop()
        if path in modules:
            continue
        module = modules[path] = Module(path)
        module.transform()
        pending += module.imports
    version = re.search(r'^export const VERSION = "([^"]+)"', modules[ENTRY].text, re.MULTILINE)[1]
    attributions = sorted((SRC / "rulesets" / "data").glob("*/ATTRIBUTION.md"))
    notice = "".join(
        f"\n *\n * The bundled {p.parent.name} ruleset: " + " ".join(p.read_text(encoding="utf-8").split("\n\n")[1].split())
        for p in attributions if p.parent.name != "core"
    )
    out = [
        f"/*! stonesong-sdk {version}: https://github.com/StoneSongInn/stonesong-sdk (MIT License)",
        f" *\n * One script for pages that can't load modules: it defines {GLOBAL}, with",
        " * the names of js/src/index.js. Built by tools/build_js.py; don't edit it." + notice,
        " */",
        "(function () {",
        '"use strict";',
        "const modules = Object.create(null);",
    ]
    for module in order(modules):
        out.append(f"\n// ---- {module.path}")
        out.append(f"modules[{json.dumps(module.path)}] = (function () {{")
        out.append(module.code.rstrip())
        out.append("return Object.freeze({ " + ", ".join(module.exports) + " });")
        out.append("})();")
    out.append(f'\nObject.defineProperty(globalThis, "{GLOBAL}", {{ value: modules["{ENTRY}"], enumerable: false }});')
    out.append("})();\n")
    script = "\n".join(out)
    if m := CLOSES_SCRIPT.search(script):
        line = script.count("\n", 0, m.start()) + 1
        raise BuildError(f"line {line}: {m[0]!r} would end or break an inline <script>")
    if re.search(r"\beval\s*\(|\bnew\s+Function\b", script):
        raise BuildError("eval and new Function aren't allowed by a security policy without 'unsafe-eval'")
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", nargs="?", default=str(ROOT / "dist" / "stonesong-sdk.js"))
    args = parser.parse_args()
    try:
        script = build()
    except BuildError as error:
        print(f"build_js: {error}", file=sys.stderr)
        return 1
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(script, encoding="utf-8")
    print(f"wrote {out} ({len(script.encode()) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
